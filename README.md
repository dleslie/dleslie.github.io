# dleslie.github.io

Personal and professional site for `dleslie`, hosted as a static site on GitHub Pages with a pre-HTTP, plain-text aesthetic.

## Structure

- `index.html`, `style.css`, `app.js` — static page, styling, and client-side GitHub/feed logic
- `webapp-theme.css`, `webapp-theme.js` — shared overlay applying `style.css` tokens, light/dark toggle, and top nav bar to synced web-app pages
- `blog.org` — Emacs Org-mode source for blog entries
- `apps.toml` — manifest of public `wasm-deploy` web apps (source dirs, optional GitHub URLs, license/attribution links)
- `scripts/export-org.el` — batch Emacs Lisp exporter (`blog.org` → `data/posts.json` + `data/posts.js`)
- `scripts/sync_apps.py` — pulls apps from `apps.toml` via `make wasm-deploy` into staging, copies to `./<id>/`, and exports `data/webapps.{json,js}`
- `scripts/generate_rss.py` — generates deterministic RSS 2.0 `feed.xml` from `data/posts.json` and `data/webapps.json`
- `data/github-fallback.js` — optional offline/rate-limit snapshot of GitHub repos and events
- `Makefile` — build, fetch, check, and local preview automation
- `.nojekyll` — disables Jekyll processing on GitHub Pages

## Adding New Blog Posts

1. Open `blog.org` and add a top-level (`*`) heading:

   ```org
   * My post title :tag1:tag2:
   :PROPERTIES:
   :DATE: 2026-11-14
   :END:

   Post body in standard Org-mode syntax.
   ```

   - **Dates**: Set `:DATE: YYYY-MM-DD` in `:PROPERTIES:` (or include an Org timestamp in the entry; otherwise the export date is used).
   - **Drafts**: Mark a heading `DRAFT` or `TODO`, or add the `:draft:` or `:noexport:` tag to exclude it from export.

2. Rebuild the static post data:

   ```sh
   make check
   ```

   This runs `emacs -Q --batch --script scripts/export-org.el` and validates the generated `data/posts.json` and JS files.

3. Commit `blog.org`, `data/posts.json`, and `data/posts.js` and push to `master`.

## Updating the Feed

The feed combines two sources in chronological order:

- **Blog entries**: Loaded from `data/posts.js` (generated from `blog.org` via `make`).
- **Repository updates**: Queried live in the browser from the GitHub API (`users/dleslie/events/public` and non-fork `pushed_at` timestamps from `users/dleslie/repos`), filtered to changes authored by `dleslie` in `dleslie` repositories, and cached in `sessionStorage` for 5 minutes.

To refresh the offline/rate-limit fallback snapshot (`data/github-fallback.js`), run:

```sh
make fetch
```

## Including / Excluding Repositories

- **Table**: `app.js` (`fetchAllPublicRepos`) queries all public repositories owned by `dleslie` (`type=owner`) and sorts them by **last updated** (default), **starred**, or **name**, always placing forked repositories at the bottom.
- **Feed**: `app.js` (`buildFeedItems`) includes public events where `actor.login` is `dleslie` on `dleslie` repositories, and skips forks in the supplemental `pushed_at` fallback.
- **Excluding specific repos**: Make a repository private on GitHub to remove it automatically, or add a name filter in `fetchAllPublicRepos()` in `app.js` if you want to hide specific public repos from the site.
- **Click targets**: Repositories with GitHub Pages enabled (`has_pages: true`) link to `https://dleslie.github.io/<repo>/` (or `https://dleslie.github.io/` for `dleslie.github.io`); all others link to their GitHub repository (`html_url`).

## Pulling In Public Web Apps

Web apps live in `apps.toml` and are deployed at `./<id>/` so each app's `../` link returns directly to the root page:

- Add an `[[apps]]` entry with `id`, `name`, `description`, `source_dir`, `deploy_args` (using `{stage}`), `stage_subdir`, `license`, optional `github_url`, optional `[[apps.links]]`, and `[[apps.licenses]]` links pointing to the project's public license/attribution files.
- Pull all enabled apps (or a single app ad-hoc) by running each repo's `make wasm-deploy` into a temporary staging directory:

  ```sh
  make sync-apps                 # pull all enabled apps
  make sync-apps APP=wasm-deploy # pull one app ad-hoc
  make webapps-data              # regenerate data/webapps.{json,js} only
  ```

- Only public metadata is emitted to `data/webapps.json` and `data/webapps.js`; local filesystem fields (`source_dir`, `deploy_args`, `stage_subdir`, `exclude`) stay private to `apps.toml`.
- Commit `apps.toml`, `data/webapps.json`, `data/webapps.js`, and the synced `./<id>/` directories together.

## Local Preview & Make Targets

```sh
make                      # Export data/posts.*, data/webapps.*, and feed.xml
make rss                  # Regenerate feed.xml only
make sync-apps [APP=<id>] # Build via make wasm-deploy into staging, copy into ./<id>/, and update RSS
make webapps-data         # Regenerate data/webapps.{json,js} from apps.toml only
make fetch                # Refresh data/github-fallback.js from GitHub API
make check                # Rebuild data files and validate Python/JSON/JS syntax
make serve                # Preview locally at http://localhost:8000
make clean                # Remove generated data/posts.* and data/webapps.*
make help                 # Print rebuild guide and target summary
```
