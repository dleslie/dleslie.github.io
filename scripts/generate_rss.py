#!/usr/bin/env python3
"""Generate a deterministic RSS 2.0 feed (`feed.xml`) from posts and web apps.

Reads `data/posts.json` and `data/webapps.json` (plus `CNAME` when present for
the canonical site URL) and writes `feed.xml` using only the Python stdlib.
No wall-clock timestamps are emitted so unchanged inputs produce byte-identical
output.
"""

from __future__ import annotations

import argparse
import html
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_POSTS = REPO_ROOT / "data" / "posts.json"
DEFAULT_WEBAPPS = REPO_ROOT / "data" / "webapps.json"
DEFAULT_CNAME = REPO_ROOT / "CNAME"
DEFAULT_OUTPUT = REPO_ROOT / "feed.xml"
FALLBACK_SITE_URL = "https://dleslie.com/"


def resolve_site_url(override: str | None, cname_path: Path) -> str:
    """Return canonical HTTPS site base URL ending with `/`."""
    if override and override.strip():
        base = override.strip()
        return base if base.endswith("/") else base + "/"
    if cname_path.is_file():
        domain = cname_path.read_text(encoding="utf-8").strip()
        if domain:
            return f"https://{domain}/"
    return FALLBACK_SITE_URL


def parse_iso_date(date_str: str | None) -> datetime | None:
    """Parse YYYY-MM-DD (or ISO timestamp) into a UTC datetime, or None."""
    if not date_str or not isinstance(date_str, str):
        return None
    raw = date_str.strip()
    if not raw:
        return None
    try:
        if len(raw) == 10:
            return datetime.strptime(raw, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        normalized = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def wrap_cdata(text: str) -> str:
    """Wrap arbitrary text in a valid XML CDATA section."""
    safe = text.replace("]]>", "]]]]><![CDATA[>")
    return f"<![CDATA[{safe}]]>"


def resolve_item_url(site_url: str, raw_url: str) -> str:
    """Convert a site-relative `./...` URL into an absolute URL."""
    cleaned = raw_url.strip()
    if cleaned.startswith(("https://", "http://")):
        return cleaned
    if cleaned.startswith("./"):
        return site_url + cleaned[2:]
    return site_url + cleaned.lstrip("/")


def build_post_items(posts: list[dict[str, Any]], site_url: str) -> tuple[list[str], list[datetime]]:
    """Build RSS `<item>` XML blocks for blog posts (newest first)."""
    sorted_posts = sorted(
        posts,
        key=lambda p: (str(p.get("date", "")), str(p.get("id", ""))),
        reverse=True,
    )
    items: list[str] = []
    dates: list[datetime] = []

    for post in sorted_posts:
        post_id = str(post.get("id", "")).strip()
        title = str(post.get("title", "Untitled")).strip()
        link = f"{site_url}#post-{post_id}" if post_id else f"{site_url}#feed"
        body_html = str(post.get("html", ""))
        dt = parse_iso_date(post.get("date"))
        tags = post.get("tags") if isinstance(post.get("tags"), list) else []

        lines = [
            "    <item>",
            f"      <title>{xml_escape(title)}</title>",
            f"      <link>{xml_escape(link)}</link>",
            f'      <guid isPermaLink="true">{xml_escape(link)}</guid>',
        ]
        if dt is not None:
            dates.append(dt)
            lines.append(f"      <pubDate>{format_datetime(dt, usegmt=True)}</pubDate>")
        lines.append("      <category>blog</category>")
        for tag in tags:
            if isinstance(tag, str) and tag.strip():
                lines.append(f"      <category>{xml_escape(tag.strip())}</category>")
        lines.append(f"      <description>{wrap_cdata(body_html)}</description>")
        lines.append("    </item>")
        items.append("\n".join(lines))

    return items, dates


def build_webapp_description(app: dict[str, Any], site_url: str) -> str:
    """Build HTML description including GitHub and license/attribution links."""
    parts = [f"<p>{html.escape(str(app.get('description', '')))}</p>"]
    links: list[str] = []
    github_url = app.get("github_url")
    if isinstance(github_url, str) and github_url.strip():
        escaped = html.escape(github_url.strip(), quote=True)
        links.append(f'<a href="{escaped}">GitHub</a>')
    extra_links = app.get("links") if isinstance(app.get("links"), list) else []
    for link in extra_links:
        if isinstance(link, dict) and link.get("url") and link.get("label"):
            href = html.escape(resolve_item_url(site_url, str(link["url"])), quote=True)
            links.append(f'<a href="{href}">{html.escape(str(link["label"]))}</a>')
    if links:
        parts.append("<p>Links: " + " · ".join(links) + "</p>")

    license_summary = html.escape(str(app.get("license", "See repository")))
    lic_links: list[str] = []
    licenses = app.get("licenses") if isinstance(app.get("licenses"), list) else []
    for lic in licenses:
        if isinstance(lic, dict) and lic.get("url") and lic.get("label"):
            href = html.escape(resolve_item_url(site_url, str(lic["url"])), quote=True)
            lic_links.append(f'<a href="{href}">{html.escape(str(lic["label"]))}</a>')
    lic_line = f"License &amp; attribution: {license_summary}"
    if lic_links:
        lic_line += " — " + " · ".join(lic_links)
    parts.append(f"<p>{lic_line}</p>")
    return "\n".join(parts)


def build_webapp_items(webapps: list[dict[str, Any]], site_url: str) -> tuple[list[str], list[datetime]]:
    """Build RSS `<item>` XML blocks for published web apps."""
    items: list[str] = []
    dates: list[datetime] = []

    for app in webapps:
        app_id = str(app.get("id", "")).strip()
        name = str(app.get("name", app_id or "Web App")).strip()
        version = str(app.get("version", "")).strip()
        title = f"{name} ({version})" if version else name
        entry = str(app.get("entry", f"./{app_id}/"))
        link = resolve_item_url(site_url, entry)
        guid = f"urn:dleslie:webapp:{app_id}:{version}" if version else f"urn:dleslie:webapp:{app_id}"
        dt = parse_iso_date(app.get("date"))
        tags = app.get("tags") if isinstance(app.get("tags"), list) else []
        desc_html = build_webapp_description(app, site_url)

        lines = [
            "    <item>",
            f"      <title>{xml_escape(title)}</title>",
            f"      <link>{xml_escape(link)}</link>",
            f'      <guid isPermaLink="false">{xml_escape(guid)}</guid>',
        ]
        if dt is not None:
            dates.append(dt)
            lines.append(f"      <pubDate>{format_datetime(dt, usegmt=True)}</pubDate>")
        lines.append("      <category>webapp</category>")
        for tag in tags:
            if isinstance(tag, str) and tag.strip():
                lines.append(f"      <category>{xml_escape(tag.strip())}</category>")
        lines.append(f"      <description>{wrap_cdata(desc_html)}</description>")
        lines.append("    </item>")
        items.append("\n".join(lines))

    return items, dates


def render_rss(
    posts: list[dict[str, Any]],
    webapps: list[dict[str, Any]],
    site_url: str,
    feed_filename: str,
) -> str:
    """Render the complete RSS 2.0 XML document."""
    feed_url = site_url + feed_filename
    post_items, post_dates = build_post_items(posts, site_url)
    app_items, app_dates = build_webapp_items(webapps, site_url)
    all_dates = post_dates + app_dates

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        "    <title>dleslie // ~</title>",
        f"    <link>{xml_escape(site_url)}</link>",
        "    <description>Notes from blog.org and published WebAssembly apps by Dan Leslie (dleslie).</description>",
        "    <language>en-us</language>",
        f'    <atom:link href="{xml_escape(feed_url)}" rel="self" type="application/rss+xml"/>',
    ]
    if all_dates:
        lines.append(f"    <lastBuildDate>{format_datetime(max(all_dates), usegmt=True)}</lastBuildDate>")
    lines.extend(post_items)
    lines.extend(app_items)
    lines.append("  </channel>")
    lines.append("</rss>")
    return "\n".join(lines) + "\n"


def load_json_list(path: Path) -> list[dict[str, Any]]:
    """Load a JSON array from `path` (returning [] if the file does not exist)."""
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"Expected JSON array in {path}")
    return data


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--posts", type=Path, default=DEFAULT_POSTS)
    parser.add_argument("--webapps", type=Path, default=DEFAULT_WEBAPPS)
    parser.add_argument("--cname", type=Path, default=DEFAULT_CNAME)
    parser.add_argument("--site-url", default=None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--validate", action="store_true", help="Parse generated XML after writing.")
    return parser.parse_args(argv)


def main() -> int:
    """CLI entry point."""
    args = parse_args()
    site_url = resolve_site_url(args.site_url, args.cname)
    posts = load_json_list(args.posts)
    webapps = load_json_list(args.webapps)
    xml_text = render_rss(posts, webapps, site_url, args.output.name)
    args.output.write_text(xml_text, encoding="utf-8")
    if args.validate:
        ET.parse(args.output)
    print(f"Wrote {args.output} ({len(posts)} post(s), {len(webapps)} app(s)).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
