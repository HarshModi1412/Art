"""What every public page shares: contact details, header, footer, styles.

The two home pages, the pages in geo.py, the legal pages and the proof pages
(proof.py) each used to carry their own header, footer, prices and logo, and
they drifted apart: a page with no way to contact us, a phone menu that
vanished, one price on one page and a different one on the next. There is now
one copy of each, here.

Rules this file keeps:
  * No script is needed for anything in the header or footer. The phone menu is
    a <details> element, so it works on the pages that carry no JavaScript.
  * No person is named on any public page. Contact is one address and one
    Instagram account.
  * Prices come from pricing.py and nowhere else.
  * Sign-ups and paid plans are open only while legal.ready() is true: people
    are asked to agree to terms, so those terms have to say who runs this.
"""
from __future__ import annotations

import html as _html
import json
import os
import re
from urllib.parse import quote

from backend.core import legal, pricing

PRODUCT = "One Tap Manager"
INSTAGRAM_HANDLE = "@onetapmanager"
INSTAGRAM_URL = "https://www.instagram.com/onetapmanager/"

# The done-for-you audit for Indian Shopify brands. One place, so the page, the
# refund policy and the questions cannot disagree.
AUDIT_PRICE_INR = 4999
AUDIT_DAYS = 5              # working days
AUDIT_SEND_WITHIN = 7       # days the shop has to send the messages
AUDIT_RESULT_DAYS = 30      # days the orders are counted for


def esc(v) -> str:
    return _html.escape(str(v if v is not None else ""), quote=True)


def contact_email() -> str:
    return legal.contact_email()


def mailto(subject: str = "", body: str = "") -> str:
    q = []
    if subject:
        q.append("subject=" + quote(subject))
    if body:
        q.append("body=" + quote(body))
    return f"mailto:{contact_email()}" + ("?" + "&".join(q) if q else "")


def audit_price() -> str:
    return "₹" + f"{AUDIT_PRICE_INR:,}"


def audit_mailto() -> str:
    return mailto("Repeat Customer Audit",
                  "Hi,\n\nI would like a Repeat Customer Audit.\n\n"
                  "My store: \nWhat we sell: \nRoughly how many orders a month: \n")


def audit_refund() -> str:
    """The refund promise, word for word the same wherever it appears."""
    return (f"Send our messages within {AUDIT_SEND_WITHIN} days of getting your audit. If orders "
            f"from those quiet customers do not reach {audit_price()} in the {AUDIT_RESULT_DAYS} "
            "days after that, you get a full refund.")


# ---------------------------------------------------------------------------
# sign-ups and paid plans
# ---------------------------------------------------------------------------
def signups_open() -> bool:
    return legal.ready()


def paused_message() -> str:
    return ("New sign-ups and paid plans are paused for a short while. Existing accounts work as "
            f"usual. Write to {contact_email()} and we will tell you when they open again.")


def trial_button(cls: str = "btn btn-primary", label: str = "") -> str:
    """The trial button. It opens the sign-up form, or, while sign-ups are
    paused, the same panel with a plain explanation and how to reach us."""
    text = label or f"Start your {pricing.TRIAL_DAYS}-day free trial"
    if not signups_open():
        text = "Ask us about the free trial"
    return (f'<button class="{cls}" type="button" onclick="openSignup(\'free\')">'
            f"{esc(text)}</button>")


def trial_link(home: str, label: str) -> str:
    """The same thing on pages with no script: a link that opens the form."""
    text = label if signups_open() else "Ask us about the free trial"
    return f'<a class="cta btn btn-primary" href="{esc(home)}?signup=1">{esc(text)}</a>'


def paused_note() -> str:
    if signups_open():
        return ""
    mail = contact_email()
    text = esc(paused_message()).replace(esc(mail), f'<a href="{esc(mailto("Free trial"))}">{esc(mail)}</a>')
    return f'<p class="paused">{text}</p>'


# ---------------------------------------------------------------------------
# prices
# ---------------------------------------------------------------------------
def _inr(n: float) -> str:
    from backend.core import currency
    return currency.fmt(n, "INR", decimals=0)


BILLING_LINE = ("Each payment covers 30 days. Nothing renews on its own: when the 30 days end, "
                "you choose whether to pay again.")

_PLAN_LINES = {
    "pro": ["Sales reports in plain words",
            "Who your best customers are, and who stopped buying",
            "Messages to customers who stopped buying, written for you",
            "Reorder alerts and ready-to-send supplier orders",
            "Instagram posts planned, captioned and scheduled",
            "Reviews and complaints grouped by problem",
            "Your own selling website",
            "Unlimited AI writing"],
    "promax": ["Everything in Pro",
               "AI product photos made from your own product photo",
               "A picture for every planned Instagram post",
               "Short AI product clips"],
}


def plan_cards(ccy: str, buttons: bool = True, home: str = "/") -> str:
    """Trial, Pro and Pro Max, the same on every page that shows them."""
    P = pricing.PLANS
    zero = "₹0" if ccy == "INR" else "$0"
    days = pricing.TRIAL_DAYS

    def btn(kind: str) -> str:
        if buttons:
            return trial_button(f"btn {kind}", "Start the free trial")
        return trial_link(home, "Start the free trial").replace("btn-primary", kind)

    def ul(items):
        return "<ul>" + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>"

    gpt = ('<p class="small" data-chatgpt-plan hidden>Use your ChatGPT plan for AI writing (ChatGPT '
           'Plus or Pro) <a href="https://help.openai.com/articles/20001542" target="_blank" '
           'rel="noopener">How using your ChatGPT plan works</a></p>') if buttons else ""
    packs = pricing.packs_for(ccy)
    extra = (f" If you use up the month's AI credits, you can buy more in the app, from "
             f"{packs[0]['price_label']} for {packs[0]['name']}.") if packs else ""
    return f"""<div class="plans">
<div class="plan"><h3>Free trial</h3><p class="price">{zero} <span>for {days} days</span></p>
{ul([f"Everything in Pro for {days} days", "No card needed", "Your data is kept when it ends"])}
{btn("btn-primary")}</div>
<div class="plan"><h3>Pro</h3><p class="price">{esc(pricing.price_label(P["pro"], ccy))} <span>a month</span></p>
{ul(_PLAN_LINES["pro"])}{gpt}
{btn("btn-ghost")}</div>
<div class="plan"><h3>Pro Max</h3><p class="price">{esc(pricing.price_label(P["promax"], ccy))} <span>a month</span></p>
{ul(_PLAN_LINES["promax"])}{gpt}
{btn("btn-ghost")}</div>
</div>
<p class="small">The trial includes everything in Pro. AI product photos and clips come with paid Pro Max. After {days} days you choose Pro or Pro Max; there is
no free plan. {BILLING_LINE} We never take a share of your sales.{esc(extra)}</p>
{paused_note()}"""


def tools_table() -> str:
    """What separate apps cost, in rupees. The one comparison on the site."""
    c = pricing.stack_comparison()
    rows = "".join(f"<tr><td>{esc(r['category'])}</td><td>{esc(_inr(r['typical_inr']))}</td></tr>"
                   for r in c["rows"])
    return (f'<div class="scroll"><table class="money"><thead><tr><th>Separate app</th>'
            f"<th>Typical price a month</th></tr></thead><tbody>{rows}"
            f"<tr class=\"sum\"><td>Five apps together</td><td>{esc(_inr(c['typical_total_inr']))}</td></tr>"
            f"<tr class=\"sum\"><td>{PRODUCT} Pro</td><td>{esc(_inr(c['ours_inr']))}</td></tr>"
            f"</tbody></table></div>"
            '<p class="small">Typical monthly prices gathered from the app listings in September 2026, '
            "before any charge on your sales. A guide, not a quote: your own apps may cost more or "
            "less.</p>")


# ---------------------------------------------------------------------------
# styles
# ---------------------------------------------------------------------------
# System fonts only. No page asks a font CDN for anything, so no visitor's address
# is sent to a third party and nothing waits on one. Do not add one.
CSS = """
:root { --paper: #ffffff; --tint: #f4f3ef; --ink: #1b1d22; --ink-soft: #50555f; --line: #d9d8d2;
  --accent: #1E3A8A; --accent-ink: #162c69; --fill: #1E3A8A; --good: #1d6b43; }
@media (prefers-color-scheme: dark) { :root { --paper: #15171b; --tint: #1c1f24; --ink: #eceef1;
  --ink-soft: #b1b6bf; --line: #343841; --accent: #9db8f5; --accent-ink: #bccff9; --fill: #2f55b8;
  --good: #7fd0a4; } }
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; scroll-padding-top: 84px; }
body { margin: 0; background: var(--paper); color: var(--ink); font: 17px/1.6 -apple-system, BlinkMacSystemFont,
  "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans Devanagari", "Nirmala UI", sans-serif; }
h1, h2, h3 { line-height: 1.22; letter-spacing: -.012em; margin: 0; }
a { color: var(--accent); }
a:hover { color: var(--accent-ink); }
a:focus-visible, button:focus-visible, input:focus-visible, summary:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
.wrap { max-width: 1080px; margin: 0 auto; padding: 0 24px; }
.small { font-size: 15px; color: var(--ink-soft); }
.scroll { overflow-x: auto; }
.skip-link, .skip { position: absolute; left: -9999px; }
.skip-link:focus, .skip:focus { left: 12px; top: 12px; z-index: 100; background: var(--paper); color: var(--ink); padding: 10px 14px; border: 2px solid var(--accent); }

.btn { display: inline-block; border-radius: 4px; padding: 12px 20px; min-height: 48px; font: inherit; font-size: 16px; font-weight: 600;
  line-height: 1.4; text-align: center; text-decoration: none; border: 1px solid var(--fill); cursor: pointer; }
.btn-primary, a.btn-primary { background: var(--fill); color: #fff; }
.btn-primary:hover { background: var(--accent-ink); border-color: var(--accent-ink); color: #fff; }
.btn-ghost, a.btn-ghost { background: transparent; color: var(--accent); border-color: var(--accent); }
.btn-ghost:hover { background: var(--tint); }
@media (prefers-color-scheme: dark) { .btn-primary:hover { background: #3a63cc; border-color: #3a63cc; } }

.site-util { background: var(--tint); border-bottom: 1px solid var(--line); font-size: 14px; }
.site-util .wrap { display: flex; flex-wrap: wrap; align-items: center; column-gap: 22px; }
.site-util a { display: inline-flex; align-items: center; min-height: 44px; color: var(--ink-soft); text-decoration: none; }
.site-util a:hover { color: var(--ink); text-decoration: underline; }
.region { display: inline-flex; gap: 14px; margin-left: auto; }
.region a[aria-current] { color: var(--ink); font-weight: 700; box-shadow: inset 0 -2px 0 var(--accent); }
.site-bar { position: sticky; top: 0; z-index: 20; background: var(--paper); border-bottom: 1px solid var(--line); }
.site-bar .wrap { display: flex; align-items: center; gap: 24px; min-height: 66px; }
.brand { display: inline-flex; align-items: center; gap: 10px; min-height: 44px; font-weight: 700; font-size: 18px; color: var(--ink); text-decoration: none; white-space: nowrap; }
.brand:hover { color: var(--ink); }
.brand-mark { width: 32px; height: 32px; border-radius: 4px; background: #1E3A8A; color: #fff; display: grid; place-items: center; font-size: 14px; font-weight: 700; }
.site-links { display: flex; align-items: center; gap: 22px; margin-left: auto; font-size: 15.5px; }
.site-links a { display: inline-flex; align-items: center; min-height: 44px; color: var(--ink); text-decoration: none; }
.site-links a:hover { text-decoration: underline; }
.site-bar .btn { padding: 9px 16px; min-height: 44px; font-size: 15px; white-space: nowrap; }
.menu { display: none; position: relative; }
.menu summary { list-style: none; cursor: pointer; display: inline-flex; align-items: center; min-height: 44px; padding: 0 14px; border: 1px solid var(--line); border-radius: 4px; font-weight: 600; font-size: 15px; }
.menu summary::-webkit-details-marker { display: none; }
.menu nav { position: absolute; right: 0; top: 52px; width: min(340px, calc(100vw - 32px)); max-height: calc(100vh - 90px); overflow-y: auto; background: var(--paper); border: 1px solid var(--line); border-radius: 4px; padding: 6px 0; box-shadow: 0 10px 24px rgba(0,0,0,.16); }
.menu nav a { display: flex; align-items: center; min-height: 46px; padding: 6px 18px; color: var(--ink); text-decoration: none; overflow-wrap: anywhere; }
.menu nav a:hover { background: var(--tint); }
.menu nav a[aria-current] { font-weight: 700; }
.menu .sep { border-top: 1px solid var(--line); margin: 6px 0; }
@media (max-width: 960px) {
  .site-links { display: none; } .menu { display: block; } .site-bar .wrap { gap: 10px; } .site-bar .app-btn { margin-left: auto; }
}
@media (max-width: 620px) {
  .wrap { padding: 0 16px; } .site-util .insta { display: none; } .site-util { font-size: 13.5px; }
  .site-util .wrap { column-gap: 12px; } .region { gap: 12px; }
  .site-bar .brand { font-size: 16px; gap: 8px; } .site-bar .btn { padding: 9px 11px; }
}
@media (max-width: 400px) { .site-bar .app-btn { display: none; } .menu { margin-left: auto; } }

.plans { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; margin: 26px 0 18px; align-items: stretch; }
.plan { border: 1px solid var(--line); border-radius: 4px; padding: 24px; display: flex; flex-direction: column; background: var(--paper); }
.plan h3 { font-size: 19px; }
.plan .price { font-size: 32px; font-weight: 700; margin: 8px 0 0; line-height: 1.2; color: var(--ink); }
.plan .price span { font-size: 16px; font-weight: 400; color: var(--ink-soft); }
.plan ul { list-style: none; padding: 0; margin: 16px 0 22px; flex: 1; }
.plan li { padding: 8px 0; margin: 0; border-top: 1px solid var(--line); font-size: 16px; line-height: 1.45; color: var(--ink); }
.plan .btn { width: 100%; margin: 0; }
@media (max-width: 860px) { .plans { grid-template-columns: 1fr; } }
.paused { border: 1px solid var(--line); border-left: 4px solid var(--accent); background: var(--tint); padding: 12px 16px; font-size: 16px; color: var(--ink); overflow-wrap: anywhere; }
table.money, .doc table { width: 100%; border-collapse: collapse; font-size: 16px; }
table.money th, table.money td { text-align: left; padding: 10px 12px 10px 0; border-bottom: 1px solid var(--line); vertical-align: top; }
table.money th { font-size: 15px; color: var(--ink-soft); font-weight: 600; }
table.money th:last-child, table.money td:last-child { text-align: right; padding-right: 0; font-variant-numeric: tabular-nums; }
table.money .sum td { font-weight: 700; }

.site-foot { background: var(--tint); border-top: 1px solid var(--line); margin-top: 72px; padding: 44px 0 36px; font-size: 15px; color: var(--ink-soft); }
.site-foot .cols { display: grid; grid-template-columns: 1.3fr 1fr 1fr 1fr; gap: 32px; }
.site-foot h2 { font-size: 15px; color: var(--ink); margin: 0 0 6px; letter-spacing: 0; }
.site-foot ul { list-style: none; margin: 0; padding: 0; }
.site-foot li { margin: 0; }
.site-foot li:empty { display: none; }
.site-foot a, .site-foot li button { display: inline-flex; align-items: center; min-height: 40px; color: var(--ink-soft); text-decoration: none; overflow-wrap: anywhere; }
.site-foot a:hover { color: var(--ink); text-decoration: underline; }
.site-foot .end { margin: 28px 0 0; padding-top: 18px; border-top: 1px solid var(--line); }
@media (max-width: 860px) { .site-foot .cols { grid-template-columns: 1fr 1fr; } }
@media (max-width: 620px) { .site-foot a { min-height: 44px; } }
@media (max-width: 520px) { .site-foot .cols { grid-template-columns: 1fr; gap: 24px; } }
"""


# ---------------------------------------------------------------------------
# header and footer
# ---------------------------------------------------------------------------
_HI = {"Your team": "आपकी टीम", "How it works": "कैसे काम करता है", "The audit": "ग्राहक ऑडिट", "The app": "ऐप", "Features": "सुविधाएँ", "Pricing": "कीमत",
       "Guides": "Guides", "Open the app": "ऐप खोलें", "Menu": "मेन्यू"}


def home_path(region: str) -> str:
    return "/in" if region == "in" else "/"


def region_links(region: str, here: str = "") -> str:
    """The country switch. On a page whose prices change, it stays on that page;
    anywhere else it goes to that country's home page. Either way the choice is
    remembered (main._remember_region)."""
    stay = here if here in ("/pricing", "/about", "/features", "/guides") else ""
    to = {"in": (stay or "/in") + "?region=in", "us": (stay or "/") + "?region=us"}

    def a(r, text, lang):
        cur = ' aria-current="true"' if r == region else ""
        return f'<a href="{to[r]}" hreflang="{lang}"{cur}>{text}</a>'
    return a("in", "India ₹", "en-IN") + a("us", "US $", "en-US")


def _nav(region: str, lang: str) -> list[tuple[str, str, str]]:
    t = (lambda s: _HI.get(s, s)) if lang == "hi" else (lambda s: s)
    items = [("/in#team", t("Your team"), ""), ("/in#morning", t("How it works"), "")] if region == "in" else []
    items += [("/features", t("Features"), ""), ("/pricing", t("Pricing"), ""),
              ("/guides", t("Guides"), "")]
    items += ([("/in", "English", ' lang="en"')] if lang == "hi"
              else [("/hi", "हिंदी", ' lang="hi" hreflang="hi"')])
    return items


def header(region: str = "us", here: str = "", lang: str = "en", main_id: str = "main",
           skip: str = "Skip to the main content") -> str:
    t = (lambda s: _HI.get(s, s)) if lang == "hi" else (lambda s: s)
    links = "".join(f'<a href="{h}"{x}{" aria-current=" + chr(34) + "page" + chr(34) if h == here else ""}>{esc(n)}</a>'
                    for h, n, x in _nav(region, lang))
    links = links.replace('<a href="/guides" aria-current="page">', '<a aria-current="page" href="/guides">')
    mail = f'<a href="{esc(mailto())}">{esc(contact_email())}</a>'
    insta = f'<a class="insta" href="{INSTAGRAM_URL}" rel="me noopener" target="_blank">Instagram {INSTAGRAM_HANDLE}</a>'
    reg = region_links(region, here)
    return f"""<a class="skip-link" href="#{main_id}">{esc(skip)}</a>
<header class="site-head">
<div class="site-util"><div class="wrap">{mail}{insta}<nav class="region" aria-label="Country and currency">{reg}</nav></div></div>
</header>
<div class="site-bar"><div class="wrap">
<a class="brand" href="{home_path(region)}"><span class="brand-mark" aria-hidden="true">1T</span>{PRODUCT}</a>
<nav class="site-links" aria-label="Site">{links}</nav>
<a class="btn btn-primary app-btn" href="/smart">{esc(t("Open the app"))}</a>
<details class="menu"><summary>{esc(t("Menu"))}</summary><nav aria-label="Menu">{links}
<a href="/smart">{esc(t("Open the app"))}</a><div class="sep"></div>{reg}
<div class="sep"></div>{mail}{insta}</nav></details>
</div></div>"""


_FEATURES = [("/features/win-back", "Bring back past customers"), ("/features/stock-reorder", "Low stock alerts"),
             ("/features/sales-analytics", "Sales reports"), ("/features/review-analysis", "Reviews and complaints"),
             ("/features/instagram-planner", "Instagram planner"), ("/features/ai-product-photos", "AI product photos"),
             ("/features/online-store", "Your own online store"), ("/features/gst-invoices", "GST invoices")]


def _guides(region: str) -> list[tuple[str, str]]:
    out = [("/guides/win-back-old-customers", "Win back old customers"),
           ("/guides/when-to-reorder-stock", "When to reorder stock"),
           ("/guides/sales-up-profit-down", "Sales up, profit down"),
           ("/guides/analyse-sales-excel", "Your sales in Excel"),
           ("/guides/gst-rate-clothes-jewellery-perfume", "GST rates in India"),
           ("/guides/repeat-customers-instagram-store", "Repeat buyers on Instagram"),
           ("/guides/analyse-product-reviews", "Reading your reviews"),
           ("/guides/software-for-small-online-sellers-india", "Software a small seller needs"),
           ("/guides/repeat-buyer-calculator", "Repeat buyer calculator"),
           ("/guides/free-lapsed-buyer-finder", "Free lapsed buyer finder"),
           ("/guides/free-review-complaint-finder", "Free review complaint finder"),
           ("/guides/best-ai-tools-small-online-sellers", "AI tools for small sellers"),
           ("/guides/stock-not-selling", "Stock that isn't selling"),
           ("/guides/whatsapp-win-back-without-api", "WhatsApp win-back, free"),
           ("/guides/app-lapsed-buyers-whatsapp-message", "An app for lapsed buyers"),
           ("/guides/customer-list-instagram-orders", "A customer list for Instagram"),
           ("/guides/imitation-jewellery-tarnish-complaints", "Tarnish complaints"),
           ("/guides/clothing-size-complaints", "Size complaints"),
           ("/guides/best-apps-for-instagram-sellers-india", "Apps for Instagram sellers"),
           ("/guides/best-app-instagram-jewellery-seller-india", "Apps for jewellery sellers"),
           ("/guides/ai-manager-for-small-online-store", "An AI manager for your shop"),
           ("/guides/attar-perfume-does-not-last", "Fragrance not lasting"),
           ("/compare/chatgpt", "Compared with ChatGPT"),
           ("/compare/free-win-back-tools", "Free win-back tools"),
           ("/compare/whatsapp-tools", "Compared with WhatsApp tools"),
           ("/compare/shopify-apps", "Compared with Shopify apps"),
           ("/compare/billing-apps", "Compared with billing apps")]
    if region != "in":
        out.append(("/compare/odoo", "Compared with Odoo"))
    return out + [("/guides", "All guides")]


def footer(region: str = "us", here: str = "", lang: str = "en") -> str:
    def col(title, items):
        lis = "".join(f'<li><a href="{h}">{esc(n)}</a></li>' for h, n in items)
        return f"<div><h2>{esc(title)}</h2><ul>{lis}</ul></div>"
    j = "Jewellery" if region == "in" else "Jewelry"
    who = [("/for/clothing-sellers", "Clothing"), ("/for/jewellery-sellers", j),
           ("/for/perfume-sellers", "Perfume"), ("/for/instagram-sellers", "Instagram sellers"),
           ("/for/meesho-sellers", "Meesho sellers"), ("/for/boutiques", "Boutiques")]
    company = [("/about", f"About {PRODUCT}"), ("/press", "Press kit"), ("/pricing", "Pricing"), ("/sample-audit", "Sample audit"),
               ("/practice-shop", "Practice shop"), ("/hi", "हिंदी"),
               ("/hi/purane-grahak-whatsapp-app", "पुराने ग्राहक, WhatsApp"), ("/smart", "Open the app")]
    leg = [("/legal/privacy", "Privacy"), ("/legal/terms", "Terms"), ("/legal/refunds", "Refunds"),
           ("/legal/cookies", "Cookies"), ("/legal/grievance", "Complaints"), ("/legal", "All legal pages")]
    lis = "".join(f'<li><a href="{h}">{esc(n)}</a></li>' for h, n in leg)
    return f"""<footer class="site-foot"><div class="wrap">
<div class="cols">
<div><h2>Contact</h2><ul>
<li><a href="{esc(mailto())}">{esc(contact_email())}</a></li>
<li><a href="{INSTAGRAM_URL}" rel="me noopener" target="_blank">Instagram {INSTAGRAM_HANDLE}</a></li></ul>
<nav class="region" aria-label="Country and currency in the footer" style="margin:0">{region_links(region, here)}</nav></div>
{col("Company", company)}
{col("Features", _FEATURES + [("/features", "All features")])}
{col("Guides", _guides(region))}
{col("Who it is for", who)}
<div><h2>Legal</h2><ul>{lis}<li data-cookie-settings></li></ul></div>
</div>
<p class="end">© 2026 {PRODUCT}, onetapmanager.com</p>
</div></footer>"""


# ---------------------------------------------------------------------------
# the home pages
# ---------------------------------------------------------------------------
_STATIC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
_FAQ = re.compile(r'<div class="faq-item">\s*<h3>(.*?)</h3>\s*<p>(.*?)</p>\s*</div>', re.S)


def _plain(s: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def faq_schema(page: str) -> str:
    """FAQPage markup built from the questions printed on the page, so the two
    cannot say different things."""
    qa = [{"@type": "Question", "name": _plain(q),
           "acceptedAnswer": {"@type": "Answer", "text": _plain(a)}} for q, a in _FAQ.findall(page)]
    data = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": qa}
    return ('<script type="application/ld+json">'
            + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>")


def _signup_panel() -> str:
    name = "_signup.html" if signups_open() else "_signup_paused.html"
    with open(os.path.join(_STATIC, name), encoding="utf-8") as fh:
        return fh.read()


def fill_home(page: str, region: str) -> str:
    """Fill a home page's {{MARKERS}}. An unknown marker raises, so a typo fails
    a test instead of being published."""
    from backend.core import proof
    ccy = "INR" if region == "in" else "USD"
    P = pricing.PLANS
    vals = {
        "CSS": lambda: CSS,
        "HEADER": lambda: header(region, here=home_path(region)),
        "FOOTER": lambda: footer(region),
        "SIGNUP": lambda: re.sub(r"\{\{([A-Z_]+)\}\}", one, _signup_panel()),
        "TRIAL_BUTTON": trial_button,
        "TRIAL_BUTTON_GHOST": lambda: trial_button("btn btn-ghost"),
        "PAUSED": paused_note,
        "PLANS": lambda: plan_cards(ccy),
        "TOOLS_TABLE": tools_table,
        "APPS_TOTAL": lambda: _inr(pricing.stack_comparison()["typical_total_inr"]),
        "TRIAL_DAYS": lambda: str(pricing.TRIAL_DAYS),
        "PRO": lambda: pricing.price_label(P["pro"], ccy),
        "PROMAX": lambda: pricing.price_label(P["promax"], ccy),
        "BILLING": lambda: BILLING_LINE,
        "EMAIL": lambda: esc(contact_email()),
        "MAILTO": lambda: esc(mailto()),
        "AUDIT_MAILTO": lambda: esc(audit_mailto()),
        "AUDIT_PRICE": audit_price,
        "AUDIT_REFUND": audit_refund,
        "AUDIT_DAYS": lambda: str(AUDIT_DAYS),
        "INSTAGRAM_URL": lambda: INSTAGRAM_URL,
        "INSTAGRAM": lambda: INSTAGRAM_HANDLE,
        "SAMPLE_CARD": proof.audit_card,
        "PRACTICE_CARD": proof.practice_card,
    }

    def one(m):
        return vals[m.group(1)]()
    if not signups_open():
        # The page keeps its own sign-up form. While sign-ups are closed the form
        # could only fail, so its panel is swapped for the message.
        page = re.sub(r"<!--SIGNUP-->.*?<!--/SIGNUP-->", lambda _: "{{SIGNUP}}", page, flags=re.S)
    out = re.sub(r"\{\{([A-Z_]+)\}\}", one, page)
    return out.replace("<!--FAQ_SCHEMA-->", faq_schema(out))
