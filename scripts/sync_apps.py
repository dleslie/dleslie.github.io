#!/usr/bin/env python3
"""Sync public wasm-deploy apps declared in apps.toml into this static site.

Invokes each selected app's `make wasm-deploy` into a temporary staging directory,
copies the staged bundle into `./<id>/` (applying any `exclude` patterns), and
regenerates `data/webapps.json` and `data/webapps.js` with public metadata only.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = REPO_ROOT / "apps.toml"
OUT_JSON = REPO_ROOT / "data" / "webapps.json"
OUT_JS = REPO_ROOT / "data" / "webapps.js"

APP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
RESERVED_IDS = {"data", "scripts"}
REQUIRED_FIELDS = ("id", "name", "description", "source_dir", "stage_subdir", "license")
THEME_BLOCK_RE = re.compile(
    r"\s*<!-- dleslie-site-theme:start -->.*?<!-- dleslie-site-theme:end -->",
    re.DOTALL,
)
HEAD_CLOSE_RE = re.compile(r"</head>", re.IGNORECASE)


class ManifestError(ValueError):
    """Raised when apps.toml violates the expected schema or safety rules."""


def validate_url(url: str, field_name: str, app_id: str) -> str:
    """Validate that a link uses http(s) or a safe repository-relative `./` path."""
    if not isinstance(url, str) or not url.strip():
        raise ManifestError(f"App '{app_id}': {field_name} must be a non-empty string.")
    cleaned = url.strip()
    if cleaned.startswith(("https://", "http://")):
        return cleaned
    if cleaned.startswith("./") and ".." not in Path(cleaned).parts:
        return cleaned
    raise ManifestError(
        f"App '{app_id}': {field_name} '{cleaned}' must start with https://, http://, or ./ (no '..')."
    )


def validate_link_list(raw: Any, field_name: str, app_id: str) -> list[dict[str, str]]:
    """Validate an array of `{ label, url }` link tables."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ManifestError(f"App '{app_id}': {field_name} must be an array of tables.")
    out: list[dict[str, str]] = []
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ManifestError(f"App '{app_id}': {field_name}[{idx}] must be a table.")
        label = item.get("label")
        url = item.get("url")
        if not isinstance(label, str) or not label.strip():
            raise ManifestError(f"App '{app_id}': {field_name}[{idx}].label must be non-empty.")
        out.append({
            "label": label.strip(),
            "url": validate_url(url, f"{field_name}[{idx}].url", app_id),
        })
    return out


def validate_string_list(raw: Any, field_name: str, app_id: str) -> list[str]:
    """Validate an optional array of non-empty strings."""
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(v, str) and v.strip() for v in raw):
        raise ManifestError(f"App '{app_id}': {field_name} must be an array of non-empty strings.")
    return [v.strip() for v in raw]


def load_manifest(path: Path) -> list[dict[str, Any]]:
    """Load, validate, and normalize enabled app entries from `path`."""
    if not path.is_file():
        raise ManifestError(f"Manifest not found: {path}")
    with path.open("rb") as fh:
        data = tomllib.load(fh)

    raw_apps = data.get("apps")
    if not isinstance(raw_apps, list):
        raise ManifestError("Manifest must contain an [[apps]] array.")

    seen_ids: set[str] = set()
    apps: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_apps):
        if not isinstance(raw, dict):
            raise ManifestError(f"apps[{idx}] must be a table.")
        app_id = raw.get("id")
        if not isinstance(app_id, str) or not APP_ID_RE.match(app_id):
            raise ManifestError(
                f"apps[{idx}].id '{app_id}' must match {APP_ID_RE.pattern}."
            )
        if app_id in RESERVED_IDS:
            raise ManifestError(f"App id '{app_id}' is reserved and cannot be deployed at repo root.")
        if app_id in seen_ids:
            raise ManifestError(f"Duplicate app id '{app_id}' in {path}.")
        seen_ids.add(app_id)

        enabled = raw.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ManifestError(f"App '{app_id}': enabled must be a boolean.")
        if not enabled:
            continue

        for field in REQUIRED_FIELDS:
            val = raw.get(field)
            if not isinstance(val, str) or not val.strip():
                raise ManifestError(f"App '{app_id}': missing or empty required field '{field}'.")

        stage_subdir = raw["stage_subdir"].strip()
        if Path(stage_subdir).is_absolute() or ".." in Path(stage_subdir).parts:
            raise ManifestError(
                f"App '{app_id}': stage_subdir '{stage_subdir}' must be a safe relative path."
            )

        entry_url = validate_url(raw.get("entry", f"./{app_id}/"), "entry", app_id)
        github_raw = raw.get("github_url")
        github_url = None
        if github_raw is not None and str(github_raw).strip():
            github_url = validate_url(github_raw, "github_url", app_id)

        make_target = str(raw.get("make_target", "wasm-deploy")).strip()
        if not make_target:
            raise ManifestError(f"App '{app_id}': make_target cannot be empty.")

        apps.append({
            "id": app_id,
            "name": raw["name"].strip(),
            "version": str(raw.get("version", "")).strip(),
            "description": raw["description"].strip(),
            "entry": entry_url,
            "tags": validate_string_list(raw.get("tags"), "tags", app_id),
            "github_url": github_url,
            "license": raw["license"].strip(),
            "licenses": validate_link_list(raw.get("licenses"), "licenses", app_id),
            "links": validate_link_list(raw.get("links"), "links", app_id),
            # Private sync fields (never written into public data/webapps.{json,js}).
            "_source_dir": Path(os.path.expanduser(raw["source_dir"].strip())),
            "_make_target": make_target,
            "_deploy_args": validate_string_list(raw.get("deploy_args"), "deploy_args", app_id),
            "_stage_subdir": stage_subdir,
            "_exclude": validate_string_list(raw.get("exclude"), "exclude", app_id),
        })

    return apps


def to_public_record(app: dict[str, Any]) -> dict[str, Any]:
    """Strip private sync fields so local paths are never emitted to static site data."""
    record: dict[str, Any] = {
        "id": app["id"],
        "name": app["name"],
        "description": app["description"],
        "entry": app["entry"],
        "tags": app["tags"],
        "license": app["license"],
        "licenses": app["licenses"],
        "links": app["links"],
    }
    if app["version"]:
        record["version"] = app["version"]
    if app["github_url"]:
        record["github_url"] = app["github_url"]
    return record


def write_public_data(apps: list[dict[str, Any]]) -> None:
    """Write deterministic `data/webapps.json` and `data/webapps.js`."""
    public_apps = [to_public_record(app) for app in apps]
    json_text = json.dumps(public_apps, indent=2) + "\n"
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json_text, encoding="utf-8")
    js_text = (
        "// Generated from apps.toml by scripts/sync_apps.py — do not edit manually.\n"
        f"window.__WEB_APPS__ = {json_text.rstrip()};\n"
    )
    OUT_JS.write_text(js_text, encoding="utf-8")


def is_excluded(rel_posix: str, patterns: list[str]) -> bool:
    """Return True if a staged relative path matches any exclude glob."""
    return any(fnmatch.fnmatch(rel_posix, pattern) for pattern in patterns)


def build_theme_snippet(rel_from_app: Path, app_id: str) -> str:
    """Build the `<head>` snippet linking root `style.css` and `webapp-theme.{css,js}`."""
    # Pages live at `<app_id>/index.html` (depth 1) or `<app_id>/<sub>/index.html` (depth >= 2).
    depth = len(rel_from_app.parts)
    root_prefix = "../" * depth
    parts = rel_from_app.parent.parts
    page_label = f"{app_id}/{'/'.join(parts)}" if parts else app_id
    attrs = [
        f'src="{root_prefix}webapp-theme.js"',
        f'data-site-root="{root_prefix}"',
        f'data-page-label="{page_label}"',
    ]
    if parts:
        # Sub-pages link back one level per nested segment to reach the suite hub.
        parent_href = "../" * len(parts)
        attrs.append(f'data-parent-label="{app_id}"')
        attrs.append(f'data-parent-href="{parent_href}"')
    script_tag = f"<script {' '.join(attrs)}></script>"
    return (
        "\n  <!-- dleslie-site-theme:start -->\n"
        f'  <link rel="stylesheet" href="{root_prefix}style.css">\n'
        f'  <link rel="stylesheet" href="{root_prefix}webapp-theme.css">\n'
        f"  {script_tag}\n"
        "  <!-- dleslie-site-theme:end -->\n"
    )


def apply_site_theme(dst_dir: Path, app_id: str) -> int:
    """Inject root `style.css` + `webapp-theme.{css,js}` links into deployed `index.html` pages.

    Template files under `tools/` are skipped. Existing theme blocks are replaced
    in place so repeated syncs remain idempotent.
    """
    themed_count = 0
    for html_path in sorted(dst_dir.rglob("index.html")):
        rel_path = html_path.relative_to(dst_dir)
        if "tools" in rel_path.parts:
            continue
        text = html_path.read_text(encoding="utf-8")
        cleaned = THEME_BLOCK_RE.sub("", text)
        match = HEAD_CLOSE_RE.search(cleaned)
        if match is None:
            continue
        snippet = build_theme_snippet(rel_path, app_id)
        updated = cleaned[:match.start()] + snippet + cleaned[match.start():]
        html_path.write_text(updated, encoding="utf-8")
        themed_count += 1
    return themed_count


def copy_staged_bundle(src_dir: Path, dst_dir: Path, exclude: list[str]) -> tuple[int, int]:
    """Copy `src_dir` into `dst_dir` via a sibling staging folder, skipping excludes.

    Returns `(file_count, total_bytes)`. The existing destination directory is only
    replaced after the copy completes so failed syncs leave prior assets intact.
    """
    tmp_dst = dst_dir.parent / f".sync-tmp-{dst_dir.name}"
    if tmp_dst.exists():
        shutil.rmtree(tmp_dst)
    file_count = 0
    total_bytes = 0
    try:
        tmp_dst.mkdir(parents=True, exist_ok=True)
        for root, dirs, files in os.walk(src_dir):
            rel_root = Path(root).relative_to(src_dir)
            dirs.sort()
            files.sort()
            for filename in files:
                src_file = Path(root) / filename
                rel_path = rel_root / filename
                if is_excluded(rel_path.as_posix(), exclude):
                    continue
                dst_file = tmp_dst / rel_path
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst_file)
                file_count += 1
                total_bytes += dst_file.stat().st_size

        # Remove existing target only after the replacement tree is complete.
        backup_dst: Path | None = None
        if dst_dir.exists():
            backup_dst = dst_dir.parent / f".sync-old-{dst_dir.name}"
            if backup_dst.exists():
                shutil.rmtree(backup_dst)
            dst_dir.rename(backup_dst)
        try:
            tmp_dst.rename(dst_dir)
        except Exception:
            if backup_dst is not None and backup_dst.exists() and not dst_dir.exists():
                backup_dst.rename(dst_dir)
            raise
        if backup_dst is not None and backup_dst.exists():
            shutil.rmtree(backup_dst)
        return file_count, total_bytes
    finally:
        if tmp_dst.exists():
            shutil.rmtree(tmp_dst)


def sync_app(app: dict[str, Any], dry_run: bool) -> None:
    """Build one app via `make wasm-deploy` into a temp staging dir and install it."""
    app_id = app["id"]
    source_dir: Path = app["_source_dir"]
    if not source_dir.is_dir():
        raise FileNotFoundError(f"App '{app_id}': source_dir does not exist: {source_dir}")
    if not (source_dir / "Makefile").is_file() and not (source_dir / "makefile").is_file():
        raise FileNotFoundError(f"App '{app_id}': no Makefile found in {source_dir}")

    with tempfile.TemporaryDirectory(prefix=f"wasm-sync-{app_id}-") as stage_raw:
        stage_root = Path(stage_raw).resolve()
        make_args = [
            arg.format(stage=stage_root, id=app_id)
            for arg in app["_deploy_args"]
        ]
        cmd = ["make", "-C", str(source_dir), app["_make_target"], *make_args]

        if dry_run:
            print(f"[dry-run] {app_id}: {' '.join(cmd)}")
            return

        print(f"== Syncing {app_id} ({app['name']}) ==")
        result = subprocess.run(cmd, check=False)
        if result.returncode != 0:
            raise RuntimeError(
                f"App '{app_id}': build command failed (exit {result.returncode}): {' '.join(cmd)}"
            )

        staged_dir = (stage_root / app["_stage_subdir"]).resolve()
        try:
            staged_dir.relative_to(stage_root)
        except ValueError as exc:
            raise ManifestError(
                f"App '{app_id}': resolved stage_subdir escapes staging directory."
            ) from exc

        if not (staged_dir / "index.html").is_file():
            raise FileNotFoundError(
                f"App '{app_id}': expected {staged_dir / 'index.html'} after running make."
            )

        count, total_bytes = copy_staged_bundle(staged_dir, REPO_ROOT / app_id, app["_exclude"])
        themed = apply_site_theme(REPO_ROOT / app_id, app_id)
        size_mb = total_bytes / (1024 * 1024)
        print(f"   installed {count} file(s) ({size_mb:.2f} MiB, themed {themed} page(s)) -> ./{app_id}/")


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
        help="Path to apps.toml manifest (default: apps.toml).",
    )
    parser.add_argument(
        "--app",
        action="append",
        dest="apps",
        default=[],
        help="Sync only the specified app id (repeatable).",
    )
    parser.add_argument(
        "--data-only",
        action="store_true",
        help="Validate apps.toml and regenerate data/webapps.{json,js} without syncing files.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate apps.toml and print planned make commands without running them.",
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    """CLI entry point."""
    args = parse_args(argv)
    try:
        apps = load_manifest(args.manifest)
        if args.data_only:
            write_public_data(apps)
            print(f"Wrote {OUT_JSON.relative_to(REPO_ROOT)} and {OUT_JS.relative_to(REPO_ROOT)} ({len(apps)} app(s)).")
            return 0

        if args.apps:
            by_id = {app["id"]: app for app in apps}
            missing = [app_id for app_id in args.apps if app_id not in by_id]
            if missing:
                available = ", ".join(by_id) or "(none)"
                raise ManifestError(
                    f"Unknown or disabled app id(s): {', '.join(missing)}. Available: {available}."
                )
            selected = [by_id[app_id] for app_id in args.apps]
        else:
            selected = apps

        for app in selected:
            sync_app(app, dry_run=args.dry_run)

        if not args.dry_run:
            write_public_data(apps)
            print(f"Wrote {OUT_JSON.relative_to(REPO_ROOT)} and {OUT_JS.relative_to(REPO_ROOT)} ({len(apps)} app(s)).")
        return 0
    except (ManifestError, FileNotFoundError, RuntimeError, tomllib.TOMLDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
