---
name: rebuild-affiliate-engine-guide
description: Rebuild and verify the Affiliate Engine buyer guide (deliverables/affiliate-engine-guide.pdf) in the WAT repo — recapture the WordPress screenshots from the affiliate-engine-guide test site, mark the Resend/Cloudflare/members-page shots, build the draft and final PDF, and run the workflow's full verification. Use this whenever the user asks to rebuild, regenerate, re-capture or verify the guide, build a draft of it, retake a guide screenshot (05-settings, 05b-domain, 09-legal-list and so on), or after the guide template, a supplied screenshot or the affiliate-engine theme changed — even if they only say "build the draft" or "run the verification".
---

# Rebuild the Affiliate Engine guide

The source of truth is `workflows/build_affiliate_engine_guide.md`: its tools, rebuild triggers, verification checklist and Known quirks. Read it before you start. This skill is the order to run things in, the site checks that save a failed 10-minute run, and the mistakes made before, so you don't repeat them.

All commands run from `/home/tevis/WAT`.

## 1. Check the site before capturing

The capture drives a live site (`affiliate-engine-guide-wordpress-1`) and fails late, with a 30-second Playwright timeout, when the site isn't in the state it expects. Check first, in one go:

```bash
.claude/skills/rebuild-affiliate-engine-guide/scripts/preflight.sh
```

It reports: the hostname resolves on this host, the theme active, the Resend key accepted, the key's source (settings vs `wp-config.php`), the domain status, the three sequences, and the affiliate link. Fix what it flags before capturing, or tell the user what they need to do. Typical fixes, all from earlier runs:

- **Hostname doesn't resolve:** the site's own name needs an explicit A record in Cloudflare, because Resend's records under it stop the wildcard covering it. After the user adds it, this host's resolver can keep the old negative answer for up to 30 minutes. Wait in the background with a `getent hosts` loop, and don't keep asking the user.
- **Key read from `wp-config.php`:** the settings shot then reads "Set in wp-config.php." where a buyer sees "Leave this as it is to keep the stored key." and **Remove key**. The key belongs in the saved settings.
- **Sequences not Live:** an empty Affiliate link makes Resend refuse every automation (`AFFILIATE_URL has no fallback value`, in `wp-content/debug.log`). Save the sample `https://example.com/your-affiliate-link`, then run `Affiliate_Engine_Theme_setup_run_all()`.
- **Domain verified:** that's the normal state. A full capture skips `05b-domain` and keeps the existing shot. A fresh 05b needs a pending domain, which is the user's call (it means deleting the domain in Resend). Don't arrange it on your own.

Never print the API key. Mask `re_…` in any output you show, and don't leave copies of `wp-config.php` around that hold it.

## 2. Capture, mark, build — one step at a time

Run each step separately and check its exit status. A pipe like `capture | tail -3 && build` hides a failed capture, and the guide then gets built from stale screenshots. That has happened.

```bash
.venv/bin/python tools/capture_setup_screens.py > "$LOG" 2>&1 || { tail -20 "$LOG"; exit 1; }
.venv/bin/python tools/mark_resend_shots.py
.venv/bin/python tools/build_affiliate_engine_guide.py --draft --out .tmp/affiliate-engine-guide/affiliate-engine-guide-draft.pdf
```

Use `--only NAME ...` to retake single shots. If the user asked only for a draft, stop here and show it. Build the final (`build_affiliate_engine_guide.py` with no arguments, which writes `deliverables/affiliate-engine-guide.pdf`) when they ask for it, or after a draft they've approved.

If a capture step fails, read the trace for the shot name (`line N, in shot_xxx`), then look at what the page actually shows. Render the section with `wp eval` or open the shot. The cause is usually the site's state or a change in the theme's markup, not the tool.

## 3. Verify

Run the mechanical checks:

```bash
.claude/skills/rebuild-affiliate-engine-guide/scripts/verify.sh
```

It covers: the zip listing, its modes, whether it matches affiliate-engine HEAD, and `php -l`; the workflow's label grep, read from the workflow itself so it never drifts; `pdfinfo`/`pdffonts`; DRAFT text; OCR of every shot for the test domain, account names and key fragments; and 90-dpi page renders for you to view.

Then do the parts that need eyes, because the script can't judge them:

- **Look at every changed screenshot at full size.** In past runs this found the real key's last four characters showing after the dots in the key field, and a theme text line sliced in half by a crop. OCR missed both: the four characters aren't in the forbidden list, and a half-cut line isn't a leak.
- **Look at the page renders** for widowed headings, stranded figures, a badge sliced across a page break, and overflow. Contact sheets of six pages are a fast way to do it.
- **A `MISSING` label:** check whether the guide still quotes it (`grep` the template). If it doesn't, the row is stale, so remove it from the workflow, as its rule says. If it does, the guide is wrong. The template text is the owner's, so report it and don't reword it.

Before you call something a regression, compare it with the committed guide (`git show HEAD:deliverables/affiliate-engine-guide.pdf`). Some flaws, like the block toolbar over the form in Step 8, were already there.

## 4. Report and record

Tell the user what was rebuilt (page count, bytes), what each check showed, anything you fixed in a tool, and anything left for them. Leave guide copy, theme bugs, and decisions about their Resend account or DNS to them. Add new lessons to the workflow's Known quirks. Don't commit or publish unless asked. Commit messages follow `Modified - <paths> - <summary incl. theme version>`.
