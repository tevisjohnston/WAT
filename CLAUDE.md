# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## The WAT framework

This repo uses three layers: **Workflows, Agents, Tools**.
- `workflows/*.md`: plain-language SOPs. Each one gives the objective, inputs, the tools to run, the outputs, the verification steps and "Known quirks". **Read the relevant workflow before you touch a tool.** This file does not repeat their rebuild triggers, checks or quirks.
- You are the agent. You run the tools in order, handle failures and ask when something is unclear.
- `tools/*.py`: deterministic Python scripts that do the work. Look for an existing tool before you write a new one.

When something fails, fix the tool, check the fix, then write what you learned into the workflow. Don't create or overwrite a workflow without asking. If a tool spends paid API calls or credits, check with the owner before running it again.

Final outputs go in `deliverables/`. Intermediate files that can be rebuilt go in `.tmp/`. Secrets go only in `.env`, although no current tool reads it.

## Commands

Run all commands from `/home/tevis/WAT`. The tools use Playwright with the host's `/usr/bin/google-chrome` (`channel="chrome"`), so don't run `playwright install`.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # one-time setup; after a host Python upgrade, rm -rf .venv and run it again
.venv/bin/python tools/build_theme_zip.py [--out PATH]                 # deliverables/affiliate-engine.zip
.venv/bin/python tools/capture_setup_screens.py [--site affiliate-engine-guide|affiliate-engine] [--only 05-settings ...]
.venv/bin/python tools/mark_resend_shots.py
.venv/bin/python tools/build_affiliate_engine_guide.py [--draft] [--out PATH]
.venv/bin/python tools/build_lead_guide.py [--no-copy]                 # landing-3 guide.pdf, copied into the theme
.venv/bin/python tools/build_blueprint.py [--out PATH]                 # The-Affiliate-Marketing-Blueprint.pdf
.venv/bin/python tools/redact_image.py IN.png OUT.png --box x,y,w,h[:TEXT] [--fill '#rrggbb']
```

There are no tests and no linters. Each workflow has a verification checklist: zip listing, viewing the screenshots, a UI-label grep, and `pdfinfo`, `pdffonts` and `pdftoppm` page reviews.

For any guide rebuild, re-capture or verification, use the project skill **`rebuild-affiliate-engine-guide`** (`.claude/skills/`). Its `scripts/preflight.sh` checks the screenshot site's state, and its `scripts/verify.sh` runs the workflow's mechanical checks. You still need to look at every changed shot and page yourself.

## Workflows and deliverables

- `workflows/build_affiliate_engine_guide.md` builds `deliverables/affiliate-engine.zip` and `deliverables/affiliate-engine-guide.pdf` for buyers, then publishes them to the secure downloads on affiliatemarketconnect.com. Those files are tracked in that site's repo too, so commit a republish there as well.
- `workflows/build_blueprint.md` builds `deliverables/The-Affiliate-Marketing-Blueprint.pdf`, the 7figure lead magnet. Copying it to the 7figure site is a manual step.
- `workflows/build_lead_guide.md` prints `guide.pdf`, the guide the theme's Long Form landing page promises, and copies it into the theme as `assets/lead-magnets/landing-3-guide.pdf`.

Guide pipeline: `capture_setup_screens.py` → `.tmp/affiliate-engine-guide/screens/NN-*.png`. Next, `mark_resend_shots.py` → `amc-*`, `rs-*` and `cf-*.png` in the same folder (it imports `MARK_JS` from the capture tool so the red boxes match). Then `build_affiliate_engine_guide.py` fills `{{CSS}}`, `{{FONTS}}`, `{{SCREENS}}`, `{{VERSION}}` and `{{DRAFT}}` in `tools/templates/affiliate_engine_guide.html` and fails on any missing image or unfilled token. Copy for the PDFs is edited in `tools/templates/`, not in the Python.

## Side effects outside this repo

- The theme lives at `/home/tevis/affiliate-engine/wp-content/themes/affiliate-engine`, in a separate git repo. `build_theme_zip.py` zips its `git archive HEAD` and refuses a dirty theme dir, so commit there first. `build_affiliate_engine_guide.py` and `build_lead_guide.py` read its `style.css` `Version` and `assets/fonts/`. Unless you pass `--no-copy`, `build_lead_guide.py` writes `assets/lead-magnets/landing-3-guide.pdf` into the theme. It also fails unless the guide quotes the Long Form page's "What Is In The Guide" bullets word for word.
- `capture_setup_screens.py` drives a live Docker WordPress site through `docker exec ... wp` and Playwright. The default site is `affiliate-engine-guide-wordpress-1` (compose project `/home/tevis/affiliate-engine-guide`, a buyer-style install with no repo). `--site affiliate-engine` uses `affiliate-engine-wordpress-1`. The tool mints login cookies and briefly switches the theme to `twentytwentyfive`. If it reports "site not restored", run `wp theme activate affiliate-engine` in that container. Loading Permalinks rewrites `.htaccess` in the affiliate-engine repo, so check its `git status` afterwards.
- `build_blueprint.py` only reads outside the repo: it loads Manrope from the 7figure theme.

## Constraints

- **The size budget:** `affiliate-engine.zip` must stay under 2 MB (2,097,152 bytes, PHP's default upload limit), and the bundled `guide.pdf` is most of it. Run `stat -c %s deliverables/affiliate-engine.zip` after every zip rebuild.
- `mark_resend_shots.py` crops and marks using hard-coded pixel coordinates, and each `SHOTS` entry records its source's size. When you replace a supplied screenshot under `materials/guides/affiliate-engine/screenshots/`, measure its numbers again.
- Never commit an unredacted API-key shot. `.gitignore` excludes `screenshot-api-key-*resend.png`. Redact with `redact_image.py` and commit only the `-redacted` copy.
- Files under `materials/` use lowercase kebab-case (`screenshot`, not `screen-shot`). The tools hard-code these paths, so renaming a file means editing the tool too.
- Fonts in `materials/fonts/`: Inter, for the `yoursite.com` overpaint in the marked shots, plus Fraunces and Newsreader for the blueprint.

`AGENTS.md` is a shorter version of this guidance for other agents. When you change a fact here, such as a path, command or constraint, change it there too.

## Commits

Commit deliverables together with the tools that built them. Follow the existing message style: `Added - <paths> && Modified - <paths> && Renamed - <a> -> <b> - <one-sentence summary, incl. theme version>`.
