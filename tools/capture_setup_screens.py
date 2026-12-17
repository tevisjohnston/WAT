#!/usr/bin/env python3
"""Capture the WordPress admin screen-shots for affiliate-engine-guide.pdf from the affiliate-engine-guide test site.

affiliate-engine-guide is a buyer-style install with the theme uploaded from a zip; --site affiliate-engine
drives the dev site instead.

Logs in as user 1 with auth cookies minted by WP-CLI inside the container, so no
password is needed; the session token is destroyed again on exit. Every value
that would identify the test install (the site name, the domain and its
DNS record names, the From line, the Reply-to, mailing and admin addresses, the
affiliate URL, page statuses) is replaced in the DOM before the shot and never
saved.

The Permalinks, Add Theme, Upload and Activate shots (01-04) run with the site
switched to twentytwentyfive, as a buyer sees them before activating, and back. The theme's
seeder is guarded by the affiliate-engine_pages_created flag, which this tool
checks first, so switching back creates no pages.

Usage:
    .venv/bin/python tools/capture_setup_screens.py [--site affiliate-engine-guide|affiliate-engine] [--only 05-settings ...]
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

# Container and host per site; main() sets CONTAINER, HOST and BASE from --site.
SITES = {
    "affiliate-engine-guide": ("affiliate-engine-guide-wordpress-1", "affiliate-engine-guide.affiliatemarketconnect.com"),
    "affiliate-engine": ("affiliate-engine-wordpress-1", "affiliate-engine.affiliatemarketconnect.com"),
}
CONTAINER, HOST = SITES["affiliate-engine-guide"]
BASE = f"https://{HOST}"
WAT = Path(__file__).resolve().parent.parent
OUT = WAT / ".tmp" / "affiliate-engine-guide" / "screens"

SITE_NAME = "My Site"
SITE_URL = "https://yoursite.com"
SAMPLE_DOMAIN = "yoursite.com"
SAMPLE_EMAIL = "you@yoursite.com"
SAMPLE_ADDRESS = "123 Main Street, Springfield, IL 62701, USA"
SAMPLE_URL = "https://example.com/your-affiliate-link"

# [real, sample] text swaps; main() fills it from the site's own values.
SWAPS: list[list[str]] = []

# Dev page IDs, looked up by slug at start-up.
PAGE_SLUGS = {"landing": "landing-2", "privacy": "privacy"}

MARK_JS = """
([rect, label, pad, side]) => {
  const box = document.createElement('div');
  box.className = 'wat-mark';
  Object.assign(box.style, {
    position: 'absolute', zIndex: 2147483646, pointerEvents: 'none',
    left: (rect.x - pad) + 'px', top: (rect.y - pad) + 'px',
    width: (rect.width + pad * 2) + 'px', height: (rect.height + pad * 2) + 'px',
    border: '3px solid #e11d48', borderRadius: '8px', boxSizing: 'border-box',
    boxShadow: '0 0 0 3px rgba(225,29,72,.18)'
  });
  document.body.appendChild(box);
  if (label) {
    const tag = document.createElement('div');
    tag.className = 'wat-mark';
    tag.textContent = label;
    const round = /^[0-9]+$/.test(label);
    Object.assign(tag.style, {
      position: 'absolute', zIndex: 2147483647, pointerEvents: 'none',
      left: (side === 'right' ? rect.x + rect.width + pad + 10 : rect.x - pad - 14) + 'px',
      top: (side === 'right' ? rect.y + rect.height / 2 - 14 : rect.y - pad - 14) + 'px',
      minWidth: '28px', height: '28px', padding: round ? '0' : '0 10px',
      borderRadius: '14px', background: '#e11d48', color: '#fff',
      font: '700 15px/28px -apple-system, "Segoe UI", Roboto, sans-serif',
      textAlign: 'center', whiteSpace: 'nowrap', boxSizing: 'border-box',
      boxShadow: '0 1px 3px rgba(0,0,0,.3)'
    });
    document.body.appendChild(tag);
  }
}
"""


# ---------------------------------------------------------------------------
# WP-CLI
# ---------------------------------------------------------------------------

def wp(*args: str) -> str:
    result = subprocess.run(
        ["docker", "exec", CONTAINER, "wp", "--allow-root", *args],
        check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()


def wp_eval(php: str) -> str:
    return wp("eval", php)


def mint_session() -> dict:
    php = r'''$exp = time() + 3600;
$t = WP_Session_Tokens::get_instance( 1 )->create( $exp );
echo json_encode( array(
  "token"   => $t,
  "cookies" => array(
    array( SECURE_AUTH_COOKIE, wp_generate_auth_cookie( 1, $exp, "secure_auth", $t ) ),
    array( LOGGED_IN_COOKIE, wp_generate_auth_cookie( 1, $exp, "logged_in", $t ) ),
  ),
) );'''
    return json.loads(wp_eval(php))


def destroy_session(token: str) -> None:
    wp_eval(f'WP_Session_Tokens::get_instance( 1 )->destroy( "{token}" );')


def page_snapshot() -> str:
    return wp("post", "list", "--post_type=page", "--fields=ID,post_status", "--format=csv")


# ---------------------------------------------------------------------------
# Page helpers
# ---------------------------------------------------------------------------

def doc_rect(page: Page, selector: str, frame_selector: str | None = None) -> dict:
    """Bounding box of an element in document coordinates of the top page."""
    if frame_selector:
        # Playwright already returns an iframe element's box in the top page's viewport.
        box = page.frame_locator(frame_selector).locator(selector).first.bounding_box()
    else:
        box = page.locator(selector).first.bounding_box()
    if box is None:
        raise RuntimeError(f"not visible: {selector}")
    scroll = page.evaluate("() => [window.scrollX, window.scrollY]")
    return {"x": box["x"] + scroll[0], "y": box["y"] + scroll[1], "width": box["width"], "height": box["height"]}


def mark(page: Page, selector: str, label: str = "", pad: int = 5, frame: str | None = None,
         side: str = "left") -> None:
    page.evaluate(MARK_JS, [doc_rect(page, selector, frame), label, pad, side])


def mark_union(page: Page, selectors: list[str], label: str = "", pad: int = 12) -> None:
    """One box round several elements: a whole settings section, which has no wrapper."""
    rects = [doc_rect(page, s) for s in selectors]
    x0, y0 = min(r["x"] for r in rects), min(r["y"] for r in rects)
    x1 = max(r["x"] + r["width"] for r in rects)
    y1 = max(r["y"] + r["height"] for r in rects)
    page.evaluate(MARK_JS, [{"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0}, label, pad, "left"])


def tag(page: Page, selector: str, label: str, pad: int = 1) -> None:
    """A pill right of an element that is already boxed: MARK_JS's label without a second box."""
    mark(page, selector, label, pad=pad, side="right")
    page.evaluate("() => { const m = document.querySelectorAll('.wat-mark'); m[m.length - 2].remove(); }")


def hide_admin_menu(page: Page) -> None:
    """Blank the admin menu so a crop can start left of the content for a section box's badge."""
    page.evaluate("() => document.querySelectorAll('#adminmenuback, #adminmenuwrap')"
                  ".forEach(n => { n.style.visibility = 'hidden'; })")


def region(page: Page, selectors: list[str], pad: int = 24, left: int | None = None,
           right: int | None = None, top: int | None = None) -> dict:
    rects = [doc_rect(page, s) for s in selectors]
    x0 = min(r["x"] for r in rects) - pad
    y0 = min(r["y"] for r in rects) - pad
    x1 = max(r["x"] + r["width"] for r in rects) + pad
    y1 = max(r["y"] + r["height"] for r in rects) + pad
    if left is not None:
        x0 = left
    if right is not None:
        x1 = right
    if top is not None:
        y0 = top
    width = page.evaluate("() => document.documentElement.scrollWidth")
    x0, y0 = max(0, x0), max(0, y0)
    return {"x": x0, "y": y0, "width": min(width, x1) - x0, "height": y1 - y0}


def site_swaps() -> list[list[str]]:
    """The site's identifying values, each paired with its sample, longest first."""
    real = json.loads(wp_eval(r'''$s = Affiliate_Engine_Theme_get_settings();
echo json_encode( array(
  "from_name" => $s["from_name"], "reply_to" => $s["reply_to"], "mailing" => $s["mailing_address"],
  "url" => $s["redirect_url"], "blogname" => get_option( "blogname" ), "admin" => get_option( "admin_email" ),
  "domain" => $s["domain"],
) );'''))
    label = HOST.split(".")[0]
    pairs = [
        [real["from_name"], SITE_NAME], [real["blogname"], SITE_NAME],
        [real["reply_to"], SAMPLE_EMAIL], [real["admin"], SAMPLE_EMAIL],
        [real["mailing"], SAMPLE_ADDRESS], [real["url"], SAMPLE_URL],
    ]
    pairs = [p for p in pairs if len(p[0]) > 2]
    pairs.sort(key=lambda p: -len(p[0]))
    # Resend names records relative to the zone (resend._domainkey.affiliate-engine-guide,
    # links.affiliate-engine-guide); a buyer's apex domain gives the bare names. Both go
    # first: the Site Title may be the label itself. The domain may
    # differ from the site's host (wp-track on affiliate-engine), so it is cut too.
    first = [[HOST, SAMPLE_DOMAIN], ["." + label, ""]]
    domain = real["domain"]
    if domain and domain != HOST:
        first = [[domain, SAMPLE_DOMAIN], ["." + domain.split(".")[0], ""]] + first
    return first + pairs


def disguise(page: Page) -> None:
    """Hide what identifies the test install."""
    page.evaluate(
        """([name, swaps]) => {
          const a = document.querySelector('#wp-admin-bar-site-name > a');
          if (a) { a.lastChild.textContent = name; }
          // The admin's Gravatar can be a real photo.
          document.querySelectorAll('#wpadminbar img.avatar').forEach(i => { i.style.visibility = 'hidden'; });
          document.querySelectorAll('.notice, .update-nag, #wp-admin-bar-comments')
            .forEach(n => n.remove());
          const swap = s => swaps.reduce((t, [from, to]) => t.split(from).join(to), s);
          const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          while (walker.nextNode()) { const n = walker.currentNode; n.data = swap(n.data); }
          document.querySelectorAll('input:not([type=password]):not([type=hidden]), textarea').forEach(el => {
            el.value = swap(el.value); el.placeholder = swap(el.placeholder);
          });
        }""",
        [SITE_NAME, SWAPS],
    )


def open_admin(page: Page, path: str) -> None:
    page.goto(BASE + path, wait_until="load")
    page.wait_for_timeout(600)
    disguise(page)


def open_editor(page: Page, post_id: int) -> None:
    page.goto(f"{BASE}/wp-admin/post.php?post={post_id}&action=edit", wait_until="load")
    page.wait_for_function(
        "() => window.wp && wp.data && wp.data.select('core/block-editor').getBlocks().length > 0",
        timeout=60000,
    )
    # A user left in the Code editor has no canvas iframe to wait for (affiliate-engine's
    # user 1 was, 2026-11-11). Switching is saved to their preferences.
    page.evaluate(
        """() => { if (wp.data.select('core/editor').getEditorMode() !== 'visual') {
             wp.data.dispatch('core/editor').switchEditorMode('visual'); } }"""
    )
    page.evaluate(
        """() => {
          const p = wp.data.dispatch('core/preferences');
          p.set('core/edit-post', 'welcomeGuide', false);
          p.set('core', 'fixedToolbar', false);
        }"""
    )
    page.frame_locator('iframe[name="editor-canvas"]').locator(".wp-block-post-content, .is-root-container").first.wait_for()
    page.wait_for_timeout(2500)  # ServerSideRender previews, fonts
    disguise(page)


def shoot(page: Page, name: str, clip: dict | None = None) -> None:
    path = OUT / f"{name}.png"
    if clip:
        page.screenshot(path=str(path), clip=clip, full_page=True)
    else:
        page.screenshot(path=str(path))
    print(f"  {path.relative_to(WAT)}")


# ---------------------------------------------------------------------------
# Shots
# ---------------------------------------------------------------------------

def shot_permalinks(page: Page, ids: dict) -> None:
    open_admin(page, "/wp-admin/options-permalink.php")
    page.check("#permalink-input-post-name")
    # The structure examples and the Optional section's help text print the
    # dev site's own address.
    page.evaluate(
        """([base, url]) => {
          const walker = document.createTreeWalker(document.querySelector('.wrap'), NodeFilter.SHOW_TEXT);
          while (walker.nextNode()) {
            const n = walker.currentNode;
            if (n.data.includes(base)) { n.data = n.data.split(base).join(url); }
          }
        }""",
        [BASE, SITE_URL],
    )
    mark(page, "#permalink-input-post-name >> xpath=..", "1", pad=4)
    mark(page, "#submit", "2")
    shoot(page, "01-permalinks", region(page, [".wrap h1", "#submit"], pad=28, left=0, right=1366, top=32))


def shot_add_new(page: Page, ids: dict) -> None:
    open_admin(page, "/wp-admin/themes.php")
    mark(page, "a.page-title-action", "1")
    shoot(page, "02-add-new-theme", {"x": 0, "y": 32, "width": 575, "height": 300})


def shot_upload(page: Page, ids: dict) -> None:
    open_admin(page, "/wp-admin/theme-install.php")
    page.click(".upload-view-toggle")
    page.locator(".upload-theme").wait_for(state="visible")
    mark(page, ".upload-view-toggle", "1")
    mark(page, "#themezip", "2")
    mark(page, "#install-theme-submit", "3")
    shoot(page, "03-upload-theme", region(page, [".wrap h1", ".upload-theme .wp-upload-form"], pad=40, left=0, right=1366, top=32))


def shot_activate(page: Page, ids: dict) -> None:
    open_admin(page, "/wp-admin/themes.php")
    card = ".theme[data-slug='affiliate-engine']"
    page.hover(card)
    page.wait_for_timeout(300)
    # Badges follow Step 4's list: the card, then Activate.
    mark(page, card, "1", pad=4)
    mark(page, f"{card} a.activate", "2")
    shoot(page, "04-activate-theme", region(page, [card, ".theme.active"], pad=28))


def shot_settings(page: Page, ids: dict) -> None:
    open_admin(page, "/wp-admin/options-general.php?page=affiliate-engine-settings")
    # The key field's mask ends in the real key's last four characters; show
    # only the dots. Fails loudly if the field is missing or not masked.
    page.evaluate(
        """() => {
          const k = document.querySelector('#affiliate-engine-resend-api-key');
          const dots = k.value.replace(/[^\\u2022]/g, '');
          if (!dots) { throw new Error('API key field shows no mask'); }
          k.value = dots;
        }"""
    )
    for n, field in enumerate(["resend-api-key", "sending-domain", "from-name", "from-local",
                               "reply-to", "mailing-address", "redirect-url"], 1):
        mark(page, f"#affiliate-engine-{field}", str(n))
    mark(page, "#submit", "8")
    shoot(page, "05-settings", region(page, [".wrap h1", "#submit"], pad=28, left=0, right=1366, top=32))


def shot_domain(page: Page, ids: dict) -> None:
    open_admin(page, "/wp-admin/options-general.php?page=affiliate-engine-settings")
    h2 = "#affiliate-engine-domain"
    table = "xpath=//h2[@id='affiliate-engine-domain']/following-sibling::table[1]"
    check = "xpath=//h2[@id='affiliate-engine-domain']/following-sibling::form[1]//button"
    # The "Open yoursite.com in Resend" link in the paragraph above the table.
    link = ("xpath=(//h2[@id='affiliate-engine-domain']/following-sibling::p"
            "//a[contains(normalize-space(), ' in Resend')])[1]")
    page.locator(h2).scroll_into_view_if_needed()
    hide_admin_menu(page)
    # The link sits mid-sentence, so its badge would cover the "you:" before it;
    # a small gap in front of the link gives the badge room.
    page.locator(link).evaluate("a => { a.style.marginLeft = '18px'; }")
    # Badges follow Step 7's lists: the section (1), the link (2), the records
    # table (3), and Check (7, the last item of the Cloudflare list).
    mark_union(page, [h2, check], "1", pad=14)
    mark(page, link, "2", pad=3)
    mark(page, table, "3", pad=4)
    mark(page, check, "7")
    # Top room for the section badge, which stands 28px over the heading; less
    # below so the next section's heading stays out.
    top = int(doc_rect(page, h2)["y"]) - 36
    shoot(page, "05b-domain", region(page, [h2, check], pad=22, left=136, right=1366, top=top))


def shot_sequences(page: Page, ids: dict) -> None:
    open_admin(page, "/wp-admin/options-general.php?page=affiliate-engine-settings")
    h2 = "#affiliate-engine-sequences"
    page.locator(h2).scroll_into_view_if_needed()
    shoot(page, "05c-sequences", region(page, [h2, "#affiliate-engine-setup"], pad=12, left=160, right=1366))


def _section_list(page: Page, title: str, name: str) -> None:
    """Box a settings section's heading-to-list (1) and each page link in it (2), and shoot it.

    The list's lines are 24px apart, too close for a badge on each link: they
    stacked over each other. The items get more room, and each link a left gap
    like 05b's, so its badge clears the section box's border. The section's blocks
    shrink to their text's width, so the box and crop fit the guide's half-width
    figure, and the rest of the page is hidden. Nothing is saved.
    """
    hide_admin_menu(page)
    h2 = f"xpath=//h2[normalize-space()='{title}']"
    ul = f"{h2}/following-sibling::ul[1]"
    count = page.evaluate(
        """(title) => {
          const h2 = [...document.querySelectorAll('.wrap h2')].find(h => h.textContent.trim() === title);
          let n = h2; const keep = new Set([h2]);
          while ((n = n.nextElementSibling) && n.tagName !== 'UL') { keep.add(n); }
          keep.add(n);
          keep.forEach(k => { k.style.width = 'fit-content'; });
          n.querySelectorAll('li').forEach(li => { li.style.marginBottom = '20px'; });
          n.querySelectorAll('li > a').forEach(a => { a.style.marginLeft = '22px'; });
          [...h2.parentElement.children].forEach(c => { if (!keep.has(c)) { c.style.visibility = 'hidden'; } });
          return keep.size - 1;
        }""",
        title,
    )
    # The heading, every block after it, and the list: the paragraph can be the widest.
    section = [h2] + [f"{h2}/following-sibling::*[{k}]" for k in range(1, count + 1)]
    mark_union(page, section, "1", pad=14)
    for n in range(1, page.locator(f"{ul}/li").count() + 1):
        mark(page, f"{ul}/li[{n}]/a", "2", pad=4)
    top = int(doc_rect(page, h2)["y"]) - 36
    shoot(page, name, region(page, section, pad=22, left=136, top=top))


def _status_all_draft(page: Page) -> None:
    # A buyer who has just activated sees every seeded page as a draft.
    page.evaluate(
        """() => document.querySelectorAll('.wrap ul li').forEach(li => {
             const t = li.lastChild; if (t && t.nodeType === 3) { t.textContent = ' \\u2014 draft'; }
           })"""
    )


def shot_landing_list(page: Page, ids: dict) -> None:
    open_admin(page, "/wp-admin/options-general.php?page=affiliate-engine-settings")
    _status_all_draft(page)
    # Badges follow Step 8's list: the section (1), each page's link (2).
    _section_list(page, "Your landing pages", "06-landing-list")


def shot_editor(page: Page, ids: dict) -> None:
    open_editor(page, ids["landing"])
    page.evaluate(
        """() => {
          const be = wp.data.select('core/block-editor');
          const id = be.getClientIdsWithDescendants().find(c => be.getBlockName(c) === 'affiliate-engine/optin-form');
          wp.data.dispatch('core/block-editor').selectBlock(id);
          wp.data.dispatch('core/edit-post').openGeneralSidebar('edit-post/block');
        }"""
    )
    page.wait_for_timeout(1200)
    # Scroll the canvas so the selected form is in view.
    page.frame_locator('iframe[name="editor-canvas"]').locator(".wp-block-affiliate-engine-optin-form").first.scroll_into_view_if_needed()
    page.wait_for_timeout(800)
    panel = page.locator(".components-panel__body", has=page.locator("button", has_text="Form")).first
    if "is-opened" not in (panel.get_attribute("class") or ""):
        panel.locator("button", has_text="Form").click()
        page.wait_for_timeout(400)
    form = ".components-panel__body.is-opened:has(button:text-is('Form'))"
    # Badges follow Step 8's list: the form, the panel, its fields in sidebar order, Publish.
    mark(page, ".wp-block-affiliate-engine-optin-form", "1", pad=2, frame='iframe[name="editor-canvas"]')
    mark(page, form, "2", pad=2)
    for n, label in (("3", "Button text"), ("4", "Email field label"), ("5", "Name field label")):
        mark(page, f"{form} .components-base-control:has(label:text-is('{label}')) input", n, pad=3)
    mark(page, f"{form} select", "6", pad=3)
    mark(page, ".editor-post-publish-button__button", "7", pad=4)
    shoot(page, "07-editor-publish", {"x": 0, "y": 0, "width": 1366, "height": 780})


def shot_reading(page: Page, ids: dict) -> None:
    open_admin(page, "/wp-admin/options-reading.php")
    page.check("input[name='show_on_front'][value='page']")
    # Only published pages are listed. The dev site's published landing page is
    # Centered; relabel it so the example matches the Split page edited in shot 07.
    page.evaluate(
        """() => {
          const s = document.querySelector('#page_on_front');
          // A freshly seeded site has every landing page in draft, so none is listed.
          let pub = [...s.options].find(o => o.textContent.startsWith('Landing Page'));
          if (!pub) { pub = new Option('', 'wat-landing'); s.add(pub); }
          pub.textContent = 'Landing Page \\u2014 Split'; s.value = pub.value;
        }"""
    )
    mark(page, "input[name='show_on_front'][value='page'] >> xpath=..", "1", pad=4)
    page.evaluate("() => { const c = document.querySelector('#blog_public'); if (c) { c.checked = false; } }")
    mark(page, "#page_on_front", "2")
    mark(page, "#submit", "3")
    shoot(page, "08-reading", region(page, [".wrap h1", "#submit"], pad=28, left=0, right=1366, top=32))


def shot_legal_list(page: Page, ids: dict) -> None:
    open_admin(page, "/wp-admin/options-general.php?page=affiliate-engine-settings")
    _status_all_draft(page)
    # Badges follow Step 10's list: the section (1), each legal page's link (2).
    # Publish (3) is on 10-legal-editor, a supplied shot (mark_resend_shots.py).
    _section_list(page, "Your legal pages", "09-legal-list")


def shot_privacy(page: Page, ids: dict) -> None:
    open_admin(page, "/wp-admin/options-privacy.php")
    # A native dropdown's open list cannot be screen-shotted, so show it as a list box.
    page.evaluate(
        """() => {
          const s = document.querySelector('#page_for_privacy_policy');
          s.size = s.options.length;
          Object.assign(s.style, { height: 'auto', minWidth: '260px', padding: '4px', backgroundImage: 'none' });
          [...s.options].forEach(o => { o.style.padding = '7px 8px'; });
        }"""
    )
    page.wait_for_timeout(200)
    selected = page.evaluate("() => document.querySelector('#page_for_privacy_policy').value")
    theirs = "#page_for_privacy_policy option[value='%s']"
    # Badges follow Step 11's list: the dropdown (1), the theme's Privacy Policy
    # (2), Use This Page (3). Both Privacy Policy entries are boxed, each with a pill.
    mark(page, "#page_for_privacy_policy", "1", pad=5)
    mark(page, theirs % selected, "", pad=1)
    tag(page, theirs % selected, "✓ WordPress’s own draft — skip")
    mark(page, theirs % ids["privacy"], "2", pad=1)
    tag(page, theirs % ids["privacy"], "Choose this one")
    mark(page, "#set-page", "3")
    shoot(page, "11-privacy", region(page, ["#page_for_privacy_policy", "#set-page",
                                            "xpath=//th[contains(., 'Change your Privacy Policy page')]"],
                                     pad=28, left=340, right=1366))


SHOTS = {
    "01-permalinks": ("inactive", shot_permalinks),
    "02-add-new-theme": ("inactive", shot_add_new),
    "03-upload-theme": ("inactive", shot_upload),
    "04-activate-theme": ("inactive", shot_activate),
    "05-settings": ("active", shot_settings),
    "05b-domain": ("active", shot_domain),
    "05c-sequences": ("active", shot_sequences),
    "06-landing-list": ("active", shot_landing_list),
    "07-editor-publish": ("active", shot_editor),
    "08-reading": ("active", shot_reading),
    "09-legal-list": ("active", shot_legal_list),
    "11-privacy": ("active", shot_privacy),
}


def run(page: Page, names: list[str], ids: dict) -> None:
    for name in names:
        print(name)
        SHOTS[name][1](page, ids)
        page.evaluate("() => document.querySelectorAll('.wat-mark').forEach(n => n.remove())")


def main() -> int:
    global CONTAINER, HOST, BASE, SWAPS
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", choices=list(SITES), default="affiliate-engine-guide", help="the site to capture (default affiliate-engine-guide)")
    parser.add_argument("--only", nargs="*", choices=list(SHOTS), help="capture just these shots")
    args = parser.parse_args()
    CONTAINER, HOST = SITES[args.site]
    BASE = f"https://{HOST}"
    names = list(args.only or SHOTS)
    OUT.mkdir(parents=True, exist_ok=True)

    if wp("option", "get", "stylesheet") != "affiliate-engine":
        print("ERROR: affiliate-engine must be the active theme on the site", file=sys.stderr)
        return 1
    if any(SHOTS[n][1] in (shot_domain, shot_sequences) for n in names):
        key = wp_eval('echo Affiliate_Engine_Theme_check_key()["status"];')
        if key != "ok":
            print(f"ERROR: the site's Resend API key is not usable (status: {key}); save a Full access "
                  "key and the domain in Settings › Affiliate Engine Settings first", file=sys.stderr)
            return 1
    # 05b needs the pending domain (records table and Check); a verified site
    # shows neither. A full run keeps the existing 05b; see the workflow's step 3.
    if "05b-domain" in names:
        status = wp_eval('echo Affiliate_Engine_Theme_domain_send_status( Affiliate_Engine_Theme_domain_get() );')
        if status == "verified":
            if args.only:
                print("ERROR: 05b-domain needs a pending domain; this site's is verified", file=sys.stderr)
                return 1
            names.remove("05b-domain")
            print("skipping 05b-domain: the domain is verified, so the existing shot is kept")
    ids = {k: int(wp_eval(f'echo get_page_by_path( "{slug}" )->ID;')) for k, slug in PAGE_SLUGS.items()}
    SWAPS = site_swaps()

    inactive = [n for n in names if SHOTS[n][0] == "inactive"]
    active = [n for n in names if SHOTS[n][0] == "active"]

    session = mint_session()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", args=["--no-sandbox"])
            ctx = browser.new_context(viewport={"width": 1366, "height": 900}, device_scale_factor=2)
            ctx.add_cookies([
                {"name": n, "value": v, "domain": HOST, "path": "/", "secure": True, "httpOnly": True}
                for n, v in session["cookies"]
            ])
            page = ctx.new_page()

            run(page, active, ids)

            if inactive:
                if wp("option", "get", "affiliate-engine_pages_created") != "1":
                    raise RuntimeError("seed flag not set; re-activating would seed pages")
                before = page_snapshot()
                wp("theme", "activate", "twentytwentyfive")
                try:
                    run(page, inactive, ids)
                finally:
                    wp("theme", "activate", "affiliate-engine")
                    after = page_snapshot()
                    if wp("option", "get", "stylesheet") != "affiliate-engine" or before != after:
                        raise RuntimeError("site not restored: check the active theme and pages")
                    print("site restored: affiliate-engine active, pages unchanged")
            browser.close()
    finally:
        destroy_session(session["token"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
