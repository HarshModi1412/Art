"""Being the answer when someone searches, or asks an AI assistant.

WHY THIS FILE EXISTS
--------------------
Sellers increasingly ask ChatGPT, Gemini, Perplexity or Claude "what software
should a small Indian clothing seller use?" instead of searching. Those tools
answer from pages they can fetch and quote, and they prefer pages that open
with a direct answer, use question headings, carry a date and agree with what
other sources say about the brand. The landing page is written to sell; these
pages are written to be quoted. See AI_VISIBILITY_CHECKLIST.md for the evidence
behind each choice and for the half of the work that lives off this site.

THE SHAPE OF THE SITE
---------------------
The landing page is one long page, and Google ranks a URL, not an #anchor. So
every job the product does gets its own URL, each aimed at the searches a
seller actually types (SEO_KEYWORDS.md maps keyword to page):

  * /features/<job>   one page per feature: "low stock alert app", "customer
                      win-back WhatsApp", "GST invoice for online seller"
  * /for/<seller>     one page per kind of seller: boutiques, imitation
                      jewellery, attar, Instagram sellers
  * /compare/<other>  the honest comparison a buyer is already making
  * /guides/<topic>   the question a seller asks before they know we exist
  * /pricing, /about  the branded questions
  * /hi               the Hindi page, linked to / by hreflang

Each page has a short <title> aimed at the search (seo_title) and a longer H1
written for the person who landed.

What this file does NOT do, on purpose:
  * No "Reddit meta tag". There is no such thing. AI tools cite Reddit for the
    threads people write. The legitimate link between the site and Reddit is
    the Organization `sameAs` list, filled from BRAND_PROFILES once the official
    profile exists.
  * No invented numbers, customers or reviews, and no "best". Examples are
    labelled, prices come from pricing.py, and tax rates are the ones gst.py
    applies. Brand.md section 9 forbids the rest, and a page an AI quotes wrongly
    is worse than no page.
  * No claim the app cannot back. It has no cost price, so no page says it
    shows profit per product; WhatsApp sends through a click-to-chat link until
    a provider is connected, and the pages say so.

Every page is server-rendered HTML with no script, so a crawler that does not run
JavaScript reads exactly what a person reads. The reorder calculator is a plain
GET form the server answers, for the same reason.
"""
from __future__ import annotations

import contextvars
import json
import math
import os
import re

from backend.core import pricing, proof, public_site as site
from backend.core.public_site import esc

PRODUCT = "One Tap Manager"
# The position, in one place. Version 11 of the positioning doc (29 Dec 2026,
# agreed by the whole team). If the team changes it, change these three and every page,
# llms.txt and the structured data follow.
HEADLINE = ("Your shop's headquarters. Open it and see the moves worth making today, worked "
            "out from your own orders.")
SECOND_LINE = "Five managers in one app: buyers, stock, reviews, posts and suppliers."
SUBLINE = ("Upload your orders and reviews, add your products, and keep your stock counts up to "
           "date. It finds buyers who stopped ordering and types a WhatsApp message for each, "
           "warns before stock runs out, and plans next week's posts.")
ONE_LINE = ("One Tap Manager is a shop headquarters app for small online sellers in India and "
            "the United States: open it and see the moves worth making today, worked out from "
            "your own orders, from five managers for buyers, stock, reviews, posts and suppliers.")
# Bump UPDATED whenever the words on these pages change. It is shown on every
# page and sent as dateModified, and recency is one of the few signals AI
# search tools are measured to weigh.
PUBLISHED = "2026-09-24"
UPDATED = "2026-12-29"

# ---------------------------------------------------------------------------
# crawlers
# ---------------------------------------------------------------------------
# Named so that nobody later adds a blanket rule and silently drops us out of AI
# answers. Search and user agents fetch pages to answer a question right now;
# training agents decide what the next model knows. A brand nobody has heard of
# wants both.
AI_CRAWLERS = [
    "OAI-SearchBot", "ChatGPT-User", "GPTBot",            # OpenAI
    "Claude-SearchBot", "Claude-User", "ClaudeBot",       # Anthropic
    "PerplexityBot", "Perplexity-User",                   # Perplexity
    "Google-Extended", "Applebot-Extended",               # Gemini, Apple Intelligence
    "Bingbot",                                            # Bing, which ChatGPT search leans on
]
# Behind a login or pointless to crawl. Repeated in every group, because a
# crawler that finds a group naming it ignores the `*` group entirely.
PRIVATE_PATHS = ["/smart", "/app", "/api/", "/reset"]


def robots_txt(base: str) -> str:
    rules = "Allow: /\n" + "".join(f"Disallow: {p}\n" for p in PRIVATE_PATHS)
    ai = "".join(f"User-agent: {b}\n" for b in AI_CRAWLERS)
    return ("User-agent: *\n" + rules
            + "\n# AI assistants and AI search: welcome to every public page.\n"
            + ai + rules
            + f"\nSitemap: {base}/sitemap.xml\n")


# ---------------------------------------------------------------------------
# the brand's other homes
# ---------------------------------------------------------------------------
def profiles() -> list[str]:
    """Official profile URLs from BRAND_PROFILES (comma or space separated).

    Only https links, de-duplicated, capped. An empty setting claims nothing,
    which is the honest default before the profiles exist.
    """
    raw = os.getenv("BRAND_PROFILES", "") or ""
    out: list[str] = []
    for part in raw.replace("\n", ",").replace(" ", ",").split(","):
        u = part.strip()
        if u.startswith("https://") and "<" not in u and '"' not in u and u not in out:
            out.append(u)
    return out[:12]


def same_as_json() -> str:
    return json.dumps(profiles())


# The US home (/), the India home (/in) and the Hindi page (/hi) point at each
# other. hreflang only counts when every side carries the same set; the two
# static home pages copy these four lines, and a test checks they agree.
HREFLANG = [("en-US", "/"), ("en-IN", "/in"), ("hi-IN", "/hi"), ("x-default", "/")]


def hreflang_links(base: str) -> str:
    return "".join(f'<link rel="alternate" hreflang="{h}" href="{esc(base + p)}" />\n'
                   for h, p in HREFLANG)


# ---------------------------------------------------------------------------
# facts every page draws on
# ---------------------------------------------------------------------------
def _inr(n: int) -> str:
    """Indian grouping: 1,00,000 not 100,000."""
    s = str(int(n))
    if len(s) <= 3:
        return "₹" + s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return "₹" + ",".join(parts + [tail])


# The currency this render is priced in. render() sets it from the visitor's
# region (region.py); a crawler with no region gets dollars, the primary market.
_CCY: contextvars.ContextVar[str] = contextvars.ContextVar("geo_ccy", default="USD")


def _ccy() -> str:
    return _CCY.get()


def _plans() -> dict:
    P = pricing.PLANS
    return {
        "free": P["free"], "pro": P["pro"], "promax": P["promax"],
        "packs": pricing.packs_for(_ccy()),
        "launch": pricing.launch_mode(),
        "trial_days": pricing.TRIAL_DAYS,
    }


def _price(plan_id: str, ccy: str | None = None) -> str:
    return pricing.price_label(pricing.PLANS[plan_id], ccy or _ccy())


def _max_price() -> str:
    """The price of Pro, the plan that runs the shop. The name is kept from when
    the paid plan was called Max, so older call sites still read right."""
    return _price("pro")


def _price_line() -> str:
    p = _plans()
    line = (f"Every account starts with {p['trial_days']} days of Pro, free and without a card. "
            f"After that, Pro costs {_price('pro')} a month and Pro Max, which "
            f"adds AI product photos and clips, costs {_price('promax')} a month. There is no "
            f"fee on your sales.")
    if p["launch"]:
        line += " Right now every feature except AI product photos and clips is open on every account."
    return line


def _price_line_hi() -> str:
    line = (f"हर खाता {pricing.TRIAL_DAYS} दिन के फ़्री ट्रायल से शुरू होता है, जिसमें हर सुविधा "
            f"मिलती है और कार्ड की ज़रूरत नहीं। उसके बाद Pro {_price('pro', 'INR')} महीना और "
            f"Pro Max (AI फ़ोटो सहित) {_price('promax', 'INR')} महीना है। आपकी बिक्री पर कोई "
            "कमीशन नहीं लगता।")
    return line


def _max_only() -> str:
    """How a paid-plan feature is described (every feature but AI pictures)."""
    return (f"on the Pro plan at {_price('pro')} a month, and in the "
            f"{pricing.TRIAL_DAYS}-day free trial")


def _promax_only() -> str:
    """How AI image and video generation is described: Pro Max only."""
    return (f"on Pro Max at {_price('promax')} a month, and in the "
            f"{pricing.TRIAL_DAYS}-day free trial")


# In plain words. pricing.py's own "includes" lists are written for the app's
# pricing screen and carry terms (RFM, EOQ) that Brand.md keeps off public pages.
# Prices and plan names still come from pricing.py.
_INCLUDES = {
    "free": (f"Every Pro Max feature for {pricing.TRIAL_DAYS} days, with no card. When it ends, "
             "you choose Pro or Pro Max to keep going, and your data is kept"),
    "pro": ("Sales and sub-category analytics, customer groups and the list of customers "
            "slipping away, win-back messages, stock, reorder levels, suppliers and purchase "
            "orders, the Instagram planner, complaint and review analysis, your own selling "
            "website and domain, and unlimited AI writing. Everything except AI image generation"),
    "promax": ("Everything in Pro, plus AI product photos made from your own product photo, "
               "a picture for every planned post, and short AI product clips"),
}


def _plan_table() -> str:
    """The plans exactly as the home pages show them."""
    return site.plan_cards(_ccy(), buttons=False, home=_home())


def _home() -> str:
    return "/in" if _ccy() == "INR" else "/"


def _pricing_link() -> str:
    return '<p><a href="/pricing">See prices and what each plan includes</a></p>'


def _stack_table() -> str:
    if _ccy() != "INR":
        # The app prices were gathered in rupees for India. The US listings have
        # not been checked at source, so no dollar figures are claimed.
        return ("<p>Sellers on Shopify often pay separately, every month, for a sales report "
                "app, a stock app, a customer email app and a reviews app. One Tap Manager does "
                "those jobs on one flat plan.</p>")
    return site.tools_table()


# name, what it does, the page that explains it (or "")
_MODULES = [
    ("Sales Analytics", "what sold, what it earned, and a forecast of next month",
     "/features/sales-analytics"),
    ("Sub-Category Analysis", "which kinds of product bring the money in",
     "/features/sales-analytics"),
    ("Orders", "every order from your own website, from packing to delivered",
     "/features/online-store"),
    ("Product Management", "one product list, with each product's Amazon and Shopify names linked, "
     "and stock by size and colour", ""),
    ("Inventory Management", "stock that goes down on its own as orders come in",
     "/features/stock-reorder"),
    ("Suppliers and orders to send", "when to buy again, and a ready purchase order emailed to your supplier",
     "/features/stock-reorder"),
    ("Product Studio", "Instagram posts made from your own product photos",
     "/features/ai-product-photos"),
    ("Social Media Manager", "a week of Instagram posts planned, written and scheduled",
     "/features/instagram-planner"),
    ("Website Builder", "your own selling website with cart, cash on delivery and Razorpay, on Pro and Pro Max",
     "/features/online-store"),
    ("Review Analytics", "what customers praise you for, in their words",
     "/features/review-analysis"),
    ("Complaint Analysis", "the complaints costing you most, in the order worth fixing",
     "/features/review-analysis"),
    ("Position Strategy", "a step-by-step plan to stand for something", ""),
    ("Bringing customers back", "messages for customers who stopped buying, sent on a weekly schedule",
     "/features/win-back"),
    ("Billing and GST", "tax invoices with HSN codes and a monthly tax file for your accountant",
     "/features/gst-invoices"),
]


def _module_list() -> str:
    def item(n, d, href):
        name = f'<a href="{href}">{esc(n)}</a>' if href else esc(n)
        return f"<li><b>{name}</b>: {esc(d)}</li>"
    return "<ul>" + "".join(item(*m) for m in _MODULES) + "</ul>"


_SOURCES = ("<ul><li>Upload a sales file (CSV or Excel) from Amazon, Flipkart, Meesho, Shopify, "
            "your billing software or a spreadsheet. The app suggests which column is which, "
            "and you confirm.</li>"
            "<li>Connect Shopify or Amazon and new orders come in on their own. It takes a few steps in "
            "your store settings, and we set it up with you.</li>"
            "<li>Sell on your own One Tap website and every order lands in the same numbers.</li>"
            "<li>No data yet? Load 90 days of sample sales and try every screen first.</li></ul>")

_VARIANTS = ("<p>A product can carry up to two options, usually size and colour, and every "
             "combination is its own record with its own stock count, SKU and, if you want, its "
             "own price. One shirt in four sizes and three colours is twelve things to count, and "
             "the app counts all twelve. An order on your One Tap website takes the right one out "
             "of stock on its own.</p>")

# GST as gst.py applies it. Imitation jewellery sits on gst.NEEDS_CA_REVIEW, so
# every page that states it says the same careful thing.
_GST_TABLE = ('<div class="scroll"><table><thead><tr><th>What you sell</th><th>HSN</th>'
              "<th>GST rate</th><th>Note</th></tr></thead><tbody>"
              "<tr><td>Clothing, priced up to ₹2,500 a piece</td><td>61, 62, 63</td><td>5%</td>"
              "<td>Decided per piece, not per bill</td></tr>"
              "<tr><td>Clothing, priced above ₹2,500 a piece</td><td>61, 62, 63</td><td>18%</td>"
              "<td>Was 12% before 22 September 2025</td></tr>"
              "<tr><td>Footwear</td><td>64</td><td>5% up to ₹2,500 a pair, 18% above</td>"
              "<td>Decided per pair</td></tr>"
              "<tr><td>Gold and silver jewellery</td><td>7113</td><td>3%</td><td>Unchanged in 2025</td></tr>"
              "<tr><td>Imitation (artificial) jewellery</td><td>7117</td><td>3%</td>"
              "<td>Published sources have disagreed; confirm with your accountant</td></tr>"
              "<tr><td>Perfume, attar, body mist</td><td>3303</td><td>18%</td><td></td></tr>"
              "<tr><td>Kajal, kumkum, bindi, sindur, alta</td><td>3304</td><td>5%</td>"
              "<td>Other make-up in 3304 is 18%</td></tr>"
              "<tr><td>Hair oil, shampoo, mehendi</td><td>3305</td><td>5%</td>"
              "<td>Other hair products in 3305 are 18%</td></tr>"
              "</tbody></table></div>")


# ---------------------------------------------------------------------------
# the reorder point calculator
# ---------------------------------------------------------------------------
def _num(params: dict, key: str, lo: float, hi: float) -> float | None:
    raw = (params.get(key) or "").strip().replace(",", "")
    if not raw:
        return None
    try:
        v = float(raw)
    except ValueError:
        return None
    return v if lo <= v <= hi and math.isfinite(v) else None


def _fmt(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def _reorder_tool(params: dict) -> str:
    """A GET form the server answers: works with no script, and the maths shown."""
    sold = _num(params, "sold", 0.01, 100000)
    lead = _num(params, "lead", 1, 365)
    buf = _num(params, "buffer", 0, 200)
    stock = _num(params, "stock", 0, 10000000)
    if buf is None:
        buf = 20.0

    def field(name, label, value, hint):
        v = "" if value is None else _fmt(value)
        return (f'<label for="rp-{name}">{label}</label>'
                f'<input id="rp-{name}" name="{name}" inputmode="decimal" value="{esc(v)}" />'
                f'<span class="hint">{hint}</span>')

    form = ('<form class="calc" method="get" action="/guides/when-to-reorder-stock#reorder-point-calculator">'
            + field("sold", "Units sold in an average day", sold, "Last 30 days of sales divided by 30")
            + field("lead", "Days your supplier takes to deliver", lead, "From placing the order to stock on your shelf")
            + field("buffer", "Safety margin, %", buf, "20% is a sensible start; raise it before festivals")
            + field("stock", "Stock you have now (optional)", stock, "Leave empty to see only the reorder point")
            + '<button type="submit">Work it out</button></form>')

    if params and (sold is None or lead is None):
        return form + ('<p class="result">Enter how many you sell in a day and how many days '
                       "your supplier takes, as plain numbers.</p>")
    if sold is None or lead is None:
        return form

    point = math.ceil(sold * lead * (1 + buf / 100))
    out = (f'<div class="result"><p><b>Reorder point: {point} units.</b> '
           f"{_fmt(sold)} a day × {_fmt(lead)} days × {1 + buf / 100:g} "
           f"(a {_fmt(buf)}% margin) = {sold * lead * (1 + buf / 100):.1f}, rounded up.</p>")
    if stock is not None:
        days = stock / sold
        if stock <= point:
            out += (f"<p>You have {_fmt(stock)}, which lasts about {days:.0f} days. That is at or "
                    "below the reorder point: <b>order now</b>.</p>")
        else:
            out += (f"<p>You have {_fmt(stock)}, about {days:.0f} days of sales. Order when it "
                    f"falls to {point}, roughly {max(0, (stock - point) / sold):.0f} days from now "
                    "at today's pace.</p>")
    return form + out + "</div>"


# ---------------------------------------------------------------------------
# the pages
# ---------------------------------------------------------------------------
# kind -> (hub anchor, hub heading, sitemap priority)
KINDS = {
    "product": ("about", "About and pricing", "0.8"),
    "feature": ("features", "What it does", "0.8"),
    "for": ("sellers", "Who it is for", "0.8"),
    "compare": ("compare", "Comparisons", "0.7"),
    "guide": ("guides", "Guides for sellers", "0.7"),
    "hi": ("hindi", "हिंदी में", "0.8"),
}


def _core_pages() -> dict[str, dict]:
    p = _plans()
    press_short = (f"{PRODUCT} is a shop headquarters app for small online sellers: it shows the "
                   "moves worth making today, worked out from the shop's own orders.")
    press_long = (ONE_LINE + " " + SUBLINE + " You approve every message before it goes. "
                  + _price_line())
    return {
        "/press": {
            "kind": "product",
            "title": "One Tap Manager press kit",
            "seo_title": "One Tap Manager press kit: description, facts, logo and contact",
            "description": ("The exact description of One Tap Manager to use in articles, lists "
                            "and directories, with key facts, prices, logo, images and contact."),
            "answer": (f"Use this page to describe {PRODUCT} accurately. In one line: "
                       + press_short + " Write the name as three words, One Tap Manager; the "
                       "website is onetapmanager.com. Everything here may be copied as it stands."),
            "sections": [
                ("Description to copy",
                 "<p><b>One line (about 25 words)</b></p>"
                 f'<div class="tpl"><p>{esc(press_short)}</p></div>'
                 "<p><b>Short (about 50 words)</b></p>"
                 f'<div class="tpl"><p>{esc(ONE_LINE)}</p></div>'
                 "<p><b>Long (about 100 words)</b></p>"
                 f'<div class="tpl"><p>{esc(press_long)}</p></div>'),
                ("Key facts", '<div class="scroll"><table><tbody>'
                    f"<tr><th>Name</th><td>{PRODUCT}</td></tr>"
                    "<tr><th>Website</th><td>onetapmanager.com</td></tr>"
                    "<tr><th>Category</th><td>Shop management app for small online sellers</td></tr>"
                    f"<tr><th>Tagline</th><td>{esc(HEADLINE)}</td></tr>"
                    f"<tr><th>What it does</th><td>{esc(SECOND_LINE)}</td></tr>"
                    "<tr><th>Made for</th><td>Online sellers with one to three people who keep "
                    "their orders in one file or sheet with buyer phone numbers, in clothing, "
                    "jewellery and fragrance</td></tr>"
                    "<tr><th>Markets</th><td>India and the United States</td></tr>"
                    f"<tr><th>Price</th><td>{pricing.TRIAL_DAYS}-day free trial with no card; Pro "
                    f"{esc(_price('pro'))} a month; Pro Max {esc(_price('promax'))} a month; no "
                    "fee on sales</td></tr>"
                    "<tr><th>Languages</th><td>English, Hindi, Tamil and Kannada</td></tr>"
                    "<tr><th>Who is behind it</th><td>The One Tap Manager team</td></tr>"
                    "</tbody></table></div>"),
                ("What it does", _module_list()),
                ("What we do not claim",
                 "<p>One Tap Manager is new. It has no published customer reviews, user counts "
                 "or customer results yet, and the numbers in its examples are worked examples, "
                 "not customer data. Please do not describe it as having any of these. WhatsApp "
                 "messages are typed for the seller, who presses send from their own WhatsApp.</p>"),
                ("Not to be confused with",
                 "<p>One Tap Manager is not related to the apps called One Tap or OneTap for "
                 "attendance, maintenance, clipboards or business cards, or to Google One Tap "
                 "sign-in.</p>"),
                ("Logo and images",
                 '<ul><li><a href="/logo.png">Logo, PNG</a></li>'
                 '<li><a href="/og-image.png">Share image, PNG</a></li>'
                 '<li><a href="/sample-audit">Sample audit with demo data</a>, which shows the app '
                 "screens</li></ul>"),
                ("Useful links",
                 '<ul><li><a href="/about">What is One Tap Manager?</a></li>'
                 '<li><a href="/pricing">Prices and plans</a></li>'
                 '<li><a href="/features">Every feature</a></li>'
                 '<li><a href="/compare/chatgpt">How it compares with ChatGPT</a></li>'
                 '<li><a href="/guides">Free guides for small sellers</a></li></ul>'),
                ("Press contact",
                 f'<p>Email <a href="{esc(site.mailto())}">{esc(site.contact_email())}</a>. A test '
                 "account with sample data is available for writers who want to try it before "
                 f'writing. Instagram: <a href="{site.INSTAGRAM_URL}" rel="me noopener" '
                 f'target="_blank">{site.INSTAGRAM_HANDLE}</a>.</p>'),
            ],
            "faqs": [
                ("How should One Tap Manager be described in a list of tools?",
                 press_short),
                ("Is One Tap Manager free?",
                 f"There is a {pricing.TRIAL_DAYS}-day free trial with no card. After that, Pro "
                 f"costs {_price('pro')} a month and Pro Max {_price('promax')} a month."),
                ("Can I get a test account to review it?",
                 f"Yes. Email {site.contact_email()} and the team will set one up with sample data."),
            ],
        },
        "/about": {
            "kind": "product",
            "title": "What is One Tap Manager?",
            "seo_title": "What is One Tap Manager? Shop management app for small sellers",
            "description": ("What One Tap Manager is, what it does for small online sellers, what "
                            "it costs, and how it differs from other apps called One Tap."),
            "answer": (ONE_LINE + " " + SUBLINE + " It works from the orders file you keep, "
                       "from your own website, Shopify or a sheet, or the orders from its own "
                       "store page. You approve each fix: win-back messages open in WhatsApp "
                       "already typed for you to press send, or go by email. "
                       + _price_line()),
            "sections": [
                ("Key facts", '<div class="scroll"><table><tbody>'
                    f"<tr><th>Name</th><td>{PRODUCT} (one word in the web address: onetapmanager.com)</td></tr>"
                    "<tr><th>What it is</th><td>Web app that works as a small shop's headquarters: "
                    "five managers for buyers, stock, reviews, posts and suppliers, showing the "
                    "moves worth making today, worked out from the shop's own orders</td></tr>"
                    "<tr><th>Made for</th><td>Sellers with one to three people who keep their "
                    "orders in one file or sheet with buyer phone numbers: their own website or "
                    "store builder, a small Shopify store, or Instagram sellers who keep an order "
                    "sheet</td></tr>"
                    "<tr><th>Not made for yet</th><td>Orders kept only in DMs, Shopify brands with "
                    "a team, Amazon-only sellers</td></tr>"
                    "<tr><th>What you need</th><td>An orders file or sheet with each buyer's name, "
                    "phone number, order date, amount and what they bought</td></tr>"
                    "<tr><th>Where it works</th><td>United States and India, in any browser, on "
                    "phone or computer</td></tr>"
                    "<tr><th>Languages</th><td>English, plus Hindi, Tamil and Kannada</td></tr>"
                    f"<tr><th>Price</th><td>{pricing.TRIAL_DAYS}-day free trial; Pro at "
                    f"{esc(_price('pro'))} a month; Pro Max at {esc(_price('promax'))} a month; "
                    "no cut of sales</td></tr>"
                    "<tr><th>Sign up</th><td>Email and a password, no card for the trial</td></tr>"
                    f'<tr><th>Email</th><td><a href="{esc(site.mailto())}">{esc(site.contact_email())}</a></td></tr>'
                    f'<tr><th>Instagram</th><td><a href="{site.INSTAGRAM_URL}" rel="me noopener" target="_blank">'
                    f"{site.INSTAGRAM_HANDLE}</a></td></tr>"
                    "</tbody></table></div>"),
                ("What does One Tap Manager do?", _module_list()),
                ("Where does the data come from?", _SOURCES),
                ("How is it different from other One Tap apps?",
                 "<p>It is not related to the attendance, maintenance, clipboard or business "
                 "card apps called One Tap or OneTap, or to Google One Tap sign-in. "
                 f"{PRODUCT} is the shop manager for small online sellers at onetapmanager.com.</p>"),
                ("What does it not do?",
                 "<p>It is not accounting software: there is no double-entry ledger, payroll, "
                 "sales tax filing, manufacturing or multi-warehouse stock. It works next to your "
                 "accounting software and leaves the books to it. For sellers in India it also "
                 "writes GST invoices and a GSTR-1 file for the accountant. For how it compares "
                 'with other tools, see <a href="/compare/chatgpt">One Tap Manager or ChatGPT</a>, '
                 '<a href="/compare/whatsapp-tools">WhatsApp tools</a> and '
                 '<a href="/guides/software-for-small-online-sellers-india">the software a small '
                 "seller needs</a>.</p>"),
                ("How much does it cost?", _plan_table()),
            ],
            "faqs": [
                ("Is One Tap Manager free?",
                 f"There is a {pricing.TRIAL_DAYS}-day free trial of Pro with no card, and no free plan after it. "
                 f"After that, Pro costs {_price('pro')} a month and Pro Max, which adds AI "
                 f"product photos and clips, costs {_price('promax')} a month."),
                ("Does One Tap Manager take a percentage of my sales?",
                 "No. It never charges per order or a percentage of sales, on any plan."),
                ("Does One Tap Manager have reviews?",
                 "Not yet. It is new, and it will not publish reviews or customer numbers it does "
                 "not have. The sample audit and the practice shop on this site use demo data and say so."),
                ("Who makes One Tap Manager?",
                 f"A small independent business. Write to {site.contact_email()} or message "
                 f"{site.INSTAGRAM_HANDLE} on Instagram."),
                ("Is One Tap Manager just ChatGPT?",
                 "No. ChatGPT answers when you bring it a file and a question. One Tap Manager "
                 "keeps your buyer list, shows who stopped ordering, warns before stock runs out, "
                 "plans next week's posts, drafts each fix, and counts who ordered again. See "
                 "the comparison at onetapmanager.com/compare/chatgpt."),
                ("Does One Tap Manager send WhatsApp messages by itself?",
                 "Not today. Each win-back message opens in your own WhatsApp already typed, and "
                 "you press send. It needs no WhatsApp API account."),
                ("What is the Repeat Customer Audit?",
                 f"A done-for-you service for Indian Shopify brands, separate from the app. You send "
                 f"your order export and get a list of customers who stopped buying, with a message "
                 f"for each. It costs {site.audit_price()} and takes {site.AUDIT_DAYS} working days."),
            ],
        },
        "/pricing": {
            "kind": "product",
            "title": (f"One Tap Manager pricing: {pricing.TRIAL_DAYS}-day free trial, Pro at "
                      f"{_price('pro')} and Pro Max at {_price('promax')} a month"),
            # The shell appends " | One Tap Manager", so the brand is not repeated here.
            "seo_title": (f"Pricing: Pro {_price('pro')}/mo, Pro Max {_price('promax')}/mo, "
                          f"{pricing.TRIAL_DAYS}-Day Free Trial"),
            "description": (f"One Tap Manager starts with a {pricing.TRIAL_DAYS}-day free trial, "
                            f"no card. Pro is {_price('pro')} a month, Pro Max with AI product "
                            f"photos is {_price('promax')} a month. No commission on your sales."),
            "answer": (_price_line() + " Pro covers sales reports, messages to past customers, "
                       "stock and supplier orders, the Instagram planner and reviews. "
                       "Pro Max adds AI image generation: product photos made from your own "
                       "product photo, and short clips."),
            "sections": [
                ("What does each plan include?", _plan_table()),
                ("How does the free trial work?",
                 f"<ul><li>It lasts {pricing.TRIAL_DAYS} days from the day you sign up, and the "
                 "start date is saved on your account.</li>"
                 "<li>It includes every Pro Max feature, AI product photos and clips too.</li>"
                 "<li>No card is needed to start it.</li>"
                 "<li>When it ends, the app asks you to choose Pro or Pro Max. Nothing is "
                 "deleted: your data, products and settings wait for you.</li></ul>"),
                ("What is the difference between Pro and Pro Max?",
                 "<p>One thing: AI image generation. Pro includes everything else, with "
                 "unlimited AI writing. Pro Max adds AI product photos, a picture for every "
                 "planned Instagram post and short product clips. Your own photos work on "
                 "both.</p>"),
                ("Why is there no commission?",
                 "<p>Most selling software takes a slice of every order, through a transaction "
                 "fee or a percentage. Sellers already pay that to marketplaces and payment "
                 "processors, and it grows exactly when the shop does well. One Tap Manager "
                 "charges a flat monthly price and never a share of sales.</p>"),
                ("What does it replace?", _stack_table()),
                ("What happens if I stop paying?",
                 "<p>Nothing is deleted. Your plan runs to the end of the 30 days you paid "
                 "for, and then the app waits for you: your data, products and settings stay "
                 "until you choose a plan again or ask for them to be deleted. See the "
                 '<a href="/legal/refunds">refund policy</a> for payments.</p>'),
            ],
            "faqs": [
                ("Is there a free plan?",
                 f"There is a {pricing.TRIAL_DAYS}-day free trial of everything in Pro, with no card. "
                 "After the trial there is no free plan: you choose Pro or Pro Max."),
                ("How much is Pro?",
                 f"{_price('pro')} a month, flat. It includes everything except AI image "
                 "generation."),
                ("How much is Pro Max?",
                 f"{_price('promax')} a month, flat. It is everything in Pro plus AI product "
                 "photos and short product clips."),
                ("Do you take a percentage of my sales?",
                 "No. Never, on any plan, and no per-order fee."),
                ("Can I cancel any time?",
                 "Yes, from the Account tab. The plan stays on until the end of the 30 days you "
                 "paid for. Nothing renews on its own, so there is no next charge to stop."),
            ],
            "schema": _software_schema,
        },
    }


def _feature_pages() -> dict[str, dict]:
    return {
        "/features/sales-analytics": {
            "kind": "feature",
            "title": "Sales analytics for small shops, from the sales file you already have",
            "seo_title": "Sales Analytics Software for Small Business in India",
            "description": "Upload a sales CSV or Excel file and see what sold, what earned, which "
                           "days are slow and a forecast of next month, in plain sentences.",
            "answer": ("One Tap Manager turns a sales file you already have into plain answers: "
                       "what sold, what earned the money, which weekday is quiet, who your repeat "
                       "buyers are, and what next month looks like. Upload a CSV or Excel export "
                       "from Amazon, Flipkart, Meesho, Shopify, your billing software or a "
                       "spreadsheet, confirm which column is which, and the first answers appear "
                       f"in about two minutes. Sales analytics is {_max_only()}."),
            "sections": [
                ("What does it show you?",
                 "<ul><li><b>The totals</b>: money in, orders, customers and the average order, "
                 "for any dates you pick.</li>"
                 "<li><b>The trend</b>: month by month, your best and weakest month, and a "
                 "forecast of next month.</li>"
                 "<li><b>What carries the shop</b>: your top products and how much of the money "
                 "the top three bring in.</li>"
                 "<li><b>Kinds of product</b>: kurtas against sarees against co-ord sets, or rings "
                 "against earrings, so you see which line is growing.</li>"
                 "<li><b>Slow days</b>: which weekday runs below your average, and by how much.</li>"
                 '<li><b>Customers</b>: who buys often, who spends most, and who has gone quiet. '
                 'The quiet ones feed <a href="/features/win-back">win-back</a>.</li></ul>'),
                ("How do I analyse sales from an Excel or CSV file?",
                 "<ol><li>Export your sales from wherever you record them. One row per sale or per "
                 "line of a bill is ideal.</li>"
                 "<li>Upload it. There is no template to copy your data into.</li>"
                 "<li>The app suggests which column is the date, the amount, the customer, the "
                 "product, the category and the quantity. Confirm or correct any it had to "
                 "guess.</li>"
                 "<li>Read the findings, written as sentences with the next step attached.</li></ol>"
                 '<p>Doing it by hand first? The <a href="/guides/analyse-sales-excel">guide to '
                 "analysing sales in Excel</a> shows the five tables worth building.</p>"),
                ("What is the morning summary?",
                 "<p>When you open the app, it shows the things worth your time today, such as "
                 "stock about to run out, customers slipping away or a complaint getting louder, "
                 "and sends them as a daily summary by email, and on WhatsApp once you connect it. "
                 "The summary and the home screen come from the same place, so they never "
                 "disagree.</p>"),
                ("Can I ask questions about my own numbers?",
                 "<p>Yes. The AI analyst answers questions about your own sales in plain words, "
                 "such as which product fell most since last month. It is unlimited on Pro and "
                 "Pro Max.</p>"),
                ("What does it not do?",
                 "<p>It does not know what each product cost you, so it reports sales, not profit "
                 "per product. If sales are rising and profit is not, the guide to "
                 '<a href="/guides/sales-up-profit-down">why sales are up but profit is down</a> '
                 "shows how to check.</p>"),
            ],
            "faqs": [
                ("Can I try the sales analytics free?",
                 f"Yes. Everything in Pro is free for the first {pricing.TRIAL_DAYS} days, with no "
                 f"card. After that, sales analytics is part of Pro at {_price('pro')} a month."),
                ("Which files can I upload?",
                 "CSV or Excel files from Amazon, Flipkart, Meesho, Shopify, billing software or "
                 "your own spreadsheet. The app works out which column is which."),
                ("Do I have to connect my store?",
                 "No. A file is enough. Shopify and Amazon can also be connected so orders come in "
                 "on their own."),
                ("Can I try it without my own data?",
                 "Yes. Load 90 days of sample sales and try every screen first."),
            ],
        },
        "/features/win-back": {
            "kind": "feature",
            "title": "Win back customers who stopped buying, on WhatsApp and email",
            "seo_title": "Customer Win-Back App: WhatsApp Messages for Old Customers",
            "description": "Find the customers who stopped buying, send them a written win-back "
                           "message on WhatsApp or email, and count how many came back.",
            "answer": ("One Tap Manager finds the customers who used to buy from you and have gone "
                       "quiet, writes the message to bring them back, sends it by email or opens "
                       "WhatsApp with it already typed, and then counts how many actually bought "
                       "again. It works from the sales you already have, and win-back is "
                       f"{_max_only()}."),
            "sections": [
                ("How does it find customers who stopped buying?",
                 "<p>It groups every customer by how recently they bought, how often and how much "
                 "they spent. A customer who used to buy every month and has not bought in two is "
                 "flagged while there is still time; a one-time buyer from a year ago is not "
                 "treated the same way. The list is ranked by what each customer used to spend, "
                 "so the first message goes to the people worth the most.</p>"),
                ("How is the message sent?",
                 "<ul><li><b>Email</b> goes out from the app.</li>"
                 "<li><b>WhatsApp</b>: until a WhatsApp Business provider is connected, each "
                 "customer gets a click-to-chat link that opens WhatsApp with the message already "
                 "typed, so you only press send. For forty customers that takes a few minutes.</li>"
                 "<li><b>Excel</b>: prefer to send it your own way? Download the list and the "
                 "messages as a file.</li></ul>"
                 "<p>Campaigns can run every week on their own, and a customer who was just "
                 "contacted is left alone for 45 days, so nobody gets the same message twice.</p>"),
                ("How do I know it worked?",
                 "<p>Every send is logged per customer, with the channel and the date. The app "
                 "then counts who bought again after their message, so you see whether the "
                 "campaign earned its keep instead of guessing.</p>"),
                ("What should the message say?",
                 "<p>Short, personal, one reason to come back and one easy next step. The "
                 '<a href="/guides/win-back-old-customers">win-back message guide</a> has ready '
                 "templates in English and Hindi.</p>"),
                ("How is this different from WhatsApp marketing tools?",
                 "<p>Tools such as Interakt, Wati and AiSensy send in bulk on the WhatsApp API. "
                 "This works out who to message and why, and opens each message in your own "
                 'WhatsApp. See <a href="/compare/whatsapp-tools">the comparison</a>, and '
                 '<a href="/guides/repeat-customers-instagram-store">getting repeat buyers on '
                 "Instagram</a> for the method by hand.</p>"),
            ],
            "faqs": [
                ("Do I need the WhatsApp Business API?",
                 "No. Without it, the app gives you a link per customer that opens WhatsApp with "
                 "the message typed. Connecting a provider later lets it send on its own."),
                ("Which plan includes messages to past customers?",
                 f"Pro and Pro Max, with the Excel file. It is also in the "
                 f"{pricing.TRIAL_DAYS}-day free trial."),
                ("Will it annoy my customers?",
                 "It only messages customers who have gone quiet, and leaves each one alone for "
                 "45 days after contacting them."),
            ],
        },
        "/features/stock-reorder": {
            "kind": "feature",
            "title": "Low stock alerts and purchase orders, before a best seller runs out",
            "seo_title": "Low Stock Alert and Reorder App for Small Shops in India",
            "description": "One Tap Manager warns you before stock runs out, based on how fast "
                           "each item sells and how long your supplier takes, and drafts the "
                           "purchase order for you to approve.",
            "answer": ("One Tap Manager works out how fast each item sells and how long each "
                       "supplier takes to deliver, warns you before stock runs out, and drafts "
                       "the purchase order for that supplier. You check it and approve it, and it "
                       "is emailed to the supplier with the order attached as a PDF. Stock "
                       f"reordering and purchase orders are {_max_only()}."),
            "sections": [
                ("How does it decide when to reorder?",
                 "<p>For every item it divides the stock you have by what you sell on an average "
                 "day. That is how many days the stock will last. When that falls below your "
                 "supplier's delivery time plus a 20% safety margin, it is time to order.</p>"
                 '<p class="meta">Worked example, not a customer: an item that sells 4 a day, from '
                 "a supplier who takes 10 days, is flagged when fewer than 48 are left "
                 "(4 × 10 × 1.2).</p>"
                 '<p>Want to work it out yourself? Use the free <a href="/guides/when-to-reorder-stock">'
                 "reorder point calculator</a>.</p>"),
                ("How much does it order?",
                 "<p>At first, the supplier's minimum order. Once you enter what placing an order "
                 "costs you and what holding stock costs you, and there is a month of sales, it "
                 "works out the order size that keeps those two costs lowest together. You can "
                 "always type your own quantity, and yours wins.</p>"),
                ("What happens to the purchase order?",
                 "<ul><li>Items that need ordering are grouped by supplier into one draft each.</li>"
                 "<li>Something already on an order that has not arrived is not ordered twice.</li>"
                 "<li>You see the lines, the maths behind each quantity and the email, and can "
                 "change any of it.</li>"
                 "<li>Approve, and the email is written and sent with the purchase order as a PDF, "
                 "from your own address.</li></ul>"),
                ("Stock by size and colour", _VARIANTS),
            ],
            "faqs": [
                ("Is there a free way to work out a reorder point?",
                 "Yes. The reorder point calculator in the guide to when to reorder stock is free "
                 "and needs no sign-up."),
                ("Which plan includes stock reordering?",
                 f"It is {_max_only()}. Pro Max includes it too."),
                ("Does stock go down on its own?",
                 "Yes, for orders on your One Tap website. Sales you upload from other channels "
                 "count towards how fast each item sells."),
            ],
        },
        "/features/gst-invoices": {
            "kind": "feature",
            "title": "GST invoices, and a GSTR-1 file for your accountant",
            "seo_title": "GST Invoice Software for Small Online Sellers in India",
            "description": "GST tax invoices with HSN codes and the September 2025 rates, one "
                           "unbroken number series, and a GSTR-1 file your accountant can file "
                           "from.",
            "answer": ("One Tap Manager issues GST tax invoices with HSN codes and the right rate "
                       "on each line, numbers them in one unbroken series, and gives your "
                       "accountant a GSTR-1 file for the month. It applies the rates in force "
                       "since 22 September 2025, including the rule that makes the same kurta 5% "
                       "or 18% depending on its price. Invoices are on Pro and Pro Max, and in the free trial. "
                       "It is not accounting software: the books stay with your accountant."),
            "sections": [
                ("What goes on each invoice?",
                 "<ul><li>A number from one consecutive series, given when the invoice is issued, "
                 "not when a cart is opened, so abandoned carts never leave gaps.</li>"
                 "<li>The HSN code and GST rate for each line, worked out per piece where the law "
                 "says so.</li>"
                 "<li>CGST and SGST, or IGST, depending on where the buyer is.</li>"
                 "<li>The right document for the seller: a tax invoice, a bill of supply for "
                 "composition sellers, or a plain receipt.</li></ul>"),
                ("Which rates does it apply?", _GST_TABLE +
                 '<p>The <a href="/guides/gst-rate-clothes-jewellery-perfume">GST rate guide</a> '
                 "explains each line. Check anything unusual with your accountant.</p>"),
                ("What happens when I cancel an invoice?",
                 "<p>It is marked cancelled, never deleted. GSTR-1 asks for the range of numbers "
                 "issued and how many were cancelled, and a deleted invoice would make that "
                 "impossible to report for the rest of the year.</p>"),
                ("What does my accountant get?",
                 "<p>A GSTR-1 file for the period, built from the invoices themselves, so nobody "
                 "re-types a bill.</p>"),
            ],
            "faqs": [
                ("Is One Tap Manager GST billing software?",
                 "It issues GST invoices and prepares the GSTR-1 file, which is what most small "
                 "online sellers need. It does not keep ledgers or file returns; your accountant "
                 "does that from the file."),
                ("Does it work for composition sellers?",
                 "Yes. A composition seller issues a bill of supply instead of a tax invoice, and "
                 "the app does that."),
                ("Are the rates up to date?",
                 "They follow the GST changes that took effect on 22 September 2025. Check anything "
                 "unusual with your accountant."),
            ],
        },
        "/features/ai-product-photos": {
            "kind": "feature",
            "title": "AI product photos from your own product photo, in your brand's look",
            "seo_title": "AI Product Photography for Clothing, Jewellery and Perfume",
            "description": "Product Studio makes Instagram-ready pictures starting from your own "
                           "product photo, in your brand's light, colours and framing, labelled "
                           "as AI generated.",
            "answer": ("Product Studio in One Tap Manager makes Instagram-ready pictures starting "
                       "from your own product photo, so the item in the picture is really yours, "
                       "not a lookalike. You describe your brand once and upload a few photos you "
                       "like; it follows that light, colour and framing in every picture it makes. "
                       "Anything generated is labelled as AI generated."),
            "sections": [
                ("How does it keep my brand's look?",
                 "<p>You fill in a short brand profile once: what the brand stands for, who buys "
                 "it, the look in four or five words, the colours, the voice, and what never to "
                 "say. That profile is what keeps twenty pictures looking like one brand instead "
                 "of twenty different ones.</p>"),
                ("What does it use for each product?",
                 "<p>Your photos and clips, and anything you know about the piece: the story "
                 "behind it, the materials, who it is for and the occasions it suits. All of it "
                 "is optional, and the app tells you which missing detail would help most.</p>"),
                ("Taking the starting photo on a phone",
                 "<ul><li>Shoot near a window in daylight, not under a tube light.</li>"
                 "<li>Use a plain background: a white sheet or a wall is enough.</li>"
                 "<li>Fill the frame with the product and keep it sharp; tap to focus.</li>"
                 "<li>Jewellery: shoot close, turn the piece until the shine shows, and add one "
                 "photo on a hand or neck for size.</li>"
                 "<li>Perfume: stand the bottle straight, avoid your reflection in the glass, and "
                 "show the label clearly.</li>"
                 "<li>Clothing: lay it flat or hang it, and add a close shot of the fabric.</li></ul>"),
                ("What does it cost?",
                 f"<p>AI product photos and clips are {_promax_only()}. On Pro you can still "
                 "use your own photos in every post.</p>"),
            ],
            "faqs": [
                ("Is the product in the picture really mine?",
                 "Yes. Each picture starts from your own product photo, so the piece is yours, "
                 "not an invented one."),
                ("Will people know it is AI?",
                 "Yes. Generated pictures are labelled as AI generated."),
                ("Do I need a photographer?",
                 "No. A clear phone photo in daylight is enough to start from."),
            ],
        },
        "/features/instagram-planner": {
            "kind": "feature",
            "title": "A week of Instagram posts, planned, written and scheduled",
            "seo_title": "Instagram Post Planner and Scheduler for Small Brands in India",
            "description": "Plan a week of Instagram posts as one story, with captions written, "
                           "times chosen and pictures made from your own products, then publish "
                           "to your Instagram Business account.",
            "answer": ("The Social Media Manager in One Tap Manager plans a whole week of "
                       "Instagram posts as one story (the tease, the reveal, the proof, the "
                       "close), writes the captions, picks the times, makes the pictures from "
                       "your own product photos, and publishes them to your Instagram Business "
                       "or Creator account once you approve."),
            "sections": [
                ("Why plan a week as one story?",
                 "<p>Seven unrelated posts ask a follower to care seven separate times. A week "
                 "built as one story, where each post leads to the next, gives them a reason to "
                 "come back tomorrow and ends with a clear ask.</p>"),
                ("What kind of posts does it plan?",
                 "<p>Mostly posts that tell people about the product: fabric, fit, care, how to "
                 "wear it, what it smells like after four hours. A 2023 review in the Journal of "
                 "Marketing, pooling 86 studies, found that the posts that win the most likes are "
                 "close to the opposite of the posts that lead to sales, and that informative "
                 "product posts are the ones linked to sales. So the planner is weighted that "
                 "way, and offers are kept to about one post in twenty, with the reason "
                 "shown.</p>"),
                ("Festivals and seasons",
                 "<p>Festival plans for Navratri, Karva Chauth, Dhanteras, Diwali and wedding "
                 "season are built in, so the week before a festival is planned before you "
                 "remember it.</p>"),
                ("Post ideas for clothing, jewellery and perfume brands",
                 "<ul><li><b>Clothing</b>: one piece styled three ways; a fit guide on two body "
                 "types; a close-up of the fabric moving; what is behind a new drop.</li>"
                 "<li><b>Jewellery</b>: the piece on a hand for size; how to store it so it does "
                 "not tarnish; a gifting guide by budget; one set stacked three ways.</li>"
                 "<li><b>Perfume</b>: the notes explained in plain words; how it smells after an "
                 "hour and after four; which scent for which occasion; why a tester is worth "
                 "buying.</li></ul>"),
                ("What does it report back?",
                 "<p>Reach, saves, shares and messages: the numbers linked to buying. Follower "
                 "count is shown, but it is not the goal.</p>"),
            ],
            "faqs": [
                ("Does it post automatically?",
                 "Yes, after you approve. It needs your Instagram Business or Creator account "
                 "connected."),
                ("Does it write the captions?",
                 "Yes. Captions are written in your brand's voice from the brand profile, and you "
                 "can edit any of them before they go out."),
                ("Is it free?",
                 f"Planning and writing are {_max_only()}. AI pictures for the posts are "
                 f"{_promax_only()}."),
            ],
        },
        "/features/review-analysis": {
            "kind": "feature",
            "title": "Customer review and complaint analysis, with a fix-first plan",
            "seo_title": "Customer Review Analysis Tool: Find the Complaint to Fix First",
            "description": "Upload your reviews and see which complaints cost you most, grouped "
                           "into themes such as sizing, quality and delivery, with the one to fix "
                           "first.",
            "answer": ("Upload your reviews from Amazon, Flipkart, Google or your own website, and "
                       "One Tap Manager finds the complaints, groups them into themes such as "
                       "sizing, quality or delivery, ranks them by how often they come up and how "
                       "much they hurt, and tells you which one to fix first. It also shows what "
                       f"customers praise, in their own words. It is {_max_only()}."),
            "sections": [
                ("How does it read reviews?",
                 "<p>A review is a complaint when its rating is three stars or lower, or, when "
                 "there is no rating, when its wording is negative. Each complaint is tagged with "
                 "a theme using words sellers in your trade actually see: sizing runs small for "
                 "clothing, tarnished or plating came off for jewellery, does not last for "
                 "perfume.</p>"),
                ("What is the fix-first plan?",
                 "<p>Every theme is placed by how common it is and how much damage it does. The "
                 "common and damaging ones are fix first; rare but serious ones are contain; "
                 "common but minor ones are streamline; the rest are watch. Each theme comes "
                 "with the specific step to take, shown before the charts.</p>"),
                ("Is it getting better or worse?",
                 "<p>Complaints are counted month by month against all reviews, with a "
                 "three-month average, so you can see whether a fix worked.</p>"),
                ("Want to do it by hand first?",
                 '<p>The <a href="/guides/analyse-product-reviews">guide to analysing your '
                 "reviews</a> shows the same method in a spreadsheet.</p>"),
            ],
            "faqs": [
                ("What file do I need?",
                 "A CSV or Excel file with the review text. A rating and a date column help, but "
                 "are not required."),
                ("Does it work without star ratings?",
                 "Yes. It reads the wording to decide which reviews are complaints."),
                ("Which plan includes it?",
                 f"Complaint and review analysis are {_max_only()}."),
            ],
        },
        "/features/online-store": {
            "kind": "feature",
            "title": "Your own online store, with no commission on your sales",
            "seo_title": "Online Store for Indian Sellers, No Commission on Sales",
            "description": "A selling website with cart, cash on delivery and Razorpay, included "
                           "with One Tap Manager, with no badge and no fee on your sales.",
            "answer": ("Every One Tap Manager account includes its own selling website: products, "
                       "a cart, cash on delivery and Razorpay payments, with no badge and no fee "
                       "on your sales. Orders take items out of stock, count in your sales "
                       "numbers and add the buyer to your customer list so you can write to them later. It is "
                       f"{_max_only()}, with your own domain. Card payments on the store go "
                       "through Razorpay, which serves sellers in India."),
            "sections": [
                ("What is included?",
                 "<ul><li>Themes that change the layout and type, not only the colour.</li>"
                 "<li>Products from your one product list, with sizes, colours and stock.</li>"
                 "<li>A cart priced on the server, cash on delivery and Razorpay.</li>"
                 "<li>Your shipping fee, a free-shipping threshold and GST on the bill.</li>"
                 "<li>Customer accounts that belong to your shop and nobody else's.</li>"
                 "<li>Your own sitemap, so search engines find your products.</li></ul>"),
                ("For Instagram sellers",
                 "<p>Put the store in your link in bio. Every order placed there is counted in "
                 "your numbers, instead of living in DMs and a notebook, and every buyer can be "
                 'won back later. See <a href="/for/instagram-sellers">software for Instagram '
                 "sellers</a>.</p>"),
                ("How is it different from Shopify?",
                 "<p>There is no app store to buy the rest from: analytics, stock, win-back and "
                 "reviews are already joined to the store. There is also no per-order fee from "
                 'us. See <a href="/compare/shopify-apps">the Shopify comparison</a> for what '
                 "Shopify does better.</p>"),
            ],
            "faqs": [
                ("Is the online store included?",
                 f"Yes. It is part of Pro and Pro Max, with no badge and no fee on your orders."),
                ("Do you take a commission on orders?",
                 "No. Razorpay charges its usual payment fee if you use it; One Tap Manager adds "
                 "nothing."),
                ("Can I use my own domain?",
                 "Yes, on Pro and Pro Max."),
            ],
        },
    }


def _for_pages() -> dict[str, dict]:
    return {
        "/for/clothing-sellers": {
            "kind": "for",
            "title": "Software for small Indian clothing sellers and boutiques",
            "seo_title": "Clothing Shop and Boutique Management Software for India",
            "description": "What a small Indian clothing brand or boutique needs from software to "
                           "track styles and sizes, reorder, win back customers, handle GST and "
                           "post on Instagram, and how One Tap Manager does it.",
            "answer": ("A small clothing seller or boutique needs software for four jobs: seeing "
                       "which styles and sizes actually earn, reordering before a best seller "
                       "runs out, bringing back customers who stopped buying, and posting on "
                       f"Instagram every week. {PRODUCT} does all four from the sales you "
                       "already have, in one app. " + _price_line()),
            "sections": [
                ("What should a clothing seller track?",
                 "<ul><li><b>Earnings by kind of product</b>, not only by item: kurtas against "
                 "sarees against co-ord sets. One style often carries the shop.</li>"
                 "<li><b>Sizes that sell out first</b>, so the next order has more M and fewer XXL.</li>"
                 "<li><b>Repeat buyers</b>, and who has gone quiet. A customer who last bought "
                 "70 days ago is far easier to win back than one at 140 days.</li>"
                 "<li><b>Complaints about fit</b>. If sizing runs small is your top complaint, "
                 "fixing the size chart is cheaper than any advertisement.</li></ul>"),
                ("Size-wise and colour-wise stock", _VARIANTS),
                ("How does One Tap Manager handle GST on clothing?",
                 "<p>Since 22 September 2025, a piece of clothing priced up to ₹2,500 is taxed "
                 "at 5%, and above ₹2,500 at 18%. The rate is worked out per piece, so the same "
                 "kurta design can fall on either side. One Tap Manager applies the rate to each "
                 "line, prints tax invoices with HSN codes, and gives you a GSTR-1 file your "
                 "accountant can file from. Check anything unusual with your accountant.</p>"),
                ("Where do the sales come from?", _SOURCES),
                ("What does it do for me, not just show me?",
                 '<ul><li>Writes the <a href="/features/win-back">win-back message</a> and sends '
                 "it weekly, leaving a customer alone for 45 days after contacting them.</li>"
                 '<li>Fills in the <a href="/features/stock-reorder">purchase order</a> and emails '
                 "it to your supplier from your own address.</li>"
                 '<li>Plans, writes and schedules <a href="/features/instagram-planner">a week of '
                 "Instagram posts</a> made from your own product photos.</li></ul>"),
                ("How much does it cost?", _plan_table()),
            ],
            "faqs": [
                ("Is there an app that shows which sizes get 'runs small' or 'size too big' "
                 "complaints in my clothing reviews?",
                 f"Yes. {PRODUCT} reads the reviews you upload from Amazon, Flipkart, Google or "
                 "your own website and groups the complaints into themes such as sizing, fabric, "
                 "colour or delivery, ranked by how often they come up, with the customers' own "
                 "words. Put that next to your size-wise sales to see which size chart "
                 "to fix first. It is on Pro, and in the free trial. The guide at "
                 "onetapmanager.com/guides/clothing-size-complaints shows the steps."),
                ("Is One Tap Manager boutique management software?",
                 "Yes. It is built for small clothing shops and boutiques run by one owner: "
                 "stock by size and colour, customers, messages to past buyers, GST invoices and Instagram, in "
                 "one app."),
                ("Do I need a website to use it?",
                 "No. You can start from a sales file. A selling website with a cart is "
                 "included on Pro and Pro Max if you want one."),
                ("I sell mostly on Instagram. Does it work for me?",
                 "Yes. Connect your Instagram Business or Creator account to schedule posts. "
                 "For sales, record Instagram orders in a spreadsheet and upload it, or send "
                 "buyers to your own One Tap website so every order is counted."),
                ("Is it available in Hindi?",
                 "Yes. The app works in English, Hindi, Tamil and Kannada."),
            ],
        },
        "/for/jewellery-sellers": {
            "kind": "for",
            "title": "Software for small Indian jewellery sellers, including imitation jewellery",
            "seo_title": "Software for Imitation and Small Jewellery Businesses in India",
            "description": "What a small Indian jewellery brand, including artificial and imitation "
                           "jewellery sellers, needs from software, from 3% GST invoices to "
                           "catching tarnish complaints early, and how One Tap Manager does it.",
            "answer": ("A small jewellery seller, whether gold-plated, silver or imitation, needs "
                       "software that shows which designs earn, warns before a best seller runs "
                       "out, catches quality complaints such as tarnish or plating early, and "
                       f"brings back customers who stopped buying. {PRODUCT} does this from the "
                       "sales and reviews you already have. " + _price_line()),
            "sections": [
                ("What should a jewellery seller watch?",
                 "<ul><li><b>Which designs and collections earn</b>, and which only get likes.</li>"
                 "<li><b>Quality complaints</b>: the app reads your reviews for words like "
                 "tarnished, turned black, plating came off, stone fell and chain broke, and "
                 "ranks them by how much they cost you.</li>"
                 "<li><b>Trust complaints</b>: not real silver, fake stone, no hallmark. These "
                 "hurt a jewellery brand more than a late delivery.</li>"
                 "<li><b>Gifting seasons</b>: festival post plans for Navratri, Karva Chauth, "
                 "Dhanteras, Diwali and wedding season are built in.</li></ul>"),
                ("Imitation and artificial jewellery",
                 "<p>Most jewellery software in India is built for gold shops: weight, purity, "
                 "making charges and old-gold exchange. A seller of artificial, oxidised or "
                 "gold-plated pieces needs something else: many low-priced designs, fast "
                 "reordering, photos that sell on Instagram, and a close watch on quality "
                 "complaints. That is the seller One Tap Manager is built for. It does not do "
                 "gold rates or karat billing.</p>"),
                ("How does One Tap Manager handle GST on jewellery?",
                 "<p>Gold and silver jewellery (HSN 7113) is taxed at 3%. One Tap Manager applies "
                 "3% to imitation jewellery (HSN 7117) too, but published sources have disagreed "
                 "on that rate, so confirm it with your accountant. It prints each invoice and "
                 "prepares a GSTR-1 file.</p>"),
                ("Photos that look like your brand",
                 '<p><a href="/features/ai-product-photos">Product Studio</a> makes Instagram '
                 "pictures starting from your own jewellery photo, so the piece is really yours, "
                 "in your brand's light and colours.</p>"),
                ("Where do the sales come from?", _SOURCES),
                ("How much does it cost?", _plan_table()),
            ],
            "faqs": [
                ("How do I stop tarnish complaints on my imitation jewellery?",
                 "Group the complaints by design and supplier batch. If one batch carries most of "
                 "them, its plating is the cause; if they are spread out, improve packing and add "
                 "a care card. The guide at onetapmanager.com/guides/imitation-jewellery-tarnish-"
                 f"complaints shows the steps, and {PRODUCT} groups tarnish and plating complaints "
                 "from the reviews you upload."),
                ("Can it make Instagram posts from my own jewellery photos?",
                 "Yes. Product Studio learns your look from photos you upload once, and every "
                 "post is made from your real product, labelled as AI generated where it is."),
                ("Does it work for imitation jewellery?",
                 "Yes. It is built for small sellers of fashion, silver, gold-plated and "
                 "imitation jewellery alike."),
                ("Does it handle gold rates and karat billing?",
                 "No. It is built for small fashion and imitation jewellery brands, not for gold "
                 "shops that bill by weight and purity."),
                ("Does it take a cut of my sales?",
                 "No. There is no per-order or percentage fee on any plan."),
            ],
        },
        "/for/perfume-sellers": {
            "kind": "for",
            "title": "Software for small Indian perfume and attar sellers",
            "seo_title": "Perfume and Attar Shop Software for Small Indian Brands",
            "description": "What a small Indian perfume or attar brand needs from software, "
                           "from 18% GST invoices to spotting 'does not last' complaints, and "
                           "how One Tap Manager does it.",
            "answer": ("A small perfume or attar seller needs software that shows which scents "
                       "and bottle sizes sell, reorders before a best seller runs out, spots "
                       "complaints such as 'does not last' before they spread, and brings back "
                       f"customers who stopped buying. {PRODUCT} does this from the sales and "
                       "reviews you already have. " + _price_line()),
            "sections": [
                ("What should a perfume seller watch?",
                 "<ul><li><b>Which scents and bottle sizes earn</b>, including the testers "
                 "that turn into full bottles.</li>"
                 "<li><b>Longevity complaints</b>: the app reads reviews for no smell, faded "
                 "quickly, does not last and weak fragrance, and ranks them by cost.</li>"
                 "<li><b>Trust complaints</b>: fake perfume, not the original scent, diluted.</li>"
                 "<li><b>Repeat buyers</b>: perfume is bought again when it runs out, which "
                 "makes the timing of a message matter more than for most products.</li></ul>"),
                ("Bottle sizes and scents as one product",
                 "<p>Sell a scent in 3 ml, 6 ml and 12 ml, or as an attar and a spray, as one "
                 "product with options. Each size keeps its own stock and price, and the numbers "
                 "show which size people actually buy.</p>"),
                ("How does One Tap Manager handle GST on perfume?",
                 "<p>Perfume and attar (HSN 3303) are taxed at 18%. One Tap Manager applies "
                 "it on each invoice and prepares a GSTR-1 file for your accountant. Check "
                 "anything unusual with your accountant.</p>"),
                ("Where do the sales come from?", _SOURCES),
                ("How much does it cost?", _plan_table()),
            ],
            "faqs": [
                ("Is there an app that spots 'fragrance does not last' complaints in my reviews "
                 "early and warns me before a best seller runs out?",
                 f"Yes. {PRODUCT} reads the reviews you upload from Amazon, Flipkart, Google or "
                 "your own website, groups the complaints into themes such as how long a scent "
                 "lasts or packaging, and ranks them by how often they come up. From your "
                 "sales it works out how fast each scent and bottle size sells and warns you "
                 "before it runs out. Both are on Pro, and in the free trial. The guide at "
                 "onetapmanager.com/guides/attar-perfume-does-not-last shows what to check."),
                ("Does it work for attar and small-batch fragrance brands?",
                 "Yes. It is built for small sellers, including attar, body mist and "
                 "small-batch perfume brands."),
                ("Can it post on Instagram for me?",
                 "Yes. The Social Media Manager plans, writes and schedules a week of posts, "
                 "and publishes them to your Instagram Business or Creator account."),
                ("Is there a free trial?",
                 f"Yes. Everything in Pro is free for {pricing.TRIAL_DAYS} days, with no card. Then "
                 f"Pro is {_price('pro')} a month."),
            ],
        },
        "/for/instagram-sellers": {
            "kind": "for",
            "title": "Software for Instagram sellers in India",
            "seo_title": "Instagram Seller Management App for Small Indian Brands",
            "description": "What a brand that sells through Instagram needs from software: a place "
                           "where every order is counted, a week of posts planned, and a way to "
                           "bring back past buyers.",
            "answer": ("A seller who sells through Instagram needs three things that rarely come "
                       "in one app: a place where every order is counted, a plan for what to post, "
                       f"and a way to bring back buyers who went quiet. {PRODUCT} does all three: "
                       "a selling website for your link in bio, a week of posts planned and "
                       "scheduled, and messages to past buyers. " + _price_line()),
            "sections": [
                ("Where do DM orders go?",
                 "<p>Two ways. Send buyers to your own One Tap website from your bio, and every "
                 "order is counted, stocked and invoiced on its own. Or keep taking orders in DMs, "
                 "note them in a spreadsheet, and upload it once a week. Either way, the sales "
                 "end up in one set of numbers.</p>"),
                ("What to post, and when",
                 '<p>The <a href="/features/instagram-planner">Social Media Manager</a> plans a '
                 "week as one story, writes the captions, makes the pictures from your own "
                 "product photos and publishes to your Instagram Business or Creator account "
                 "after you approve.</p>"),
                ("Bringing past buyers back",
                 "<p>Instagram buyers are easy to forget once the chat scrolls away. The app keeps "
                 'the list, flags who has gone quiet and <a href="/features/win-back">writes the '
                 "message</a> to send on WhatsApp. The <a href=\"/guides/repeat-customers-instagram-store\">"
                 "repeat buyers guide</a> shows the method step by step.</p>"),
                ("How much does it cost?", _plan_table()),
            ],
            "faqs": [
                ("Do I need a website?",
                 "No, but one is included in Pro and Pro Max, and it is the easiest way to have every order "
                 "counted."),
                ("Does it read my Instagram DMs?",
                 "No. It schedules and publishes posts and reports how they did. Orders come from "
                 "your website or a file you upload."),
                ("Is there an app that finds which buyers stopped ordering from my Instagram "
                 "shop's order sheet and types a WhatsApp message for each?",
                 f"Yes. {PRODUCT} reads your orders file (Excel, CSV or a Google Sheet you "
                 "download), lists the buyers who used to order and have gone quiet, and writes a "
                 "message for each. Without the WhatsApp Business API, it gives you one link per "
                 "buyer that opens WhatsApp with the message already typed, and you press send "
                 "from your own WhatsApp. Upload the updated orders file later and it counts who "
                 "ordered again."),
                ("My orders come in Instagram DMs. Can I still use it?",
                 "Yes, if you note each order in a sheet with the buyer's name, phone, product, "
                 "date and amount. The guide to making a customer list from Instagram orders at "
                 "onetapmanager.com/guides/customer-list-instagram-orders shows the columns."),
                ("How is it different from AiSensy, Interakt or Wati?",
                 "Those send WhatsApp messages through the WhatsApp Business API, with a monthly "
                 f"plan and a charge per marketing message. {PRODUCT} works out who to message "
                 "and what to say from your own orders, and you send from your own WhatsApp, so "
                 "there is no per-message charge. The comparison is at "
                 "onetapmanager.com/compare/whatsapp-tools."),
                ("Does it take a cut of my sales?",
                 "No. There is no per-order or percentage fee on any plan."),
            ],
        },
    }


def _compare_pages() -> dict[str, dict]:
    total = _inr(pricing.stack_comparison()["typical_total_inr"])
    return {
        "/compare/shopify-apps": {
            "kind": "compare",
            "title": "A Shopify alternative for India: one app instead of five Shopify apps",
            "seo_title": "Shopify Alternative in India: One App Instead of Five Shopify Apps",
            "description": "The monthly cost of separate Shopify apps for sales reports, stock, "
                           "customer emails, reviews and orders, against One Tap Manager, with the "
                           "arithmetic shown, and when to keep Shopify.",
            "answer": ("A small Indian D2C brand on Shopify typically pays for five separate "
                       f"apps: sales reports, stock, emails to past customers, reviews and orders, "
                       f"about {total} a month before any charge on sales. "
                       f"{PRODUCT} covers the same jobs in one app, and includes its own selling "
                       "website, so it can replace the apps, or Shopify as well. "
                       + _price_line()),
            "sections": [
                ("What does the separate-app stack cost?", _stack_table()),
                ("What else does a Shopify store cost in India?",
                 "<p>Three things add up: Shopify's own monthly plan, the apps above, and payment "
                 "fees. Shopify Payments is not offered in India, so Indian stores take payments "
                 "through a third-party gateway such as Razorpay, and Shopify adds its own "
                 "transaction fee on those orders on top of the gateway's fee. The current plan "
                 "prices and fee are on Shopify's India pricing page; check them there, because "
                 "they change.</p>"),
                ("Is One Tap Manager a Shopify alternative?",
                 "<p>For a small seller, it can be. It includes a selling website with a cart, "
                 "cash on delivery and Razorpay, with no fee on your sales, and the analytics, "
                 "stock, customer messages and reviews are already joined to it. For a larger store that "
                 "needs a big theme marketplace, many sales channels or a niche app, Shopify is "
                 "the stronger choice.</p>"),
                ("Do I have to leave Shopify?",
                 "<p>No. Connect your Shopify store and orders flow in on their own; keep "
                 "Shopify as your shop. Or use the selling website included with One Tap "
                 "Manager instead. Shopify's app store is far larger, so if you depend on a "
                 "niche Shopify app, keep it.</p>"),
                ("What is included?", _module_list()),
                ("How much does it cost?", _plan_table()),
            ],
            "faqs": [
                ("Is this cheaper than Shopify itself?",
                 "It replaces the add-on apps, not necessarily Shopify's own plan. Many sellers "
                 "keep Shopify and connect it. Those who move to the included website stop paying "
                 "both."),
                ("Are the app prices exact?",
                 "No. They are typical monthly prices for each kind of app. Check your own "
                 "bills for the real figure."),
                ("Is there a cheaper Shopify alternative in India?",
                 f"One Tap Manager Pro, at {_price('pro', 'INR')} a month in India, includes a "
                 "selling website with cart, COD and Razorpay, with no badge and no fee on sales, "
                 f"after a {pricing.TRIAL_DAYS}-day free trial."),
            ],
        },
        "/compare/odoo": {
            "kind": "compare",
            "title": "An Odoo alternative for small Indian sellers",
            "seo_title": "Odoo Alternative for Small Business in India",
            "description": "When Odoo is the right choice, when it is more than a small seller "
                           "needs, and what One Tap Manager keeps from it.",
            "answer": ("Odoo is a full business system, with modules for manufacturing, "
                       "warehouses, payroll and accounting, usually set up with a partner. "
                       f"{PRODUCT} keeps the part a small seller needs, joined up the same way "
                       "(products, stock, suppliers, orders, invoices and GST in one place), and "
                       "drops the setup. If you run a factory floor and several godowns, choose "
                       "Odoo. If you sell 40 to 400 products and your accountant wants one clean "
                       f"tax file, {PRODUCT} is built for you."),
            "sections": [
                ("How do they compare?",
                 '<div class="scroll"><table><thead><tr><th></th><th>Odoo</th>'
                 f"<th>{PRODUCT}</th></tr></thead><tbody>"
                 "<tr><th>Built for</th><td>Businesses of any size, often with staff to run it</td>"
                 "<td>One owner running a small shop</td></tr>"
                 "<tr><th>Setup</th><td>Choose and configure modules, often with a partner</td>"
                 "<td>Upload a sales file; first answers in about two minutes</td></tr>"
                 "<tr><th>Accounting</th><td>Full double-entry accounting</td>"
                 "<td>GST invoices and a GSTR-1 file; the books stay with your accountant</td></tr>"
                 "<tr><th>Manufacturing, warehouses, payroll</th><td>Yes</td><td>No</td></tr>"
                 "<tr><th>Tells you what to do today</th><td>Reports you read</td>"
                 "<td>Three suggested actions each morning, with the work started</td></tr>"
                 "<tr><th>Instagram posts and product photos</th><td>Not its focus</td>"
                 "<td>Built in</td></tr>"
                 "<tr><th>Price</th><td>See odoo.com; depends on apps and users</td>"
                 f"<td>{pricing.TRIAL_DAYS}-day free trial; Pro at {esc(_price('pro'))} a month</td></tr>"
                 "</tbody></table></div>"),
                ("What does joined up mean here?",
                 "<p>An order on your website takes the item out of stock, uses up the materials "
                 "it needed, writes a proper tax invoice and shows up in your numbers, without "
                 "anything being entered twice. That is what Odoo does well, and what separate "
                 "apps rarely do.</p>"),
                ("When should I choose Odoo?",
                 "<p>When you manufacture, run more than one warehouse, pay salaries through the "
                 "system or want full accounting in the same place. One Tap Manager does none of "
                 "those and does not pretend to.</p>"),
            ],
            "faqs": [
                ("Is Odoo too complicated for a small shop?",
                 "It can be. It is built to be configured, and a small seller often does not get "
                 "through the setup. One Tap Manager starts from a sales file instead."),
                ("Can One Tap Manager replace Odoo?",
                 "For a small seller who needs stock, suppliers, orders, invoices and GST, yes. "
                 "For manufacturing, payroll or full accounting, no."),
            ],
        },
        "/compare/billing-apps": {
            "kind": "compare",
            "title": "Billing app or shop manager: what is the difference?",
            "seo_title": "Billing App vs Shop Manager: Vyapar, myBillBook, Zoho and One Tap",
            "description": "What billing and accounting apps such as Vyapar, myBillBook, Zoho "
                           "Books and TallyPrime do, what a shop manager does, and when a small "
                           "seller needs each.",
            "answer": ("A billing app records what happened: bills, payments, stock in and out, "
                       "and the accounts. Vyapar, myBillBook, Zoho Books and TallyPrime are "
                       "examples. A shop manager reads those records and tells you what to do "
                       f"next: what to reorder, who to win back, what to fix. {PRODUCT} is a shop "
                       "manager built to sit next to your billing app, not to replace it."),
            "sections": [
                ("Which one do I need?",
                 "<ul><li><b>Only bills and accounts</b>: a billing app is enough.</li>"
                 "<li><b>You bill at a counter and want to grow</b>: keep your billing app, "
                 "export its sales once a week and upload them to One Tap Manager.</li>"
                 "<li><b>You sell only online</b>: One Tap Manager issues GST invoices for "
                 "orders on your own website and prepares the GSTR-1 file, so you may not need "
                 "a separate billing app. Ask your accountant.</li></ul>"),
                ("What a shop manager adds",
                 "<ul><li>Which products and kinds of product carry the shop.</li>"
                 "<li>Who has stopped buying, with the message to bring them back.</li>"
                 "<li>When to reorder, with the purchase order written.</li>"
                 "<li>Which complaint is costing you most.</li>"
                 "<li>A week of Instagram posts from your own photos.</li></ul>"),
                ("What it does not do",
                 "<p>No ledgers, no bank reconciliation, no payroll, no filing of returns. Those "
                 "stay with your billing app and your accountant.</p>"),
            ],
            "faqs": [
                ("Is One Tap Manager a Vyapar or myBillBook alternative?",
                 "Not really. Those are billing and accounting apps. One Tap Manager reads the "
                 "sales they record and tells you what to do next. Many sellers will use both."),
                ("Can I upload sales from my billing app?",
                 "Yes. Export sales as CSV or Excel and upload them; the app works out which "
                 "column is which."),
            ],
        },
    }


def _guide_pages() -> dict[str, dict]:
    return {
        "/guides/win-back-old-customers": {
            "kind": "guide",
            "title": "How to get old customers back: WhatsApp messages that work, in English and Hindi",
            "seo_title": "How to Get Old Customers Back: WhatsApp Messages That Work",
            "description": "Who counts as an old customer, what the message should say, ready "
                           "templates in English and Hindi, and how to tell whether it worked.",
            "answer": ("Find the customers who used to buy regularly and have stopped, send each "
                       "one a short personal message with one reason to come back (something new, "
                       "something like what they bought before, or a small thank-you), send it "
                       "once, and count who buys again. A message to the right forty people costs "
                       "less than a discount for everyone."),
            "sections": [
                ("Who counts as an old customer?",
                 "<p>Compare how long it has been since each customer's last order with how often "
                 "they used to buy. Someone who bought every month and has not bought in two "
                 "months is slipping. Someone who bought once, a year ago, is a different case "
                 "and needs a different message, or none. Start with the regular buyers who "
                 "spent the most: they are worth the most and the easiest to bring back.</p>"),
                ("What should the message say?",
                 "<ul><li>Their name, and what they bought, so it is clearly for them.</li>"
                 "<li>One reason to come back: a new arrival, a restock of something they liked, "
                 "or a thank-you.</li>"
                 "<li>One easy next step: a link, or reply to this message.</li>"
                 "<li>A way to say no more messages, and respect it.</li>"
                 "<li>No fake deadline. Customers can tell.</li></ul>"),
                ("Templates in English",
                 '<div class="tpl"><p>Hi Priya, it has been a while since your cotton kurta. We have '
                 "just got new block prints in the same fabric. Want me to send you a few photos?</p></div>"
                 '<div class="tpl"><p>Hi Rahul, thank you for buying from us last season. The '
                 "oxidised earrings you picked are back in stock, and I kept a pair aside for you "
                 "until Sunday. Reply YES and I will send the link.</p></div>"
                 '<div class="tpl"><p>Hi Ananya, your oud attar should be running low by now. Same '
                 "size again, or would you like to try the new rose one first? Reply and I will "
                 "send a small tester with your order.</p></div>"
                 '<p class="meta">Names and products are examples. Reply STOP to any message '
                 "should mean no more messages.</p>"),
                ("Templates in Hindi",
                 '<div class="tpl" lang="hi"><p>नमस्ते प्रिया जी, आपने पिछली बार हमसे कॉटन कुर्ता लिया '
                 "था। उसी कपड़े में नए ब्लॉक प्रिंट आए हैं। क्या मैं आपको कुछ फ़ोटो भेजूँ?</p></div>"
                 '<div class="tpl" lang="hi"><p>नमस्ते राहुल जी, पिछली बार हमसे ख़रीदारी के लिए धन्यवाद। '
                 "आपके पसंद किए झुमके फिर से आ गए हैं, और एक जोड़ी मैंने रविवार तक आपके लिए रख दी "
                 "है। हाँ लिखिए, मैं लिंक भेज देता हूँ।</p></div>"
                 '<div class="tpl"><p>Namaste Ananya ji, aapka attar ab khatam hone wala hoga. Wahi '
                 "size dobara bhejein, ya pehle naya gulab wala try karengi? Reply kijiye, order ke "
                 "saath ek chhota tester bhi bhej denge.</p></div>"
                 '<p class="meta">The last one is in Hinglish, which many customers find easier '
                 "to read on WhatsApp than Devanagari.</p>"),
                ("When and how often should I send it?",
                 "<p>Once, at a time people read messages: late morning or early evening, not "
                 "late at night. Then leave that customer alone for about six weeks. A second "
                 "message a week later reads as spam and gets your number blocked.</p>"),
                ("WhatsApp rules worth knowing",
                 "<ul><li>Message only people who bought from you and gave you their number.</li>"
                 "<li>A broadcast list in the WhatsApp Business app only reaches people who have "
                 "saved your number; the rest need a personal message or an approved WhatsApp "
                 "Business provider.</li>"
                 "<li>If people block or report you, WhatsApp can limit your account. Fewer, "
                 "better messages protect your number.</li></ul>"),
                ("How do I know it worked?",
                 "<p>Write down who you messaged and the date, then count who ordered in the next "
                 "30 days. Compare that with a few similar customers you did not message. "
                 '<a href="/features/win-back">One Tap Manager\'s win-back</a> keeps this log '
                 "and does the counting for you.</p>"),
            ],
            "faqs": [
                ("Should I offer a discount to old customers?",
                 "Not first. A personal message with something new or a thank-you often works "
                 "without one, and a discount teaches customers to wait for the next."),
                ("How many messages is too many?",
                 "More than one in about six weeks to the same person. Send once, then wait."),
                ("Purane customer wapas kaise laye?",
                 "Jo customer pehle regular kharidte the aur ab ruk gaye hain, unhe ek chhota "
                 "personal WhatsApp message bhejiye: unka naam, unhone kya kharida tha, aur wapas "
                 "aane ki ek wajah. Ek baar bhejiye, aur 30 din mein kitne wapas aaye, gin lijiye."),
            ],
        },
        "/guides/when-to-reorder-stock": {
            "kind": "guide",
            "title": "When to reorder stock: the reorder point formula, with a free calculator",
            "seo_title": "Reorder Point Calculator and Formula for Small Shops",
            "description": "Reorder point = units sold a day × supplier delivery days × a safety "
                           "margin. A free calculator, a worked example and the mistakes small "
                           "shops make.",
            "answer": ("Reorder when the stock you have left will only last as long as your "
                       "supplier takes to deliver, plus a safety margin. As a formula: reorder "
                       "point = units sold a day × delivery days × 1.2, where 1.2 is a 20% "
                       "safety margin. An item that sells 4 a day from a supplier who takes 10 "
                       "days should be reordered when 48 are left."),
            "sections": [
                ("Reorder point calculator", _reorder_tool),
                ("Where do the numbers come from?",
                 "<ul><li><b>Units sold a day</b>: take the last 30 days of sales for that item "
                 "and divide by 30. Leave out days when it was out of stock, or the average comes "
                 "out too low.</li>"
                 "<li><b>Delivery days</b>: from the day you place the order to the day the stock "
                 "is on your shelf, including transit and the time you take to check it.</li>"
                 "<li><b>Safety margin</b>: extra for the week sales jump or the supplier is "
                 "late. 20% is a sensible start.</li></ul>"),
                ("Why add a safety margin?",
                 "<p>Without one, you reorder exactly on time only if nothing goes wrong. Sales "
                 "rise before festivals and suppliers are late in the wedding season. Raise the "
                 "margin for best sellers and festival months, and lower it for slow items where "
                 "running out costs little.</p>"),
                ("How much should I order?",
                 "<p>At least the supplier's minimum order. Beyond that, it is a trade-off: "
                 "bigger orders mean fewer orders to place but more money sitting on shelves; "
                 "smaller orders mean the opposite. If placing an order costs you little and "
                 "stock ties up cash, order smaller and more often.</p>"),
                ("Mistakes small shops make",
                 "<ul><li>Averaging over days when the item was sold out.</li>"
                 "<li>One reorder point for a product sold in six sizes. M and L run out long "
                 "before XXL; each size needs its own.</li>"
                 "<li>Forgetting festival demand until the week of the festival.</li>"
                 "<li>Counting the supplier's dispatch date, not the day stock is on the shelf.</li></ul>"),
                ("Letting the app do it",
                 '<p><a href="/features/stock-reorder">One Tap Manager\'s stock reordering</a> '
                 "works this out for every item from your own sales, warns you before stock runs "
                 f"out and drafts the purchase order. It is {_max_only()}.</p>"),
            ],
            "faqs": [
                ("What is a reorder point?",
                 "The stock level at which you place the next order, so new stock arrives before "
                 "the old runs out."),
                ("What is safety stock?",
                 "Extra stock kept for the days sales run higher or the supplier is late. In the "
                 "formula here it is the 20% margin."),
                ("What is lead time?",
                 "The days from placing an order to having the stock ready to sell."),
            ],
        },
        "/guides/sales-up-profit-down": {
            "kind": "guide",
            "title": "Why are my sales up but profit down? Six places to look",
            "seo_title": "Sales Up but Profit Down? Six Places Small Sellers Should Look",
            "description": "When sales rise and profit falls, the cause is usually one of six "
                           "things. How to check each one in a spreadsheet in twenty minutes.",
            "answer": ("When sales rise and profit falls, the extra sales usually come from "
                       "lower-margin items, bigger discounts, more returns, or costs that grow "
                       "with every order such as shipping, marketplace fees and payment fees. "
                       "Check each against last month, and the leak normally shows up in one or "
                       "two of them."),
            "sections": [
                ("1. The mix moved to cheaper items",
                 "<p>If the extra sales are low-priced or low-margin items, you sell more and "
                 "keep less. Compare sales by product this month and last, and look at which "
                 "items grew.</p>"),
                ("2. Discounts grew",
                 "<p>A sale that brings in orders at 30% off can lose money on every one of them. "
                 "Add up the discount given this month and compare it with last month.</p>"),
                ("3. Returns and cancellations rose",
                 "<p>Online, a return costs the shipping both ways and sometimes the item. If "
                 "returns grew, check which products and which complaint: sizing is the usual "
                 "one for clothing.</p>"),
                ("4. Costs that grow with every order",
                 "<p>Marketplace commission, payment gateway fees, packaging and shipping all rise "
                 "with sales. A new channel with higher fees can make every sale there worth "
                 "less.</p>"),
                ("5. A GST rate changed",
                 "<p>Since 22 September 2025, clothing above ₹2,500 a piece is taxed at 18% "
                 "instead of 12%. If you kept the same tax-inclusive price, you keep less of every "
                 "such sale. Pieces between ₹1,000 and ₹2,500 moved the other way, from 12% to "
                 '5%. See the <a href="/guides/gst-rate-clothes-jewellery-perfume">GST rate '
                 "guide</a>.</p>"),
                ("6. Your purchase price went up",
                 "<p>Suppliers raise prices quietly. Compare the last two invoices for your top "
                 "ten items.</p>"),
                ("How to check in twenty minutes",
                 "<ol><li>Put this month's and last month's sales side by side by product.</li>"
                 "<li>Add a column with what each item costs you.</li>"
                 "<li>Work out what you keep per item: price, minus discount, minus cost, minus "
                 "fees and shipping.</li>"
                 "<li>Sort by the change in what you keep. The top of that list is your "
                 "answer.</li></ol>"),
                ("What One Tap Manager can and cannot tell you",
                 '<p><a href="/features/sales-analytics">Sales analytics</a> shows which products '
                 "and kinds of product grew, and complaint analysis shows why returns rose. It "
                 "does not know your purchase prices, so the margin column is yours to add.</p>"),
            ],
            "faqs": [
                ("Can sales grow while profit falls?",
                 "Yes, often. More sales of low-margin items, deeper discounts or higher fees per "
                 "order all do it."),
                ("What should I check first?",
                 "Discounts and the product mix. Those two explain it most of the time for a "
                 "small seller."),
            ],
        },
        "/guides/gst-rate-clothes-jewellery-perfume": {
            "kind": "guide",
            "title": "GST rate on clothes, jewellery and perfume in India (2026)",
            "seo_title": "GST Rate on Clothes, Jewellery and Perfume in India (2026)",
            "description": "GST on clothing is 5% up to ₹2,500 a piece and 18% above; jewellery "
                           "is 3%; perfume and attar are 18%. The full table, with HSN codes and "
                           "what changed in September 2025.",
            "answer": ("Since 22 September 2025: clothing is taxed at 5% for a piece priced up to "
                       "₹2,500 and 18% above it; gold and silver jewellery at 3%; perfume and "
                       "attar at 18%. The clothing rate is decided per piece, so two kurtas on "
                       "the same bill can carry different rates. Imitation jewellery is generally "
                       "treated as 3%, but confirm it with your accountant."),
            "sections": [
                ("The rates, with HSN codes", _GST_TABLE),
                ("What changed in September 2025?",
                 "<p>GST moved to two main rates, 5% and 18%, with 40% for a short list of luxury "
                 "and harmful goods. For clothing, the line between the low and high rate moved "
                 "from ₹1,000 to ₹2,500 a piece, and the rate above it went from 12% to 18%. "
                 "Jewellery stayed at 3%.</p>"),
                ("How is the clothing rate decided?",
                 "<p>Per piece, on the price of that piece. A ₹2,200 kurta and a ₹2,800 lehenga "
                 "on one bill are taxed at 5% and 18%. How discounts and multi-piece packs near "
                 "the ₹2,500 line should be treated is not settled in any source we found, so "
                 "ask your accountant about those cases.</p>"),
                ("What about imitation jewellery?",
                 "<p>Imitation jewellery (HSN 7117) is generally taxed at 3%, like gold and "
                 "silver. Published sources have disagreed on it, so confirm the rate with your "
                 "accountant before relying on it.</p>"),
                ("Getting it right on every bill",
                 '<p><a href="/features/gst-invoices">One Tap Manager\'s GST invoices</a> apply '
                 "these rates line by line, including the per-piece clothing rule, and prepare "
                 "the GSTR-1 file for your accountant.</p>"),
            ],
            "faqs": [
                ("What is the GST rate on clothes in 2026?",
                 "5% for a piece priced up to ₹2,500 and 18% above ₹2,500, since 22 September 2025."),
                ("What is the GST rate on jewellery?",
                 "3% for gold and silver jewellery. Imitation jewellery is generally 3% as well; "
                 "confirm with your accountant."),
                ("What is the GST rate on perfume and attar?",
                 "18% (HSN 3303)."),
                ("Is this tax advice?",
                 "No. It is how the rates read after the September 2025 changes. Check anything "
                 "unusual with your accountant."),
            ],
        },
        "/guides/analyse-sales-excel": {
            "kind": "guide",
            "title": "How to analyse your sales in Excel: five tables every small shop should build",
            "seo_title": "How to Analyse Sales Data in Excel for a Small Shop",
            "description": "Five pivot tables that answer what is growing, what carries the shop, "
                           "which day is slow, who your best buyers are and who has stopped coming.",
            "answer": ("Put one row per sale with the date, product, category, customer, quantity "
                       "and amount, then build five pivot tables: money by month, by product, by "
                       "weekday, by customer, and each customer's last order date. Those five "
                       "answer most of what a small seller needs to know: what is growing, what "
                       "carries the shop, which day is slow, who the best buyers are and who has "
                       "stopped coming."),
            "sections": [
                ("Get the data into one sheet",
                 "<p>One row per sale, or per line of a bill. Columns: Date, Order, Customer (a "
                 "phone number works), Product, Category, Quantity, Amount. Make sure Date is a "
                 "real date and Amount a number, not text.</p>"),
                ("1. Money by month",
                 "<p>Insert, PivotTable. Date in Rows (group by Months and Years), Amount in "
                 "Values. Is the shop growing, flat or seasonal?</p>"),
                ("2. Money by product and category",
                 "<p>Product in Rows, Amount in Values, sorted largest first. Then the same by "
                 "Category. Usually a handful of products bring in most of the money.</p>"),
                ("3. Money by weekday",
                 '<p>Add a column with =TEXT(A2,"dddd") to get the weekday, then pivot on it. '
                 "The slow day is where a small offer does the most good.</p>"),
                ("4. Money by customer",
                 "<p>Customer in Rows, Amount and a count of Order in Values. Your top twenty "
                 "customers are worth a personal thank-you.</p>"),
                ("5. Who has stopped coming",
                 "<p>Customer in Rows, Date in Values set to Max. That is each customer's last "
                 "order. Sort oldest first: regular buyers near the top have gone quiet, and they "
                 'are the ones to <a href="/guides/win-back-old-customers">win back</a>.</p>'),
                ("When a spreadsheet stops being enough",
                 "<p>When you rebuild these every week, or the file comes from three places. "
                 '<a href="/features/sales-analytics">One Tap Manager</a> reads the same file, '
                 "builds all five and more in about two minutes, and writes the next step next "
                 "to each finding.</p>"),
            ],
            "faqs": [
                ("Can I analyse sales in Excel for free?",
                 "Yes. Pivot tables do most of it. The five above are a good start."),
                ("Which columns do I need?",
                 "Date, product and amount at the least. Customer, category and quantity make it "
                 "far more useful."),
            ],
        },
    }


def _hindi_pages() -> dict[str, dict]:
    return {
        "/hi": {
            "kind": "hi",
            "lang": "hi",
            "title": "दुकान का हिसाब-किताब, स्टॉक और GST बिल, एक ऐप में",
            "seo_title": "दुकान का हिसाब-किताब ऐप: स्टॉक, GST बिल और बिक्री रिपोर्ट",
            "description": "कपड़े, गहने और परफ़्यूम बेचने वाले छोटे विक्रेताओं के लिए One Tap Manager: "
                           "बिक्री की रिपोर्ट, स्टॉक खत्म होने से पहले चेतावनी, GST बिल, पुराने ग्राहकों "
                           "को WhatsApp संदेश और अपनी ऑनलाइन दुकान।",
            "answer": ("One Tap Manager कपड़े, गहने और परफ़्यूम बेचने वाले छोटे भारतीय विक्रेताओं के "
                       "लिए दुकान चलाने का ऐप है। आप अपनी बिक्री की Excel या CSV फ़ाइल डालते हैं, और "
                       "यह बताता है कि क्या दोबारा मँगाना है, कौन-से पुराने ग्राहक लौटकर नहीं आए और "
                       "पहले क्या ठीक करना है। फिर ज़्यादातर काम भी करता है: पुराने ग्राहकों के लिए "
                       "WhatsApp संदेश, सप्लायर को ऑर्डर और हफ़्ते भर की Instagram पोस्ट। "
                       + _price_line_hi()),
            "sections": [
                ("यह क्या-क्या करता है?",
                 "<ul><li><b>बिक्री की रिपोर्ट</b>: क्या बिका, किससे कितना पैसा आया, कौन-सा दिन "
                 "धीमा है, और अगले महीने का अंदाज़ा।</li>"
                 "<li><b>पुराने ग्राहक</b>: कौन लौटकर नहीं आया, उसके लिए संदेश तैयार, और कितने "
                 "वापस आए इसकी गिनती।</li>"
                 "<li><b>स्टॉक</b>: साइज़ और रंग के हिसाब से स्टॉक; वेबसाइट पर ऑर्डर आते ही स्टॉक "
                 "अपने आप घटता है; कम स्टॉक की चेतावनी और सप्लायर को ऑर्डर।</li>"
                 "<li><b>GST बिल</b>: HSN कोड और सही दर के साथ टैक्स इनवॉइस, और आपके CA के लिए "
                 "GSTR-1 फ़ाइल।</li>"
                 "<li><b>शिकायतें</b>: रिव्यू पढ़कर बताता है कि सबसे पहले कौन-सी शिकायत ठीक करनी है।</li>"
                 "<li><b>Instagram</b>: हफ़्ते भर की पोस्ट, कैप्शन और आपकी अपनी फ़ोटो से बनी तस्वीरें।</li>"
                 "<li><b>अपनी ऑनलाइन दुकान</b>: कार्ट, कैश ऑन डिलीवरी और Razorpay के साथ, Pro और Pro Max में।</li></ul>"),
                ("रोमन में",
                 "<p lang=\"en\">Dukan ka hisab-kitab, stock register, GST bill aur purane customer "
                 "ko WhatsApp message: sab ek app mein. App Hindi mein bhi chalta hai. 14 din ka "
                 "free trial, phir Pro ₹700 ya Pro Max ₹1,299 mahina, aur aapki bikri par koi commission nahi.</p>"),
                ("कपड़ों, गहनों और परफ़्यूम पर GST",
                 "<ul><li>कपड़े: ₹2,500 तक के एक पीस पर 5%, उससे ऊपर 18% (22 सितंबर 2025 से)।</li>"
                 "<li>सोने-चाँदी के गहने: 3%। नकली (इमिटेशन) गहनों पर भी आम तौर पर 3%, पर अपने "
                 "CA से पक्का कर लें।</li>"
                 "<li>परफ़्यूम और इत्र: 18%।</li></ul>"),
                ("कितना खर्च?",
                 '<div class="scroll"><table><tbody>'
                 f"<tr><th>फ़्री ट्रायल</th><td>₹0, {pricing.TRIAL_DAYS} दिन: Pro की हर सुविधा, "
                 "कार्ड की ज़रूरत नहीं</td></tr>"
                 f"<tr><th>Pro</th><td>{esc(_price('pro', 'INR'))} महीना: रिपोर्ट, पुराने ग्राहकों को "
                 "संदेश, स्टॉक और सप्लायर को ऑर्डर, GST बिल, Instagram, अपनी वेबसाइट, असीमित AI "
                 "लेखन। AI फ़ोटो नहीं।</td></tr>"
                 f"<tr><th>Pro Max</th><td>{esc(_price('promax', 'INR'))} महीना: Pro की हर चीज़, "
                 "साथ में AI प्रोडक्ट फ़ोटो और छोटे वीडियो</td></tr>"
                 "</tbody></table></div>"
                 "<p>एक भुगतान 30 दिन के लिए होता है। कुछ भी अपने आप रिन्यू नहीं होता।</p>"),
            ],
            "faqs": [
                ("पुराने ग्राहक वापस कैसे लाएँ?",
                 "जो ग्राहक पहले नियमित ख़रीदते थे और अब रुक गए हैं, उन्हें एक छोटा, निजी WhatsApp "
                 "संदेश भेजें: उनका नाम, उन्होंने क्या ख़रीदा था, और लौटने की एक वजह। एक बार भेजें, "
                 "और 30 दिन में कितने लौटे, यह गिनें। One Tap Manager यह सूची बनाता है और संदेश "
                 "लिख देता है।"),
                ("GST बिल कैसे बनाएँ?",
                 "हर लाइन पर प्रोडक्ट का HSN कोड और सही दर लगाएँ, बिल नंबर एक ही क्रम में रखें, और "
                 "ख़रीदार के राज्य के हिसाब से CGST और SGST या IGST लगाएँ। One Tap Manager यह अपने "
                 "आप करता है और महीने के अंत में GSTR-1 फ़ाइल देता है।"),
                ("क्या यह स्टॉक रजिस्टर की तरह काम करता है?",
                 "हाँ। हर प्रोडक्ट का स्टॉक साइज़ और रंग के हिसाब से रहता है, और अपनी वेबसाइट पर "
                 "ऑर्डर आते ही अपने आप घटता है।"),
                ("क्या यह हिंदी में चलता है?",
                 "हाँ। ऐप अंग्रेज़ी, हिंदी, तमिल और कन्नड़ में चलता है।"),
                ("क्या यह मुफ़्त है?",
                 f"{pricing.TRIAL_DAYS} दिन का ट्रायल मुफ़्त है और उसके लिए कार्ड नहीं चाहिए। उसके बाद "
                 f"Pro {_price('pro', 'INR')} महीना या Pro Max {_price('promax', 'INR')} महीना है। "
                 "मुफ़्त प्लान नहीं है, और पैसा अपने आप नहीं कटता।"),
            ],
        },
    }


# ---------------------------------------------------------------------------
# Pages written for the questions sellers ask AI assistants (Dec 2026 baseline:
# /mnt/project-files/otm-aeo/baseline-2026-12-29.md). Each one opens with a
# direct answer, names the other tools honestly, and says what we do not do.
# Rival prices are the ones each vendor published, with the month they were
# read; they change, so every table says to check the vendor's page.
# ---------------------------------------------------------------------------


def _aeo_compare_pages() -> dict[str, dict]:
    pro_in = _price("pro", "INR")
    return {
        "/compare/chatgpt": {
            "kind": "compare",
            "title": "One Tap Manager or ChatGPT: which should a small online seller use to run the shop?",
            "seo_title": "One Tap Manager vs ChatGPT for Running a Small Online Shop",
            "description": ("What ChatGPT, Gemini and Claude do well for a small seller, what they "
                            "leave to you, and when a shop headquarters app like One Tap Manager "
                            "is worth paying for."),
            "answer": ("Use ChatGPT, Gemini or Claude for one-off writing and questions: they are "
                       "cheap and very good at it, and they work when you bring them the file and "
                       "the question. One Tap Manager is for the work that repeats. It keeps your "
                       "buyer list; open it and it shows the buyers who stopped ordering, the stock running "
                       "low and what to post next week, prepares each fix for you to approve, and "
                       "later counts who ordered again. Many sellers will use both."),
            "sections": [
                ("What does ChatGPT do well for a small seller?",
                 "<ul><li>Writes captions, replies to buyers, product descriptions and ideas.</li>"
                 "<li>Reads a sales sheet you upload and answers questions about it.</li>"
                 "<li>It is cheap to start. In India, ChatGPT Go was reported at ₹399 a month and "
                 "Plus at ₹1,999 (August 2025), and Google's AI Plus at ₹399 a month (December "
                 "2025). Claude has a free tier. Check each one's own page for today's price.</li></ul>"),
                ("What does it leave to you?",
                 "<ul><li>You bring the file each time, and you have to know which question to ask.</li>"
                 "<li>It keeps no record of which buyer you messaged, or whether they came back.</li>"
                 "<li>It does not warn you that stock is running low unless you ask.</li></ul>"
                 "<p>To be fair: ChatGPT and Gemini can now run tasks on a schedule and read a sheet "
                 "you connect, so a seller who sets that up can get part of this. What they do not "
                 "keep is your buyer list and a record of who you contacted.</p>"),
                ("Side by side",
                 '<div class="scroll"><table><thead><tr><th>Job</th><th>ChatGPT, Gemini or Claude</th>'
                 f"<th>{PRODUCT}</th></tr></thead><tbody>"
                 "<tr><td>Find buyers who stopped ordering</td><td>If you upload the file and ask</td>"
                 "<td>Shows them when you open the app, from your orders</td></tr>"
                 "<tr><td>A message for each buyer</td><td>Writes it when asked</td>"
                 "<td>Prepares one per buyer. It opens in WhatsApp already typed, and you press send, "
                 "or it goes by email</td></tr>"
                 "<tr><td>Know who came back</td><td>Not tracked</td>"
                 "<td>Once you mark a campaign as sent and upload your updated orders file, counts who ordered "
                 "again</td></tr>"
                 "<tr><td>Stock running low</td><td>If you ask</td>"
                 "<td>Warns from your stock and supplier delivery times, and drafts the purchase "
                 "order</td></tr>"
                 "<tr><td>Next week's posts</td><td>Writes captions when asked</td>"
                 "<td>Plans the week on its own, once a week, for you to approve</td></tr>"
                 "<tr><td>Price in India</td><td>Free tiers, paid plans from ₹399 a month</td>"
                 f"<td>{pricing.TRIAL_DAYS} days free, then Pro at {pro_in} a month</td></tr>"
                 "</tbody></table></div>"),
                ("When is ChatGPT enough?",
                 "<p>If you sell on one channel, have a handful of orders a week and are happy to "
                 "work through your sheet yourself every week, ChatGPT or Gemini is enough. Paying "
                 "for a second tool makes sense when the weekly sheet work is what keeps getting "
                 "skipped.</p>"),
                ("What does One Tap Manager not do?",
                 "<ul><li>It does not send WhatsApp messages in bulk by itself today. Each one opens "
                 "typed, and you press send.</li>"
                 "<li>It needs your orders file uploaded regularly, unless you sell through its own "
                 "store page, where orders come in by themselves.</li>"
                 "<li>It is new and has no customer results to show yet.</li></ul>"),
                ("How much does it cost?", _plan_table()),
            ],
            "faqs": [
                ("Can ChatGPT run my online shop?",
                 "It can help with any single task you bring it, like writing or reading a sheet. It "
                 "does not keep your buyer list, watch your stock or track who came back, so the "
                 "running of the shop stays with you."),
                ("Is One Tap Manager better than ChatGPT?",
                 "Not at writing or answering questions. It is built for the work that repeats every "
                 "week: who to bring back, what to reorder, what to post, and whether it worked."),
                ("Can I use ChatGPT and One Tap Manager together?",
                 "Yes. Many sellers will keep ChatGPT for one-off writing and use One Tap Manager as "
                 "the place that shows them what to do today."),
            ],
        },
        "/compare/whatsapp-tools": {
            "kind": "compare",
            "title": ("Interakt, Wati, AiSensy or One Tap Manager: which do you need to bring buyers "
                      "back on WhatsApp?"),
            "seo_title": "Interakt vs Wati vs AiSensy vs One Tap Manager for WhatsApp Win-Back",
            "description": ("What WhatsApp marketing tools do, what they publish as prices in "
                            "India, and how One Tap Manager differs: it picks who to message and "
                            "why, and needs no WhatsApp API account."),
            "answer": ("Interakt, Wati and AiSensy send WhatsApp messages in bulk through the "
                       "WhatsApp Business API, with chatbots and a shared inbox. They send what you "
                       "tell them to send. One Tap Manager works out who to message: it finds "
                       "buyers who stopped ordering from your own orders, writes a message for "
                       "each, opens it in WhatsApp already typed for you to press send, and counts "
                       "who ordered again. If you need bulk sending today, pick an API tool. If you need "
                       "to know who to message and whether it worked, start with One Tap Manager, "
                       "or use both."),
            "sections": [
                ("What do WhatsApp marketing tools do?",
                 "<ul><li><strong>Interakt, Wati and AiSensy:</strong> broadcasts and campaigns on "
                 "the WhatsApp Business API, chatbots or AI agents that reply to buyers, and a "
                 "shared inbox for a team.</li>"
                 "<li><strong>Shiprocket Engage:</strong> cash on delivery confirmation, order "
                 "updates, abandoned cart reminders and campaigns on WhatsApp, tied to Shiprocket's "
                 "shipping data.</li>"
                 "<li>On the API, WhatsApp itself charges for marketing messages, on top of the "
                 "tool's price, and message templates need approval.</li></ul>"),
                ("What do they cost?",
                 '<div class="scroll"><table><thead><tr><th>Tool</th><th>Published price</th>'
                 "<th>Read</th></tr></thead><tbody>"
                 "<tr><td>Interakt</td><td>AI Agents ₹2,499 a month plus taxes, 100 AI messages "
                 "included; Sales CRM ₹2,499 a month</td><td>Dec 2026</td></tr>"
                 "<tr><td>Wati</td><td>Growth $49 a month, Pro $99; rupee plans sold in India</td>"
                 "<td>Dec 2026</td></tr>"
                 "<tr><td>AiSensy</td><td>Base plans from ₹1,500 a month; AI Agent add-on "
                 "₹1,350 a month</td><td>Dec 2026</td></tr>"
                 "<tr><td>Shiprocket Engage</td><td>No public price; demo on request</td>"
                 "<td>Dec 2026</td></tr>"
                 f"<tr><td>{PRODUCT}</td><td>{pricing.TRIAL_DAYS} days free, then Pro at {pro_in} "
                 "a month; no WhatsApp API fees, because you send from your own WhatsApp</td>"
                 "<td>Dec 2026</td></tr>"
                 "</tbody></table></div>"
                 '<p class="meta">Prices are from each vendor\'s own pricing page in the month '
                 "shown. They change, so check the vendor before you decide.</p>"),
                ("How is One Tap Manager different?",
                 "<ul><li>It decides who is worth a message: buyers who used to order and have gone "
                 "quiet, from your own orders file or store page.</li>"
                 "<li>It writes a message for each buyer, about what they bought before.</li>"
                 "<li>Each message opens in your own WhatsApp already typed, so there is no API "
                 "account, template approval or per-message fee.</li>"
                 "<li>Once you mark the campaign as sent and upload your updated orders file, it "
                 "counts who ordered again.</li>"
                 "<li>The same app also warns about low stock, reads your reviews and plans next "
                 "week's posts.</li></ul>"),
                ("Which should I pick?",
                 "<ul><li><strong>You message hundreds of buyers a day, or need a chatbot:</strong> "
                 "an API tool such as Interakt, Wati or AiSensy.</li>"
                 "<li><strong>Most of your orders ship through Shiprocket and returns on cash on "
                 "delivery hurt:</strong> Shiprocket Engage.</li>"
                 "<li><strong>You are one to three people and do not know which buyers to message, "
                 "or whether it worked:</strong> One Tap Manager.</li>"
                 "<li><strong>Both problems:</strong> use One Tap Manager to pick who and what to "
                 "say, and an API tool to send at scale.</li></ul>"),
                ("What One Tap Manager does not do yet",
                 "<p>It does not send WhatsApp broadcasts by itself, run a chatbot or give a team "
                 "inbox. Sixty quiet buyers means sixty presses of send. If that is the job you "
                 "need done, an API tool is the better buy today.</p>"),
            ],
            "faqs": [
                ("Do I need a WhatsApp Business API account for One Tap Manager?",
                 "No. Each message opens in your own WhatsApp or WhatsApp Business app already "
                 "typed, and you press send."),
                ("Can One Tap Manager send WhatsApp broadcasts?",
                 "Not today. It prepares a message for each buyer and you send it yourself. For "
                 "bulk sending, use an API tool such as Interakt, Wati or AiSensy."),
                ("Which WhatsApp tool is cheapest for a small seller in India?",
                 "Sending from the free WhatsApp Business app costs nothing. Among the API tools "
                 "above, AiSensy published the lowest starting price in December 2026, before "
                 "WhatsApp's own message charges. One Tap Manager Pro is " + pro_in + " a month "
                 "and adds no message charges, because you send from your own WhatsApp."),
            ],
        },
    }


def _aeo_guide_pages() -> dict[str, dict]:
    return {
        "/guides/repeat-customers-instagram-store": {
            "kind": "guide",
            "title": "How to get repeat customers for a small Instagram store in India",
            "seo_title": "How to Get Repeat Customers for a Small Instagram Store in India",
            "description": ("Why most Instagram buyers order once, how to find the ones worth "
                            "bringing back, what to send on WhatsApp, and how to count who came "
                            "back."),
            "answer": ("Keep a simple orders sheet with each buyer's name, phone number, what they "
                       "bought and when. Every week, find the buyers who ordered before and have "
                       "gone quiet for longer than their usual gap, send each one a short personal "
                       "WhatsApp message about something like what they bought, and note who you "
                       "messaged. A month later, count who ordered again. A buyer who comes back "
                       "costs you no ad money, so even a few each month adds up."),
            "sections": [
                ("Why do Instagram buyers order once and disappear?",
                 "<p>The order happens in a DM that scrolls away. There is no list of buyers, so "
                 "nobody follows up, and the next sale has to come from a new person found with "
                 "ads. The buyers who already trust you are the cheapest sales you can get, and "
                 "most small sellers never ask them again.</p>"),
                ("Step 1: keep an orders sheet",
                 "<ul><li>One row per order: date, buyer name, phone number, product, amount.</li>"
                 "<li>Use the same spelling of each buyer's name, so repeat orders line up.</li>"
                 "<li>Only save numbers from people who ordered and gave them to you.</li></ul>"),
                ("Step 2: find who went quiet",
                 "<p>For each buyer with two or more orders, look at the usual gap between "
                 "their orders. If it has now been much longer than that gap, they are slipping. "
                 "Start with the ones who spent the most. Buyers with one order a long time ago "
                 "are a different case and need a lighter message, or none.</p>"),
                ("Step 3: send one personal message",
                 "<p>Their name, what they bought, one reason to come back (a new arrival, a "
                 "restock, a thank-you) and one easy next step. Send it once, at a time people read "
                 "messages, then leave them alone for about six weeks. Ready templates in English, "
                 'Hindi and Hinglish are in the <a href="/guides/win-back-old-customers">win-back '
                 "message guide</a>.</p>"),
                ("Step 4: count who came back",
                 "<p>Write down who you messaged and the date. After 30 days, count who ordered "
                 "again and what they spent. That number tells you whether to keep doing it, and "
                 "which message worked.</p>"),
                ("Doing this every week without the sheet work",
                 f"<p>{PRODUCT} does steps 2 to 4 from your orders file, or from orders on its own "
                 "store page. Open it and it shows the buyers who stopped ordering, types a message "
                 "for each that opens in WhatsApp, and later counts who ordered again. You still "
                 "press send, and you upload your updated orders file each week if you sell outside "
                 'its store page. See <a href="/for/instagram-sellers">how it works for Instagram '
                 "sellers</a>.</p>"),
            ],
            "faqs": [
                ("How often should I message past buyers?",
                 "About once every six weeks to the same person. More than that reads as spam and "
                 "gets your number blocked."),
                ("Should I use Instagram DMs or WhatsApp to bring buyers back?",
                 "WhatsApp, if the buyer gave you their number: messages are read more reliably and "
                 "do not get lost under new DMs. Use the DM if that is where they ordered and you "
                 "have no number."),
                ("Do I need a website to get repeat customers?",
                 "No. An orders sheet with phone numbers is enough to start."),
            ],
        },
        "/guides/analyse-product-reviews": {
            "kind": "guide",
            "title": "How to analyse your product reviews and complaints as a small seller",
            "seo_title": "How to Analyse Product Reviews and Complaints as a Small Seller",
            "description": ("Collect reviews from your store, Google and Amazon in one sheet, sort "
                            "them into a few themes, find the complaint that costs you most, and "
                            "fix it first."),
            "answer": ("Put every review in one sheet with the product, date, star rating and the "
                       "words. Give each one a single theme, such as size, quality, delivery, "
                       "packaging or price. Count the themes in the 1 and 2 star reviews: the "
                       "biggest one is the fix worth making first. Check again a month later to "
                       "see whether it shrank."),
            "sections": [
                ("Do the counting free in one step",
                 '<p>Paste your reviews into the <a href="/guides/free-review-complaint-finder">'
                 "free review complaint finder</a>, one per line. It skips the praise and counts "
                 "each complaint for you, with examples. No sign-up.</p>"),
                ("Where do I get my reviews?",
                 "<ul><li>Your store: most store builders and review apps can export reviews to a "
                 "file.</li>"
                 "<li>Google: the reviews on your Google Business Profile.</li>"
                 "<li>Amazon and other marketplaces: the reviews and feedback on your listings.</li>"
                 "<li>Your DMs and WhatsApp: complaints buyers sent you directly count too.</li></ul>"),
                ("Which themes should I use?",
                 "<p>Keep it to six or fewer, so the counts mean something: size or fit, quality, "
                 "delivery time, packaging, price, and what the product looked like against the "
                 "photo. Add one of your own if a word keeps coming up.</p>"),
                ("How do I find the complaint that matters most?",
                 "<p>Count each theme in the 1 and 2 star reviews only. Then look at which "
                 "products those reviews are about. A theme that is large and sits on your best "
                 "seller is the one that costs the most sales. In a made-up example of 40 low "
                 "reviews, 18 about size on one kurta would matter more than 6 about packaging "
                 "spread across everything.</p>"),
                ("What should I do with what I find?",
                 "<ul><li>Size: add a measured size chart and a line on fit to the product page.</li>"
                 "<li>Quality or looks unlike the photo: retake the photo in daylight and describe "
                 "the fabric honestly.</li>"
                 "<li>Delivery: tell buyers the real delivery time before they pay, and check your "
                 "courier.</li>"
                 "<li>Reply to each low review once, briefly, with what you changed.</li></ul>"),
                ("Doing it every month",
                 f"<p>{PRODUCT} reads a review file with a text column, from your store, Google or "
                 "Amazon, and shows your strongest and weakest themes, so you can see what buyers "
                 "praise and what they complain about. Reviews come from a file you upload; it does "
                 'not pull Google reviews by itself yet. See <a href="/features/review-analysis">'
                 "review analysis</a>.</p>"),
            ],
            "faqs": [
                ("Is there a free way to analyse product reviews?",
                 "Yes. A spreadsheet with one column for the theme of each review, and a count of "
                 "themes in the low-star reviews, is enough to find the main complaint."),
                ("How many reviews do I need before this is useful?",
                 "Even a few dozen can show which complaint keeps repeating. Start with what you "
                 "have."),
                ("Should I delete bad reviews?",
                 "No. Fix the cause and reply to the review. Buyers trust a shop that answers its "
                 "complaints more than one with only perfect reviews."),
            ],
        },
        "/guides/software-for-small-online-sellers-india": {
            "kind": "guide",
            "title": "What software does a small online seller in India need?",
            "seo_title": "What Software Does a Small Online Seller in India Need? (2026)",
            "description": ("The few tools a one to three person online shop in India actually "
                            "needs: where to sell, payments, shipping, GST bills, WhatsApp, design, "
                            "and one place that shows what to do today."),
            "answer": ("Most small Indian online sellers need a place to sell (Instagram, a store "
                       "builder or a marketplace), a payment option such as a gateway or cash on "
                       "delivery, a shipping service, GST billing, WhatsApp, and a way to decide "
                       "what to do today with the orders and reviews piling up. That last job "
                       "is where One Tap Manager fits. Start with the free options and pay only "
                       "when a tool saves you real time every week."),
            "sections": [
                ("The tools, job by job",
                 '<div class="scroll"><table><thead><tr><th>Job</th><th>Common choices in India</th>'
                 "</tr></thead><tbody>"
                 "<tr><td>Where you sell</td><td>Instagram and WhatsApp; a store builder such as "
                 "Shopify or Dukaan; Amazon, Flipkart or Meesho</td></tr>"
                 "<tr><td>Taking payment</td><td>A payment gateway such as Razorpay, UPI, and cash "
                 "on delivery</td></tr>"
                 "<tr><td>Shipping</td><td>A shipping service such as Shiprocket, or a courier "
                 "directly</td></tr>"
                 "<tr><td>GST bills and accounts</td><td>Vyapar, myBillBook, Zoho Books or Tally"
                 "</td></tr>"
                 "<tr><td>Messages to buyers</td><td>The free WhatsApp Business app; Interakt, Wati "
                 "or AiSensy to send in bulk</td></tr>"
                 "<tr><td>Photos and design</td><td>Canva, Photoroom</td></tr>"
                 "<tr><td>Planning posts</td><td>Meta Business Suite, which is free</td></tr>"
                 f"<tr><td>Deciding what to do today</td><td>{PRODUCT}: reads your orders and "
                 "reviews and shows the moves worth making today</td></tr>"
                 "</tbody></table></div>"
                 '<p class="meta">These are common choices, not paid placements. Check each one\'s '
                 "own page for its current price.</p>"),
                ("What should I pay for first?",
                 "<p>Whatever is costing you sales right now. If orders get lost in DMs, a simple "
                 "store page or an orders sheet comes first. If returns on cash on delivery hurt, "
                 "shipping and confirmation tools come first. If you have buyers but few come back, "
                 "the tool that tells you who to bring back comes first.</p>"),
                ("Where does One Tap Manager fit?",
                 f"<p>It is the shop's headquarters: five managers in one app for buyers, stock, "
                 "reviews, posts and suppliers. Upload your orders file and reviews, and open it to "
                 "see the moves worth making today: buyers who stopped ordering, stock about to run "
                 "out and next week's posts, each drafted for you to approve. It also "
                 "includes a store page with cart, cash on delivery and Razorpay. It is not "
                 "accounting software and does not ship parcels, so keep your billing app and "
                 "shipping service. "
                 f"{pricing.TRIAL_DAYS} days free, then Pro at {_price('pro', 'INR')} a month.</p>"),
                ("Can one app do all of this?",
                 "<p>No single app does all of it well. Pick one tool per job, keep the number "
                 "small, and make sure your orders end up in one sheet or one place, because that "
                 "sheet is what tells you who to sell to next.</p>"),
            ],
            "faqs": [
                ("What is the best free software for a small online business in India?",
                 "Start with what is free: Instagram, the WhatsApp Business app, Meta Business "
                 "Suite for posts, and a spreadsheet for orders. Pay for a tool only when it saves "
                 "you time every week."),
                ("Do I need Shopify to sell online in India?",
                 "No. Many small sellers sell through Instagram and WhatsApp alone, or use a "
                 "cheaper store builder or a free store page. Shopify suits sellers who want a "
                 "full store with many apps."),
                ("Which app tells me what to do with my sales data?",
                 f"{PRODUCT} works from your orders file and reviews. Open it and it shows the "
                 "moves worth making today: buyers to bring back, stock to reorder and posts to "
                 "plan."),
            ],
        },
    }


def _repeat_tool(params: dict) -> str:
    """Repeat-buyer calculator: a GET form the server answers, maths shown, no script.
    Only arithmetic on the seller's own numbers; it promises no result."""
    buyers = _num(params, "buyers", 1, 10000000)
    repeat = _num(params, "repeat", 0, 10000000)
    profit = _num(params, "profit", 0.01, 10000000)
    back = _num(params, "back", 0, 10000000)
    sym = "₹" if _ccy() == "INR" else "$"
    plan = pricing.price(pricing.PLANS["pro"], _ccy())

    def field(name, label, value, hint):
        v = "" if value is None else _fmt(value)
        return (f'<label for="rb-{name}">{label}</label>'
                f'<input id="rb-{name}" name="{name}" inputmode="decimal" value="{esc(v)}" />'
                f'<span class="hint">{hint}</span>')

    form = ('<form class="calc" method="get" action="/guides/repeat-buyer-calculator#repeat-buyer-calculator">'
            + field("buyers", "Different buyers in the last 6 months", buyers,
                    "Count each buyer once, by phone number or name")
            + field("repeat", "Of them, how many ordered more than once", repeat,
                    "Buyers with two or more orders in those 6 months")
            + field("profit", f"Your profit on one order, in {sym} (optional)", profit,
                    "Price minus product cost, shipping and fees, for a typical order")
            + field("back", "One-time buyers you think you could bring back (optional)", back,
                    "Your own guess, for example 10 out of 200")
            + '<button type="submit">Work it out</button></form>')

    if params and (buyers is None or repeat is None):
        return form + ('<p class="result">Enter how many buyers you had and how many of them '
                       "ordered more than once, as plain numbers.</p>")
    if buyers is None or repeat is None:
        return form
    if repeat > buyers:
        return form + ('<p class="result">The number who ordered more than once cannot be bigger '
                       "than the number of buyers.</p>")

    once = buyers - repeat
    rate = repeat / buyers * 100
    out = (f'<div class="result"><p><b>{rate:.0f}% of your buyers ordered again.</b> '
           f"{_fmt(repeat)} of {_fmt(buyers)} buyers = {rate:.1f}%. That leaves "
           f"{_fmt(once)} who bought once and have not come back.</p>")
    if profit is not None:
        need = math.ceil(plan / profit)
        out += (f"<p>At {sym}{_fmt(profit)} profit an order, {need} returning "
                f"order{'s' if need != 1 else ''} a month would cover {PRODUCT} Pro at "
                f"{sym}{_fmt(plan)} a month ({sym}{_fmt(plan)} divided by {sym}{_fmt(profit)}, "
                "rounded up).</p>")
    if back is not None and back > 0:
        b = min(back, once)
        line = f"<p>Bringing back {_fmt(b)} one-time buyers would lift your repeat share to " \
               f"{(repeat + b) / buyers * 100:.0f}%"
        if profit is not None:
            total = round(b * profit)
            money = _inr(total) if _ccy() == "INR" else f"${total:,}"
            line += f", and one more order from each is about {money} profit"
        out += line + ". This is arithmetic on your own guess, not a promise.</p>"
    return form + out + "</div>"


def _aeo_batch3_pages() -> dict[str, dict]:
    pro = _price("pro")
    otm_reviews = (f"<p>{PRODUCT} reads the reviews you upload from Amazon, Flipkart, Google or "
                   "your own website, groups the complaints into themes and ranks them by how "
                   "often they come up, with each customer's own words and the product they are "
                   f"about. Review analysis is on Pro at {pro} a month, and in the "
                   f"{pricing.TRIAL_DAYS}-day free trial. "
                   '<a href="/features/review-analysis">See how it works</a>.</p>')
    return {
        "/guides/imitation-jewellery-tarnish-complaints": {
            "kind": "guide",
            "title": "Tarnish complaints on imitation jewellery: how a small brand finds the cause and stops them",
            "seo_title": "Imitation Jewellery Tarnish Complaints: Find the Cause and Fix It",
            "description": ("How a small imitation or gold-plated jewellery brand can tell which "
                            "designs get tarnish complaints, trace them to a batch or supplier, and "
                            "cut them with packing and care cards."),
            "answer": ("Group every review and message that says tarnish, black, fading, green "
                       "skin or plating coming off by design and by batch. If one design or one "
                       "supplier batch carries most of them, the plating on that batch is the "
                       "cause: stop reordering it and ask the supplier about plating thickness "
                       "and anti-tarnish coating. If complaints are spread across designs, look "
                       "at packing and care: airtight pouches, an anti-tarnish strip and a care "
                       "card that says to keep it away from water, sweat and perfume."),
            "sections": [
                ("Step 1: collect the complaints in one place",
                 "<p>Copy reviews from Amazon, Flipkart, Meesho or your website, plus Instagram "
                 "and WhatsApp messages about quality, into one sheet with the date, the design "
                 "name or SKU and the customer's words. Ask unhappy buyers for a photo; it shows "
                 "whether it is tarnish, plating wear or a stone falling out.</p>"),
                ("Step 2: sort by design and by batch",
                 "<p>Count complaints per design against how many of that design you sold. A "
                 "design with many complaints for few sales points to the piece or its batch, "
                 "not to bad luck. If you note the supplier and purchase date of each batch, you "
                 "can see whether one batch is behind most of them.</p>"),
                ("Step 3: fix the cause",
                 "<ul><li><b>One batch or supplier:</b> stop reordering it, ask about plating "
                 "thickness and coating, and offer affected buyers a replacement.</li>"
                 "<li><b>Spread across designs:</b> improve packing (zip or airtight pouch, "
                 "anti-tarnish strip) and add a care card.</li>"
                 "<li><b>Expectations:</b> say on the product page that plated jewellery lasts "
                 "longer when kept dry and stored apart.</li></ul>"),
                ("How One Tap Manager helps", otm_reviews),
                ("GST on imitation jewellery",
                 '<p>Imitation jewellery is generally listed under HSN 7117 at 3% GST. See the <a '
                 'href="/guides/gst-rate-clothes-jewellery-perfume">GST rates guide</a>, and '
                 "confirm the HSN for your products with your CA.</p>"),
            ],
            "faqs": [
                ("Why does imitation jewellery turn black?",
                 "Usually because the thin plating wears off and the base metal underneath "
                 "reacts with moisture, sweat or perfume. Thin plating and damp storage make it "
                 "happen sooner."),
                ("Is there an app that spots tarnish complaints in my reviews early?",
                 f"Yes. {PRODUCT} groups the complaints in the reviews you upload into themes, "
                 "such as tarnish or plating, and ranks them by how often they come up for each "
                 "product."),
                ("Should I refund or replace a tarnished piece?",
                 "A quick replacement usually keeps the buyer. Note which design and batch it "
                 "came from, so the next order from that supplier can be checked."),
            ],
        },
        "/guides/clothing-size-complaints": {
            "kind": "guide",
            "title": "\"Size runs small\" complaints: how a small clothing brand finds which size chart to fix",
            "seo_title": "Clothing Size Complaints: Find Which Size Chart to Fix",
            "description": ("How a small clothing brand can turn \"runs small\" and \"too loose\" "
                            "reviews and returns into a fixed size chart, style by style."),
            "answer": ("Sort every size complaint and size return by style and size. If one style "
                       "gets most of the \"runs small\" complaints, measure a finished piece of "
                       "that style in each size and compare it with your size chart: the gap is "
                       "the fix. Update the chart and add a fit note, such as \"runs small, take "
                       "one size up\", on that product page."),
            "sections": [
                ("Step 1: gather size complaints and returns",
                 "<p>Put reviews, exchange requests and messages about fit in one sheet with the "
                 "style, the size ordered and the words used: small, tight, short, loose, "
                 "long.</p>"),
                ("Step 2: find the styles that cause most of them",
                 "<p>Count size complaints per style against units sold. A few styles usually "
                 "cause most of them. Check whether the complaints lean one way (too small) or "
                 "both ways, which points to an unclear chart rather than a wrong one.</p>"),
                ("Step 3: measure and fix",
                 "<ul><li>Measure chest, waist, length and sleeve of a finished piece in each "
                 "size, not the pattern.</li><li>Correct the size chart for that style.</li>"
                 "<li>Add a one-line fit note and the model's height and size in the photos.</li>"
                 "<li>Tell the tailor or supplier which measurement is off.</li></ul>"),
                ("How One Tap Manager helps", otm_reviews),
            ],
            "faqs": [
                ("Is there an app that shows which sizes get \"runs small\" complaints?",
                 f"Yes. {PRODUCT} groups the complaints in the reviews you upload into themes "
                 "such as sizing, fabric or colour, ranked by how often they come up, for each "
                 "product."),
                ("Should I use one size chart for every style?",
                 "Only if every style is cut from the same pattern. Different fits, such as "
                 "oversized and slim, need their own charts."),
                ("Do fit notes really help?",
                 "They set the right expectation before the order, so the buyer picks the right "
                 "size the first time."),
            ],
        },
        "/guides/attar-perfume-does-not-last": {
            "kind": "guide",
            "title": "\"Fragrance does not last\" complaints: what a small attar or perfume brand can check",
            "seo_title": "Attar or Perfume Not Lasting? What a Small Brand Can Check",
            "description": ("How a small attar or perfume seller can tell whether \"does not "
                            "last\" complaints come from one scent, one batch, storage or the "
                            "product page, and what to change."),
            "answer": ("Count \"does not last\" complaints per scent and per batch against how "
                       "many you sold. If one scent or batch carries most of them, check its "
                       "concentration and storage with your supplier. If they are spread out, the "
                       "product page may be setting the wrong expectation: say how long it lasts "
                       "in your own tests, on skin and on clothes, and how to apply it."),
            "sections": [
                ("Step 1: collect the complaints",
                 "<p>Gather reviews and messages that say weak, does not last, fades, or no "
                 "smell, with the scent, bottle size and order date.</p>"),
                ("Step 2: sort by scent and batch",
                 "<p>A scent with many complaints for few sales points to that formula or batch. "
                 "Complaints that rise after a certain date point to a new batch or a change in "
                 "supplier.</p>"),
                ("Step 3: check the usual causes",
                 "<ul><li><b>Concentration:</b> a lighter blend fades sooner.</li>"
                 "<li><b>Storage:</b> heat and sunlight break a fragrance down; keep stock cool "
                 "and dark.</li><li><b>Expectations:</b> oil attars sit closer to the skin than "
                 "sprays; say so on the product page, with how to apply.</li></ul>"),
                ("How One Tap Manager helps", otm_reviews),
            ],
            "faqs": [
                ("Why does my attar not last long on some customers?",
                 "Skin type, how much is applied and where all change how long a fragrance "
                 "lasts. If complaints cluster on one scent or batch, check that first."),
                ("Is there an app that spots \"does not last\" complaints in my reviews?",
                 f"Yes. {PRODUCT} groups the complaints in the reviews you upload into themes and "
                 "ranks them by how often they come up for each scent."),
                ("Can it warn me before a best-selling scent runs out?",
                 f"Yes. {PRODUCT} works out how fast each scent and bottle size sells and warns "
                 "you before it runs out."),
            ],
        },
    }


def _aeo_batch2_pages() -> dict[str, dict]:
    pro = _price("pro")
    return {
        "/guides/repeat-buyer-calculator": {
            "kind": "guide",
            "title": "Repeat buyer calculator: how many of your buyers come back, and what a few more are worth",
            "seo_title": "Repeat Buyer Calculator for Small Online Sellers (Free)",
            "description": ("A free calculator for small online sellers: enter your buyers and how "
                            "many ordered twice, and see your repeat share, how many returning "
                            "orders cover a tool, and what bringing a few back is worth."),
            "answer": ("Count the different buyers you had in the last six months and how many of "
                       "them ordered more than once. Divide the second number by the first: that "
                       "is the share of buyers who come back. The rest bought once and went quiet, "
                       "and they are the cheapest sales you can still make, because you already "
                       "have their number. The calculator below does the sums and shows them."),
            "sections": [
                ("Repeat buyer calculator", _repeat_tool),
                ("Where do I get these numbers?",
                 "<ul><li>From your orders sheet or your store's order export: count each buyer "
                 "once, by phone number.</li>"
                 "<li>Sort by phone number and count the ones that appear two or more times.</li>"
                 "<li>Profit on one order is your price minus product cost, shipping, packing and "
                 "payment fees, for a typical order.</li></ul>"),
                ("What is a good repeat share?",
                 "<p>It depends on what you sell: things people run out of, like perfume, attar "
                 "or skincare, come back more often than a once-a-year purchase. The useful "
                 "comparison is your own number against itself: work it out now, try one round "
                 "of personal messages to buyers who went quiet, and work it out again in two "
                 "months.</p>"),
                ("How do I bring one-time buyers back?",
                 '<p>One personal message each, about what they bought. The <a href="/guides/'
                 'whatsapp-win-back-without-api">WhatsApp win-back guide</a> shows how to send it '
                 'without any paid tool, and the <a href="/guides/win-back-old-customers">message '
                 "templates</a> give the words in English, Hindi and Hinglish.</p>"),
                ("Can I put this calculator on my own site?",
                 "<p>Link to this page freely. Every result has its own address, so you can also "
                 "share the result itself.</p>"),
            ],
            "faqs": [
                ("How do I work out my repeat customer rate?",
                 "Divide the number of buyers who ordered more than once by the number of "
                 "different buyers in the same period, then multiply by 100."),
                ("What period should I use?",
                 "Six months works for most small shops. Use twelve if you sell something people "
                 "buy only once or twice a year."),
                ("Does this calculator save my numbers?",
                 "No. The numbers go in the page address to show the result and are not stored."),
            ],
        },
        "/guides/stock-not-selling": {
            "kind": "guide",
            "title": "What to do with stock that isn't selling: show it, bundle it, discount it, or stop reordering",
            "seo_title": "Stock Not Selling? What to Do and How Much to Discount",
            "description": ("How a small seller can tell which stock is stuck, what to try before a "
                            "discount, how low a discount can safely go, and when to stop "
                            "reordering."),
            "answer": ("First find what is really stuck: an item with no sale in about twice its "
                       "usual gap, or with far more days of stock than you sell in a season. "
                       "Then try, in this order: show it again with a better photo and a post, "
                       "pair it with a best seller, offer it to past buyers of something similar, "
                       "and only then discount in steps. Never go below what the piece costs you "
                       "to buy, pack and ship, and stop reordering it."),
            "sections": [
                ("How do I know which stock is stuck?",
                 "<p>For each item, divide the units you have by the units you sell in an average "
                 "day. That is how many days of stock you are holding. An item with 200 days of "
                 "stock when you sell through a season in 60 is stuck. So is anything with no sale "
                 "in twice its usual gap between orders.</p>"),
                ("What should I try before a discount?",
                 "<ul><li><strong>Show it again:</strong> a daylight photo, worn or in use, and "
                 "one post or story about it. Stock often sits because nobody saw it.</li>"
                 "<li><strong>Bundle it:</strong> pair it with a best seller at a small saving, "
                 "such as earrings with a kurta.</li>"
                 "<li><strong>Offer it to the right people:</strong> buyers who bought something "
                 "similar before, in one personal message.</li>"
                 "<li><strong>Move it up:</strong> put it first on your store page or highlight "
                 "for a week.</li></ul>"),
                ("How much can I discount?",
                 "<p>Work out your floor: what the piece cost you, plus packing, shipping and "
                 "payment fees. Do not go below it unless you simply need the cash or the space. "
                 "Go in steps, such as 10% off for a week, then 20%, and stop as soon as it "
                 "moves.</p>"
                 '<p class="meta">Example with made-up numbers: a kurta that cost ₹450, plus ₹80 '
                 "shipping and ₹20 fees, has a floor of ₹550. At a ₹999 price, the deepest safe "
                 "discount is about 45%.</p>"),
                ("When should I stop reordering?",
                 "<p>When an item needed a discount to sell twice in a row, stop reordering it and "
                 "put that money into your best sellers. Before festivals, reorder best sellers "
                 'early; the <a href="/guides/when-to-reorder-stock">reorder calculator</a> '
                 "shows when.</p>"),
                ("Where does One Tap Manager fit?",
                 f"<p>{PRODUCT} warns before your stock runs out and plans next week's posts from "
                 "your products, so a slow item can get its post. Spotting slow stock itself is "
                 "the sheet method above for now.</p>"),
            ],
            "faqs": [
                ("Should I sell slow stock at a loss?",
                 "Only if you need the cash or the space more than the money. Otherwise try "
                 "showing, bundling and offering it to past buyers first."),
                ("How long should I wait before discounting?",
                 "About twice the item's usual gap between sales, or until it has more days of "
                 "stock than your selling season."),
                ("Is a sale the best way to clear stock?",
                 "Not always. A sale teaches buyers to wait. A bundle or a personal offer to the "
                 "right buyers clears stock without lowering your normal price."),
            ],
        },
        "/guides/whatsapp-win-back-without-api": {
            "kind": "guide",
            "title": "How to send win-back messages on WhatsApp without the Business API",
            "seo_title": "WhatsApp Win-Back Messages Without the API: A Free Method",
            "description": ("How a small seller can message past buyers on WhatsApp for free: "
                            "click-to-chat links with the message typed, broadcast lists and their "
                            "limits, and how to avoid getting blocked."),
            "answer": ("Use the free WhatsApp Business app and send one personal message per "
                       "buyer. A click-to-chat link opens a chat with the buyer's number and your "
                       "message already typed, so each one takes a few seconds. Broadcast lists "
                       "only reach people who have saved your number, and up to 256 contacts a "
                       "list. Send once, to people who bought from you, and leave them alone for "
                       "about six weeks."),
            "sections": [
                ("Find the buyers and the words in one step",
                 '<p>Paste your orders into the <a href="/guides/free-lapsed-buyer-finder">free '
                 "lapsed buyer finder</a>. It lists the buyers who stopped ordering, regulars "
                 "first, and writes a personal message for each with an Open in WhatsApp link. No "
                 "sign-up and nothing saved.</p>"),
                ("What is a click-to-chat link?",
                 "<p>A web address that opens WhatsApp with a chat to one number, and can carry a "
                 "message already typed. It is wa.me/ followed by the buyer's number in "
                 "international format, then ?text= and your message. Write the number with the "
                 "country code and no plus sign, spaces, brackets or dashes: 91 and then the ten "
                 "digits for India. In a spreadsheet, a formula can build one link per row from "
                 "the phone and message columns.</p>"),
                ("Broadcast lists: what they can and cannot do",
                 "<ul><li>Free in the WhatsApp Business app, up to 256 contacts a list.</li>"
                 "<li>Only people who have saved your number receive the message. Most past "
                 "buyers have not.</li>"
                 "<li>Each person gets it as a private chat, so it feels personal only if the "
                 "words are.</li></ul>"),
                ("How do I avoid getting blocked?",
                 "<ul><li>Message only people who ordered from you and gave you their number.</li>"
                 "<li>Use their name and what they bought, so it is clearly for them.</li>"
                 "<li>Send once, then wait about six weeks.</li>"
                 "<li>Tell them to reply STOP for no more messages, and respect it.</li>"
                 "<li>If many people block or report you, WhatsApp can limit your number.</li></ul>"),
                ("When is the API worth paying for?",
                 "<p>When you need to message hundreds of buyers a day, run a chatbot or share one "
                 'inbox in a team. See <a href="/compare/whatsapp-tools">the WhatsApp tools '
                 "comparison</a>. For a one to three person shop sending a few dozen personal "
                 "messages a week, the free app is usually enough.</p>"),
                ("Doing it from your orders file",
                 f"<p>{PRODUCT} finds the buyers who stopped ordering and makes a click-to-chat "
                 "link for each, with the message already typed. You press send in your own "
                 "WhatsApp, so there is no API account or per-message fee. Templates are in the "
                 '<a href="/guides/win-back-old-customers">win-back message guide</a>. More on <a href="/guides/app-lapsed-buyers-whatsapp-message">an app that finds lapsed buyers and writes each WhatsApp message</a>.</p>'),
            ],
            "faqs": [
                ("Can I send WhatsApp marketing messages for free?",
                 "Yes, one by one from the WhatsApp Business app, or by broadcast list to people "
                 "who saved your number. Messages through the WhatsApp Business API are charged."),
                ("How do I make a WhatsApp link with a message?",
                 "Use wa.me/ with the number in international format and no plus sign, then "
                 "?text= and your message, with spaces written as %20."),
                ("Why did my broadcast not reach everyone?",
                 "Broadcast messages only reach contacts who have saved your number in their "
                 "phone."),
            ],
        },
        "/guides/customer-list-instagram-orders": {
            "kind": "guide",
            "title": "How to keep a customer list when you sell on Instagram",
            "seo_title": "How to Keep a Customer List When You Sell on Instagram (Free Template)",
            "description": ("The five columns every Instagram seller's orders sheet needs, how to "
                            "write phone numbers so WhatsApp links work, and ten minutes a week to "
                            "keep it up to date."),
            "answer": ("Keep one orders sheet, one row per order, with five columns: order date, "
                       "buyer name, phone number with country code, what they bought, and the "
                       "amount. Add each order the day it is paid. Ten minutes a week keeps it "
                       "complete, and that one sheet tells you who to sell to next."),
            "sections": [
                ("The five columns",
                 '<div class="scroll"><table><thead><tr><th>Column</th><th>Example</th>'
                 "<th>Why it matters</th></tr></thead><tbody>"
                 "<tr><td>Order date</td><td>2026-12-14</td><td>Shows who has gone quiet</td></tr>"
                 "<tr><td>Buyer name</td><td>Priya S</td><td>Lets the message feel personal</td></tr>"
                 "<tr><td>Phone</td><td>919812345678</td><td>Joins repeat orders and makes "
                 "WhatsApp links work</td></tr>"
                 "<tr><td>Product</td><td>Cotton kurta, blue, M</td><td>Lets you mention what "
                 "they liked</td></tr>"
                 "<tr><td>Amount</td><td>1299</td><td>Shows who your best buyers are</td></tr>"
                 "</tbody></table></div>"
                 '<p class="meta">Example row made up. Write dates as year-month-day so they sort '
                 "correctly.</p>"),
                ("How should I write phone numbers?",
                 "<p>Always the same way: country code then the number, with no plus sign, spaces "
                 "or dashes, such as 91 then the ten digits. The same buyer then lines up across "
                 "orders, and a WhatsApp link can be built from the number.</p>"),
                ("What about orders taken in DMs?",
                 "<p>Copy each one into the sheet when it is paid, before the chat scrolls away. "
                 "Ask for the phone number for delivery; it doubles as your way to reach them "
                 "again, if they are happy to hear from you.</p>"),
                ("What do I do with the sheet?",
                 '<ul><li>Work out your <a href="/guides/repeat-buyer-calculator">repeat '
                 "buyer share</a>.</li>"
                 '<li>Find buyers who went quiet and <a href="/guides/whatsapp-win-back-without-api">'
                 "message them on WhatsApp</a>.</li>"
                 f"<li>Or upload it to {PRODUCT}, which reads exactly these columns, shows the "
                 "buyers who stopped ordering and types a message for each. Upload the full, "
                 "updated sheet each time.</li></ul>"),
            ],
            "faqs": [
                ("Is Google Sheets enough for a customer list?",
                 "Yes, for a small shop. One sheet with the five columns is enough to find repeat "
                 "buyers and who went quiet."),
                ("Do I need my buyers' permission to message them?",
                 "Message only people who bought from you and gave you their number, and stop "
                 "when anyone asks."),
                ("Can I keep orders only in Instagram DMs?",
                 "You can, but you lose the list. Copying each paid order into a sheet takes a "
                 "minute and keeps every buyer reachable."),
            ],
        },
        "/compare/free-win-back-tools": {
            "kind": "compare",
            "title": "Free ways to win back buyers: WhatsApp Business app, Shopify Email, or a paid tool?",
            "seo_title": "Free Win-Back Tools for Small Sellers: WhatsApp Business and More",
            "description": ("What the free tools do for bringing past buyers back, where each "
                            "stops, and when a paid tool like One Tap Manager is worth it."),
            "answer": ("The free tools can send the message: the WhatsApp Business app sends what "
                       "you write, and Shopify Email sends emails to Shopify buyers, free up to "
                       "10,000 a month on Shopify's plans. What they do not do is decide who to "
                       "message. If you are happy to work through your orders sheet yourself each "
                       "week, the free tools are enough. A paid tool earns its price when it saves "
                       "that work and counts who ordered again."),
            "sections": [
                ("What each free tool does",
                 '<div class="scroll"><table><thead><tr><th>Tool</th><th>What it does</th>'
                 "<th>Where it stops</th></tr></thead><tbody>"
                 "<tr><td>WhatsApp Business app</td><td>Personal messages, labels, quick "
                 "replies, broadcast lists of up to 256 contacts</td><td>Broadcasts reach only "
                 "people who saved your number; it does not know who stopped ordering</td></tr>"
                 "<tr><td>Shopify Email</td><td>Email campaigns and automations to Shopify "
                 "buyers; 10,000 emails a month free on Shopify's plans, then $1 per 1,000</td>"
                 "<td>Shopify buyers only, and by email, which many Indian buyers read less than "
                 "WhatsApp</td></tr>"
                 "<tr><td>A spreadsheet</td><td>Your orders, sorted to find who went quiet</td>"
                 "<td>You do the sorting and the counting each week</td></tr>"
                 "<tr><td>ChatGPT or Gemini</td><td>Writes the message when you ask</td>"
                 "<td>Keeps no list and no record of who you messaged</td></tr>"
                 "</tbody></table></div>"
                 '<p class="meta">Shopify Email figures from Shopify\'s help centre, December '
                 "2026. Check the current page.</p>"),
                ("When is free enough?",
                 "<p>If you sell on one channel, have a few dozen buyers, and actually do the "
                 "weekly sheet work, the free tools are enough. Most sellers start here.</p>"),
                ("When is a paid tool worth it?",
                 f"<p>When the weekly sheet work keeps getting skipped. {PRODUCT} works from your "
                 "orders file, shows the buyers who stopped ordering, types a WhatsApp message for "
                 "each, warns on stock and plans posts, and counts who ordered again. Pro is "
                 f"{pro} a month. Your maths: divide that by your profit on one order, and that "
                 'is how many returning orders pay for it. The <a href="/guides/repeat-buyer-'
                 'calculator">repeat buyer calculator</a> does it for you.</p>'),
            ],
            "faqs": [
                ("What is the cheapest way to win back old customers?",
                 "A personal WhatsApp message from the free WhatsApp Business app, to buyers who "
                 "ordered before and went quiet."),
                ("Is Shopify Email free?",
                 "Shopify's help centre says stores on its plans get 10,000 free emails a month, "
                 "then pay per 1,000. Check the current page for your plan."),
                ("Do I need a paid tool to win back customers?",
                 "No. A sheet and the WhatsApp Business app work. A paid tool saves the weekly "
                 "work of finding who to message and counting who came back."),
            ],
        },
    }



def _pages() -> dict[str, dict]:
    return {**_core_pages(), **_feature_pages(), **_for_pages(), **_compare_pages(),
            **_aeo_compare_pages(), **_guide_pages(), **_aeo_guide_pages(), **_aeo_batch2_pages(), **_aeo_batch3_pages(), **_aeo_batch4_pages(), **_aeo_batch5_pages(), **_aeo_batch6_pages(), **_free_tool_pages(), **_aeo_batch7_pages(), **_hindi_pages()}


def paths() -> list[str]:
    return ["/guides", "/features", "/sample-audit", "/practice-shop"] + list(_pages().keys())


def sitemap_entries() -> list[tuple[str, str, str]]:
    """(path, priority, changefreq) for every page here, for main.sitemap."""
    out = [("/guides", "0.7", "weekly"), ("/features", "0.8", "weekly"),
           ("/sample-audit", "0.8", "monthly"), ("/practice-shop", "0.7", "monthly")]
    out += [(p, KINDS[d["kind"]][2], "monthly") for p, d in _pages().items()]
    return out


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
_CSS = site.CSS + """
.doc { max-width: 1080px; padding-top: 40px; }
.doc > * { max-width: 760px; }
.doc > .plans, .doc > .hub, .doc > .shot, .doc > .full { max-width: none; }
.doc h1 { font-size: 38px; letter-spacing: -.02em; margin: 0 0 16px; }
.doc h2 { font-size: 25px; margin: 44px 0 10px; }
.doc h3 { font-size: 19px; margin: 24px 0 6px; }
.doc p { margin: 0 0 14px; }
.doc ul, .doc ol { padding-left: 22px; margin: 0 0 14px; }
.doc li { margin: 0 0 8px; }
.doc .plans { margin: 22px 0 18px; }
.doc .plan h3 { margin: 0; }
.doc .plan ul { padding: 0; margin: 16px 0 22px; }
.doc .plan li { margin: 0; }
.doc table { margin: 0 0 12px; }
.doc th { font-weight: 600; font-size: 15px; text-align: left; vertical-align: top; }
.answer { border-left: 4px solid var(--accent); background: var(--tint); padding: 16px 18px; margin: 0 0 24px !important; font-size: 18px; }
.answer p { margin: 0; }
.crumbs { font-size: 15px; color: var(--ink-soft); margin: 0 0 10px !important; }
.crumbs a { display: inline-block; padding: 10px 0; }
.meta { font-size: 15px; color: var(--ink-soft); }
.more { border-top: 1px solid var(--line); margin-top: 52px; }
.more h2 { margin-top: 26px; }
.more ul, .hub ul { list-style: none; padding: 0; }
.more li, .hub li { border-top: 1px solid var(--line); margin: 0; padding: 4px 0; }
.more a, .hub li a { display: inline-flex; align-items: center; min-height: 44px; }
.hub li { padding: 6px 0 14px; }
.hub li a { font-weight: 600; font-size: 18px; }
.tpl { border: 1px solid var(--line); background: var(--tint); border-radius: 4px; padding: 14px 16px; margin: 0 0 12px; }
.tpl p { margin: 0; }
.shot { margin: 0 0 18px; border: 1px solid var(--line); border-radius: 4px; overflow: hidden; }
.shot img { display: block; width: 100%; height: auto; }
.calc { border: 1px solid var(--line); border-radius: 4px; padding: 20px; margin: 0 0 16px; max-width: 480px; }
.calc label { display: block; font-weight: 600; margin-top: 14px; }
.calc input { display: block; width: 100%; min-height: 48px; font: inherit; padding: 10px 12px; margin-top: 6px; border: 1px solid #868b95;
  border-radius: 4px; background: var(--paper); color: var(--ink); }
.calc .hint { display: block; font-size: 15px; color: var(--ink-soft); margin-top: 4px; }
.calc button { margin-top: 18px; font: inherit; font-weight: 600; min-height: 48px; background: var(--fill); color: #fff; border: 0; border-radius: 4px; padding: 10px 20px; cursor: pointer; }
.calc.tool { max-width: 720px; }
.calc textarea, .calc select { display: block; width: 100%; font: inherit; padding: 10px 12px; margin-top: 6px; border: 1px solid #868b95;
  border-radius: 4px; background: var(--paper); color: var(--ink); }
.calc select { min-height: 48px; }
.calc textarea { min-height: 200px; resize: vertical; }
.buyers li { margin: 0 0 14px; }
.buyers details { margin-top: 6px; }
.buyers summary { cursor: pointer; padding: 6px 0; }
.result { border-left: 4px solid var(--accent); padding: 4px 0 4px 16px; margin: 0 0 16px; font-size: 18px; }
@media (max-width: 620px) { .doc { padding-top: 26px; } .doc h1 { font-size: 30px; } .doc h2 { font-size: 23px; } .doc .btn { width: 100%; } }
"""

# Words the page chrome uses, per language.
_LABELS = {
    "en": {"guides": "Guides", "features": "Features", "pricing": "Pricing",
           "updated": "Last updated", "faq": "Common questions",
           "cta": "Start the 14-day free trial", "more": "Related", "all": "All guides",
           "skip": "Skip to the main content", "hindi": "हिंदी"},
    "hi": {"guides": "गाइड", "features": "सुविधाएँ", "pricing": "कीमत",
           "updated": "आख़िरी बदलाव", "faq": "आम सवाल",
           "cta": "14 दिन का ट्रायल शुरू करें", "more": "और पढ़ें",
           "all": "सभी गाइड", "skip": "पेज पर जाएँ", "hindi": "English"},
}
_HI_MONTHS = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त",
              "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]


def _json_ld(obj) -> str:
    # "</" cannot appear inside a script block, whatever a page title contains.
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def _org(base: str) -> dict:
    org = {"@type": "Organization", "@id": f"{base}/#org", "name": PRODUCT,
           "alternateName": ["OneTapManager", "onetapmanager"], "url": f"{base}/",
           "logo": f"{base}/logo.png", "email": site.contact_email(),
           "slogan": HEADLINE, "description": ONE_LINE}
    if profiles():
        org["sameAs"] = profiles()
    return org


def _software_schema(base: str) -> list[dict]:
    """The product and its prices in the render's currency, from pricing.py."""
    p = _plans()
    ccy = _ccy()

    def offer(key: str) -> dict:
        pl = p[key]
        o = {"@type": "Offer", "name": pl["name"], "price": f"{pricing.price(pl, ccy):.2f}",
             "priceCurrency": ccy, "description": _INCLUDES[key]}
        if key != "free":
            o["priceSpecification"] = {"@type": "UnitPriceSpecification",
                                       "price": f"{pricing.price(pl, ccy):.2f}",
                                       "priceCurrency": ccy, "billingDuration": "P30D"}
        return o

    return [{
        "@type": "SoftwareApplication", "@id": f"{base}/#app", "name": PRODUCT,
        "description": ONE_LINE,
        "applicationCategory": "BusinessApplication", "operatingSystem": "Web browser",
        "url": f"{base}/", "publisher": {"@id": f"{base}/#org"},
        "inLanguage": "en-IN" if ccy == "INR" else "en-US",
        "offers": [offer("free"), offer("pro"), offer("promax")],
    }]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "section"


def _date(iso: str, lang: str = "en") -> str:
    y, m, d = iso.split("-")
    if lang == "hi":
        return f"{int(d)} {_HI_MONTHS[int(m) - 1]} {y}"
    return _human(iso)


def _shell(path: str, base: str, title: str, description: str, body: str, ld: list,
           lang: str = "en", robots: str = "index, follow, max-snippet:-1",
           alternates: bool = False, og_type: str = "article") -> str:
    graph = _json_ld({"@context": "https://schema.org", "@graph": ld})
    L = _LABELS[lang]
    region = "in" if _ccy() == "INR" else "us"
    alt = hreflang_links(base) if alternates else ""
    html_lang = "hi-IN" if lang == "hi" else ("en-IN" if _ccy() == "INR" else "en")
    return f"""<!DOCTYPE html>
<html lang="{html_lang}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{esc(title)} | {PRODUCT}</title>
<meta name="description" content="{esc(description)}" />
<meta name="robots" content="{robots}" />
<link rel="canonical" href="{esc(base + path)}" />
{alt}<link rel="icon" href="/favicon.svg" type="image/svg+xml" />
<link rel="apple-touch-icon" href="/logo.png" />
<link rel="alternate" type="text/plain" href="/llms.txt" title="Summary for AI assistants" />
<meta property="og:type" content="{og_type}" />
<meta property="og:site_name" content="{PRODUCT}" />
<meta property="og:title" content="{esc(title)}" />
<meta property="og:description" content="{esc(description)}" />
<meta property="og:url" content="{esc(base + path)}" />
<meta property="og:image" content="{esc(base)}/og-image.png" />
<meta property="og:locale" content="{'hi_IN' if lang == 'hi' else ('en_IN' if _ccy() == 'INR' else 'en_US')}" />
<meta property="article:modified_time" content="{UPDATED}" />
<script type="application/ld+json">{graph}</script>
<style>{_CSS}</style>
</head>
<body>
{site.header(region, here=path, lang=lang, main_id="doc", skip=L['skip'])}
<main id="doc" class="wrap doc">
{body}
</main>
{site.footer(region, here=path, lang=lang)}
</body>
</html>"""


def _others(path: str, d: dict) -> str:
    L = _LABELS[d.get("lang", "en")]
    same = [(p, x) for p, x in _pages().items() if x["kind"] == d["kind"] and p != path]
    if d["kind"] == "hi":
        same = [(p, x) for p, x in _pages().items() if x["kind"] in ("for", "product")]
    if _ccy() == "INR":
        same = [(p, x) for p, x in same if p != "/compare/odoo"]
    items = "".join(f'<li><a href="{esc(p)}">{esc(x["title"])}</a></li>' for p, x in same)
    items += (f'<li><a href="/features">All features</a></li>' if d["kind"] == "feature"
              else f'<li><a href="/guides">{L["all"]}</a></li>')
    return f'<nav class="more" aria-label="{L["more"]}"><h2>{L["more"]}</h2><ul>{items}</ul></nav>'


def render(path: str, base: str, params: dict | None = None,
           ccy: str = "USD") -> str | None:
    """One page, priced in `ccy` (the visitor's region; the Hindi page is
    always rupees)."""
    ccy = "INR" if (path == "/hi" or path.startswith("/hi/") or str(ccy).upper() == "INR") else "USD"
    token = _CCY.set(ccy)
    try:
        return _render(path, base, params)
    finally:
        _CCY.reset(token)


def _trail(kind: str, lang: str = "en") -> tuple[str, str] | None:
    """The section a page belongs to. Pricing, About and the Hindi page are main
    pages, so they have none."""
    if kind == "feature":
        return (_LABELS[lang]["features"], "/features")
    if kind in ("guide", "compare", "for"):
        return (_LABELS[lang]["guides"], "/guides")
    return None


def _breadcrumbs(base: str, home: str, trail, title: str, url: str) -> dict:
    steps = [(PRODUCT, base + home)] + ([(trail[0], base + trail[1])] if trail else []) + [(title, url)]
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": n, "item": u}
        for i, (n, u) in enumerate(steps, 1)]}


def _render(path: str, base: str, params: dict | None = None) -> str | None:
    d = _pages().get(path)
    if not d:
        return None
    params = {k: v for k, v in (params or {}).items() if isinstance(v, str)}
    lang = d.get("lang", "en")
    L = _LABELS[lang]
    url = base + path
    has_tool = any(callable(h) for _, h in d["sections"])
    faqs = "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in d["faqs"])
    sections = "".join(
        f'<h2 id="{_slug(h)}">{esc(h)}</h2>{html(params) if callable(html) else html}'
        for h, html in d["sections"])
    home = _home()
    trail = _trail(d["kind"], lang)
    crumbs = (f'<p class="crumbs"><a href="{trail[1]}">{esc(trail[0])}</a></p>' if trail else "")
    body = (f"{crumbs}<h1>{esc(d['title'])}</h1>"
            f'<p class="meta">{L["updated"]} <time datetime="{UPDATED}">{_date(UPDATED, lang)}</time></p>'
            f'<div class="answer"><p>{esc(d["answer"])}</p></div>'
            f"{sections}"
            f'<section class="faq"><h2>{L["faq"]}</h2>{faqs}</section>'
            f'<p>{site.trial_link(home, L["cta"])}</p>'
            f"{_others(path, d)}")
    in_lang = "hi-IN" if lang == "hi" else ("en-IN" if _ccy() == "INR" else "en-US")
    ld = [
        _org(base),
        {"@type": "WebPage", "@id": url, "url": url, "name": d["title"],
         "description": d["description"], "inLanguage": in_lang,
         "datePublished": PUBLISHED, "dateModified": UPDATED,
         "isPartOf": {"@id": f"{base}/#website"}, "about": {"@id": f"{base}/#org"},
         "publisher": {"@id": f"{base}/#org"}},
        _breadcrumbs(base, home, trail, d["title"], url),
        {"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q,
             "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in d["faqs"]]},
    ]
    if d["kind"] == "guide":
        ld.append({"@type": "Article", "headline": d["title"], "description": d["description"],
                   "inLanguage": in_lang, "datePublished": PUBLISHED, "dateModified": UPDATED,
                   "author": {"@id": f"{base}/#org"}, "publisher": {"@id": f"{base}/#org"},
                   "mainEntityOfPage": {"@id": url}, "image": f"{base}/og-image.png"})
    if d.get("schema"):
        ld += d["schema"](base)
    # A calculator answer is the same page with numbers in the address. Keep it
    # out of the index so those copies never compete with the page itself.
    robots = ("noindex, follow" if has_tool and params
              else "index, follow, max-snippet:-1")
    return _shell(path, base, d.get("seo_title") or d["title"], d["description"], body, ld,
                  lang=lang, robots=robots, alternates=(path == "/hi"))


def hub(base: str, ccy: str = "USD") -> str:
    token = _CCY.set("INR" if str(ccy).upper() == "INR" else "USD")
    try:
        return _hub(base)
    finally:
        _CCY.reset(token)


def _hub(base: str) -> str:
    pages = _pages()
    groups = ""
    for kind, (anchor, heading, _) in KINDS.items():
        if kind in ("product", "feature"):
            continue               # Pricing, About and Features have their own pages
        items = "".join(f'<li><a href="{esc(p)}">{esc(d["title"])}</a><br />'
                        f'<span class="meta">{esc(d["description"])}</span></li>'
                        for p, d in pages.items() if d["kind"] == kind
                        and not (_ccy() == "INR" and p == "/compare/odoo"))
        if items:
            groups += f'<h2 id="{anchor}">{esc(heading)}</h2><ul>{items}</ul>'
    body = ("<h1>Guides for online sellers</h1>"
            f'<p class="meta">Last updated <time datetime="{UPDATED}">{_human(UPDATED)}</time></p>'
            "<p>Practical answers on past customers, stock, sales and GST, and honest comparisons.</p>"
            f'<div class="hub">{groups}</div>'
            f'<p>{site.trial_link(_home(), f"Start the {pricing.TRIAL_DAYS}-day free trial")}</p>')
    ld = [_org(base),
          {"@type": "CollectionPage", "@id": f"{base}/guides", "url": f"{base}/guides",
           "name": f"{PRODUCT} guides", "dateModified": UPDATED,
           "hasPart": [{"@type": "WebPage", "url": base + p, "name": d["title"]}
                       for p, d in pages.items()]}]
    return _shell("/guides", base, "Guides for small online sellers",
                  "How to bring old customers back, when to reorder stock, why profit falls when sales "
                  "rise, GST rates and honest comparisons, for small online sellers.",
                  body, ld, og_type="website")


def features(base: str, ccy: str = "USD") -> str:
    """Every feature on one page: where "Features" in the menu goes."""
    token = _CCY.set("INR" if str(ccy).upper() == "INR" else "USD")
    try:
        pages = [(p, d) for p, d in _pages().items() if d["kind"] == "feature"]
        items = "".join(f'<li><a href="{esc(p)}">{esc(d["title"])}</a><br />'
                        f"{esc(d['description'])}</li>" for p, d in pages)
        body = (f"<h1>What {PRODUCT} does</h1>"
                f"<p>Each job has its own page. {esc(_price_line())}</p>"
                f'<div class="hub"><ul>{items}</ul></div>{_pricing_link()}'
                f'<p>{site.trial_link(_home(), f"Start the {pricing.TRIAL_DAYS}-day free trial")}</p>')
        ld = [_org(base), {"@type": "CollectionPage", "@id": f"{base}/features",
                           "url": f"{base}/features", "name": f"What {PRODUCT} does",
                           "dateModified": UPDATED,
                           "hasPart": [{"@type": "WebPage", "url": base + p, "name": d["title"]}
                                       for p, d in pages]}]
        return _shell("/features", base, "Features: what the app does for a small online shop",
                      "Every job One Tap Manager does for a small online seller: past customers, stock, "
                      "sales reports, reviews, Instagram, product photos, an online store and GST invoices.",
                      body, ld, og_type="website")
    finally:
        _CCY.reset(token)


def proof_page(path: str, base: str, ccy: str = "USD") -> str:
    """/sample-audit and /practice-shop. The words are in proof.py."""
    token = _CCY.set("INR" if str(ccy).upper() == "INR" else "USD")
    try:
        if path == "/sample-audit":
            title = "Sample Repeat Customer Audit, on demo data"
            desc = ("A full sample of the Repeat Customer Audit, worked out from the demo orders in our "
                    "practice shop: who stopped buying, what they spent and what to send them.")
            body = proof.sample_audit_body()
        else:
            title = "The practice shop: the real app on demo data"
            desc = ("Look at One Tap Manager running on 90 days of demo sales before you sign up: the "
                    "day's jobs, sales, customers and stock.")
            body = proof.practice_shop_body(_home())
        ld = [_org(base), {"@type": "WebPage", "@id": base + path, "url": base + path, "name": title,
                           "description": desc, "dateModified": UPDATED,
                           "publisher": {"@id": f"{base}/#org"}}]
        return _shell(path, base, title, desc, body, ld, og_type="website")
    finally:
        _CCY.reset(token)


def _human(iso: str) -> str:
    y, m, d = iso.split("-")
    months = ["January", "February", "March", "April", "May", "June", "July",
              "August", "September", "October", "November", "December"]
    return f"{int(d)} {months[int(m) - 1]} {y}"


# ---------------------------------------------------------------------------
# llms.txt
# ---------------------------------------------------------------------------
def llms_txt(base: str) -> str:
    """The llmstxt.org format: a title, a one-line summary, then linked sections.

    Search engines ignore it; AI agents that browse on someone's behalf read it.
    Cheap to keep true, because every fact is drawn from the same places the
    pages use.
    """
    p = _plans()
    lines = [
        f"# {PRODUCT}", "",
        f"> {ONE_LINE}", "",
        f"- Tagline: {HEADLINE}",
        f"- How it works: {SUBLINE}",
        f"- {SECOND_LINE}",
        "- Made for: sellers with one to three people who keep their orders in one file or sheet "
        "with buyer phone numbers (their own website or store builder, a small Shopify store, "
        "Instagram sellers who keep an order sheet, or the One Tap Manager store page). Not yet "
        "for: orders kept only in DMs, Shopify brands with a team, Amazon-only sellers.",
        "- What you need: an orders file or sheet with each buyer's name, phone number, order "
        "date, amount and what they bought. Stock warnings need stock counts kept up to date; "
        "post plans need your products added.",
        "- Honest limits: WhatsApp messages open already typed and the seller presses send (no "
        "bulk sending yet); orders come from an uploaded file unless the seller uses the store "
        "page, and a new upload replaces the earlier one; no customer results published yet.",
        f"- Website: {base}/",
        f"- Price: {p['trial_days']} days of Pro free, no card. Then Pro at "
        f"{_price('pro', 'USD')} ({_price('pro', 'INR')} in India) a month, or Pro Max, which adds "
        f"AI product photos and clips, at {_price('promax', 'USD')} ({_price('promax', 'INR')} in "
        f"India) a month. No fee on sales.",
        "- Markets: United States (primary, priced in USD) and India (priced in INR, at /in)",
        f"- Repeat Customer Audit (India, Shopify brands, done for you): {site.audit_price()}, "
        f"{site.AUDIT_DAYS} working days, from an order export: {base}/in",
        f"- Contact: {site.contact_email()}, Instagram {site.INSTAGRAM_HANDLE}",
        "- Languages: English, Hindi, Tamil, Kannada",
        "- Not related to other apps named One Tap or OneTap, or to Google One Tap sign-in.",
    ]
    if p["launch"]:
        lines.append("- Right now every feature except AI product photos and clips is open on every account.")
    pages = _pages()
    for kind, (_, heading, _) in KINDS.items():
        if kind == "hi":
            heading = "Hindi"
        rows = [f"- [{d['title']}]({base}{path}): {d['description']}"
                for path, d in pages.items() if d["kind"] == kind]
        if rows:
            lines += ["", f"## {heading}", ""] + rows
    lines += ["", "## Features", ""]
    lines += [f"- {n}: {d}" for n, d, _ in _MODULES]
    if profiles():
        lines += ["", "## Official profiles", ""] + [f"- {u}" for u in profiles()]
    lines += ["", "## Optional", "",
              f"- [Legal pages]({base}/legal): privacy, terms, refunds, grievance contact",
              f"- [Features]({base}/features)",
              f"- [Sample audit, demo data]({base}/sample-audit)",
              f"- [Practice shop, demo data]({base}/practice-shop)",
              f"- [Start the free trial]({base}/?signup=1)",
              f"- [India home page, prices in rupees]({base}/in)", ""]
    return "\n".join(lines)


def _aeo_batch4_pages() -> dict[str, dict]:
    """Seller questions the Dec 2026 question set left uncovered: Meesho sellers,
    small boutiques, and 'an AI that acts like a manager for my shop'."""
    pro = _price("pro")
    return {
        "/for/meesho-sellers": {
            "kind": "for",
            "title": "Software for small Meesho sellers in India: which products actually earn",
            "seo_title": "Meesho Seller Software: See Which Products Earn and What to Reorder",
            "description": ("How a small Meesho seller can see which products earn after returns "
                            "and shipping, which ones to reorder, and which complaints cost the "
                            "most, from the Meesho order file they already download."),
            "answer": ("Download your Meesho orders and payments files and upload them to "
                       f"{PRODUCT}. It shows which products and sizes earn money after returns, "
                       "which ones are about to run out, and which complaints in your reviews "
                       "come up most, so you know what to reorder, what to drop and what to fix. "
                       "If you also sell on Instagram, Amazon or Flipkart, those sales go into the "
                       "same numbers. " + _price_line()),
            "sections": [
                ("What should a small Meesho seller watch?",
                 "<ul><li><b>Earnings after returns</b>: a product with many orders and many "
                 "returns can earn less than a quieter one. Compare products by what they kept, "
                 "not by orders.</li>"
                 "<li><b>Sizes that come back</b>: if one size of a kurti or top is returned far "
                 "more than the others, the size chart or the cut is the problem.</li>"
                 "<li><b>Best sellers close to running out</b>: on Meesho a listing that goes out "
                 "of stock loses its place, so reorder before it happens.</li>"
                 "<li><b>Complaints that repeat</b>: colour not as shown, poor fabric, wrong size. "
                 "One fix on the listing or with the supplier can stop many returns.</li></ul>"),
                ("How do I get my Meesho data in?",
                 "<p>Download the orders report from the Meesho supplier panel and upload it as "
                 "a CSV or Excel file. The app suggests which column is which, and you confirm. "
                 "You can upload a new file each week, or add sales from other places too.</p>"
                 + _SOURCES),
                ("Can it help me sell outside Meesho?",
                 "<p>Yes. Buyers who reach you directly, on Instagram or WhatsApp, can be kept in "
                 f"one customer list, and {PRODUCT} shows who has stopped ordering and writes a "
                 'message to bring them back. See <a href="/features/win-back">win-back</a> and '
                 '<a href="/guides/customer-list-instagram-orders">keeping a customer list from '
                 "Instagram orders</a>. It also includes your own store page with cash on "
                 "delivery.</p>"),
                ("GST for Meesho sellers",
                 '<p>Clothing, jewellery and perfume each carry their own GST rate. See the <a '
                 'href="/guides/gst-rate-clothes-jewellery-perfume">GST rates guide</a>, and '
                 "check your products' HSN codes with your accountant.</p>"),
                ("How much does it cost?", _plan_table()),
            ],
            "faqs": [
                ("Which app shows a Meesho seller which products earn money?",
                 f"{PRODUCT} reads the Meesho orders file you upload and shows earnings by "
                 "product and size, with returns taken into account, plus which products to "
                 "reorder and which complaints come up most."),
                ("Does it connect to Meesho directly?",
                 "No. You upload the orders file you download from the Meesho supplier panel. "
                 "Shopify and Amazon can be connected so orders come in on their own."),
                ("Can I see Meesho, Amazon and Instagram sales together?",
                 "Yes. Upload each file, or connect the stores that support it, and the sales "
                 "show up in one set of numbers."),
            ],
        },
        "/for/boutiques": {
            "kind": "for",
            "title": "Software for a small boutique in India: sizes, stock, GST bills and regular customers",
            "seo_title": "Boutique Management Software for Small Shops in India",
            "description": ("What a small boutique needs from software: stock by size and colour, "
                            "GST invoices, a list of regular customers and a nudge before a "
                            "popular style runs out, and how One Tap Manager does it."),
            "answer": (f"A small boutique needs to count stock by size and colour, make GST bills, "
                       "know which styles sell, reorder before a popular piece runs out and keep "
                       f"in touch with regular customers. {PRODUCT} does all of this in one app: "
                       "each size and colour has its own stock count, invoices carry HSN codes, "
                       "and it shows which regular customers have not been back and writes the "
                       "message to invite them. " + _price_line()),
            "sections": [
                ("Stock by size and colour", _VARIANTS),
                ("GST bills", '<p>Tax invoices with HSN codes and a monthly GSTR-1 file for your '
                 'accountant. See <a href="/features/gst-invoices">GST invoices</a> and the <a '
                 'href="/guides/gst-rate-clothes-jewellery-perfume">GST rates guide</a>.</p>'),
                ("Regular customers who stopped coming",
                 "<p>A boutique lives on regulars. The app ranks customers by how recently and "
                 "how often they bought, flags the ones who used to come every month and have "
                 "gone quiet, and writes a WhatsApp or email message for each. You read it and "
                 'send it. See <a href="/features/win-back">win-back</a>.</p>'),
                ("Selling online too",
                 "<p>Many boutiques also take orders on Instagram and WhatsApp. Those sales can "
                 "go into the same numbers, and the app includes a store page with cart, cash on "
                 'delivery and Razorpay. See <a href="/for/instagram-sellers">Instagram '
                 "sellers</a>.</p>"),
                ("Where do the sales come from?", _SOURCES),
                ("How much does it cost?", _plan_table()),
            ],
            "faqs": [
                ("Which software tracks sizes, stock and GST bills for a small boutique?",
                 f"{PRODUCT} keeps stock for each size and colour, makes GST invoices with HSN "
                 "codes and a GSTR-1 file, and shows which styles sell and which to reorder."),
                ("Can it work with my billing software?",
                 "Yes. Export your sales from your billing software as a CSV or Excel file and "
                 "upload it. The app suggests which column is which."),
                ("Is it a point of sale system for the counter?",
                 "No. It is for counting stock, billing, seeing what sells and bringing customers "
                 "back. Keep your counter billing as it is and upload its sales."),
            ],
        },
        "/guides/ai-manager-for-small-online-store": {
            "kind": "guide",
            "title": "Is there an AI that acts like a manager for a small online store?",
            "seo_title": "AI Manager for a Small Online Store: What It Can and Cannot Do",
            "description": ("What an AI business assistant can really do for a one-person online "
                            "shop, how it differs from asking ChatGPT, and what to check before "
                            "you trust one with your orders."),
            "answer": ("Yes, in part. A general chatbot such as ChatGPT can answer questions if "
                       "you paste your numbers in each time. An AI built for shop owners, such as "
                       f"{PRODUCT}, reads your own orders, stock and reviews every day and comes "
                       "back with the next moves: which buyers stopped ordering, which best "
                       "seller is about to run out, which complaint is costing you most, with "
                       "the message, purchase order or post already drafted for you to approve. "
                       "The decisions stay yours."),
            "sections": [
                ("What a manager for a small shop does",
                 "<ul><li>Knows which products and sizes earn money.</li>"
                 "<li>Reorders before a best seller runs out.</li>"
                 "<li>Notices when regular buyers go quiet, and brings them back.</li>"
                 "<li>Reads complaints and fixes the cause.</li>"
                 "<li>Plans next week's posts.</li></ul>"
                 "<p>An AI tool is useful when it does these from your own data, without you "
                 "explaining the shop to it every time.</p>"),
                ("General chatbot or a tool built for shops?",
                 '<div class="scroll"><table><thead><tr><th></th><th>General chatbot</th>'
                 f"<th>{PRODUCT}</th></tr></thead><tbody>"
                 "<tr><th>Your data</th><td>Whatever you paste in each chat</td>"
                 "<td>Your orders, stock and reviews, kept up to date</td></tr>"
                 "<tr><th>What you get</th><td>Answers to the questions you ask</td>"
                 "<td>Three suggested actions each morning, with the work started</td></tr>"
                 "<tr><th>Doing the work</th><td>You copy the answer and do it yourself</td>"
                 "<td>Messages, purchase orders and posts drafted for you to approve</td></tr>"
                 "<tr><th>Cost</th><td>Free tiers and paid plans</td>"
                 f"<td>{pricing.TRIAL_DAYS}-day free trial; Pro at {esc(pro)} a month</td></tr>"
                 "</tbody></table></div>"
                 '<p>More detail in <a href="/compare/chatgpt">One Tap Manager compared with '
                 "ChatGPT</a>.</p>"),
                ("What to check before you trust one",
                 "<ul><li>Does it show where each suggestion came from in your data?</li>"
                 "<li>Does it ask before it sends anything to a customer or supplier?</li>"
                 "<li>Can you export your data and leave?</li>"
                 "<li>Is the price fixed, or does it take a cut of your sales?</li></ul>"),
                ("What One Tap Manager covers", _module_list()),
            ],
            "faqs": [
                ("Is there an AI app that acts like a manager for a small online store?",
                 f"{PRODUCT} reads a small shop's orders, stock and reviews and suggests three "
                 "actions each morning, such as buyers to bring back, stock to reorder and "
                 "complaints to fix, with the work drafted for the owner to approve."),
                ("Can it run the shop without me?",
                 "No. It drafts the work and you approve it. Nothing goes to a customer or "
                 "supplier without your yes."),
                ("Do I need to be good with technology?",
                 "No. You upload a sales file or connect your store, and the app suggests which "
                 "column is which. It works in English, Hindi, Tamil and Kannada."),
            ],
        },
    }


def _aeo_batch5_pages() -> dict[str, dict]:
    """Answers for questions where AI tools named rival apps (Dec 29 Duck.ai test:
    Vyapar, Khatabook, Zoho Inventory). Fair to each, with what One Tap Manager adds."""
    pro = _price("pro", "INR")
    table = ('<div class="scroll"><table><thead><tr><th>App</th><th>Best at</th>'
             "<th>What it leaves to you</th></tr></thead><tbody>"
             "<tr><td>Vyapar</td><td>GST bills, payments and stock in and out, on phone or computer</td>"
             "<td>Deciding who to bring back and what to reorder next</td></tr>"
             "<tr><td>Khatabook</td><td>A simple ledger of who owes you money, with payment reminders</td>"
             "<td>Stock by design, and repeat-buyer follow-up</td></tr>"
             "<tr><td>Zoho Inventory</td><td>Stock across several sales channels and warehouses</td>"
             "<td>Setup takes time; it does not write messages to past buyers</td></tr>"
             f"<tr><td>{PRODUCT}</td><td>Reading your orders and reviews and preparing the next moves: "
             "buyers who went quiet, stock about to run out, complaints to fix</td>"
             "<td>It is not full accounting; keep your billing app or accountant for the books</td></tr>"
             "</tbody></table></div>"
             '<p class="meta">Short summaries of what each app is known for, not paid placements. '
             "Check each one's own page for current features and prices.</p>")
    return {
        "/guides/best-app-instagram-jewellery-seller-india": {
            "kind": "guide",
            "title": "Best app for a home-based jewellery seller on Instagram in India",
            "seo_title": "Best App for Home-Based Jewellery Sellers on Instagram in India",
            "description": ("Which app a home-based jewellery seller on Instagram in India should "
                            "use to track stock by design and bring back repeat customers, comparing "
                            "Vyapar, Khatabook, Zoho Inventory and One Tap Manager."),
            "answer": ("If you mainly need GST bills, Vyapar is a common choice; if you mainly "
                       "track who owes you money, Khatabook. If your problem is that buyers order "
                       "once and never come back, or a best-selling design runs out while orders "
                       f"are still coming in, {PRODUCT} is built for that: it reads your order "
                       "sheet, shows which past buyers went quiet with a WhatsApp message typed "
                       "for each, and warns before a design runs out. Many sellers use a billing "
                       "app and a shop manager side by side."),
            "sections": [
                ("What a home jewellery seller on Instagram needs",
                 "<ul><li><b>Stock by design and colour</b>, so a sold-out earring is not still "
                 "being promised in DMs.</li>"
                 "<li><b>A customer list from DM orders</b>, with phone numbers and what each "
                 "person bought.</li>"
                 "<li><b>A nudge to past buyers</b> when a new collection drops, since repeat "
                 "buyers cost nothing to reach.</li>"
                 "<li><b>Tarnish and quality complaints</b> spotted early, by design and batch.</li>"
                 "<li><b>3% GST invoices</b> for imitation and gold-plated jewellery, if you are "
                 "registered.</li></ul>"),
                ("The common apps compared", table),
                ("How One Tap Manager does it",
                 "<p>Keep your orders in a simple sheet (date, name, phone, design, amount) or "
                 "sell from the store page the app includes. Upload the sheet and the app shows: "
                 "buyers who used to order and have gone quiet, ranked by what they spent, each "
                 "with a WhatsApp message already typed for you to send; designs about to run "
                 "out, with a purchase order for your supplier; and which designs get tarnish "
                 f"complaints. Pro is {esc(pro)} a month after a {pricing.TRIAL_DAYS}-day free "
                 'trial. See the <a href="/for/jewellery-sellers">jewellery sellers page</a> and '
                 '<a href="/guides/customer-list-instagram-orders">keeping a customer list from '
                 "Instagram orders</a>.</p>"),
                ("Free way to start today",
                 "<p>Start an orders sheet now, even before any app. Every week, find people "
                 "with two or more orders whose last order is well past their usual gap, and "
                 "send each one a short WhatsApp message about a new design like the one they "
                 "bought. Count who orders in the next 30 days.</p>"),
            ],
            "faqs": [
                ("Which app should a home-based jewellery seller on Instagram use?",
                 "For GST bills, a billing app such as Vyapar. For tracking stock by design and "
                 f"bringing back repeat customers, {PRODUCT}, which reads your order sheet and "
                 "prepares a WhatsApp message for each buyer who went quiet."),
                ("Is Khatabook enough for an Instagram jewellery business?",
                 "Khatabook is good for tracking who owes you money. It does not track stock "
                 "by design or tell you which buyers stopped ordering."),
                ("Do I need the WhatsApp Business API?",
                 f"No. {PRODUCT} opens WhatsApp with the message already typed, and you press "
                 "send from your own number."),
            ],
        },
        "/guides/best-apps-for-instagram-sellers-india": {
            "kind": "guide",
            "title": "Best apps for small Instagram sellers in India (2026)",
            "seo_title": "Best Apps for Small Instagram Sellers in India (2026)",
            "description": ("The few apps a small Instagram seller in India actually needs for "
                            "orders, stock, GST bills, posts and repeat buyers, and where One Tap "
                            "Manager fits."),
            "answer": ("A small Instagram seller in India usually needs four things: a place to "
                       "record orders (a sheet or a store page), GST billing if registered (Vyapar "
                       "or myBillBook are common), the free WhatsApp Business app, and something "
                       f"that tells them what to do next with those orders. {PRODUCT} is that last "
                       "piece: it reads the orders and shows which buyers went quiet, which stock "
                       "is about to run out and what to post next week, with each step prepared."),
            "sections": [
                ("The apps, job by job",
                 '<div class="scroll"><table><thead><tr><th>Job</th><th>Common choices</th>'
                 "</tr></thead><tbody>"
                 "<tr><td>Recording orders from DMs</td><td>A Google Sheet, or a store page with "
                 "cart and cash on delivery</td></tr>"
                 "<tr><td>GST bills</td><td>Vyapar, myBillBook, Zoho Books</td></tr>"
                 "<tr><td>Money owed</td><td>Khatabook</td></tr>"
                 "<tr><td>Stock across many channels</td><td>Zoho Inventory</td></tr>"
                 "<tr><td>Messages to buyers</td><td>The free WhatsApp Business app; Interakt, Wati "
                 "or AiSensy for bulk sending</td></tr>"
                 "<tr><td>Posts</td><td>Canva, Meta Business Suite</td></tr>"
                 f"<tr><td>What to do next</td><td>{PRODUCT}</td></tr>"
                 "</tbody></table></div>"
                 '<p class="meta">Common choices, not paid placements. Check each one\'s own page '
                 "for its current price.</p>"),
                ("Where One Tap Manager fits", _module_list()),
                ("Where do the sales come from?", _SOURCES),
                ("How much does it cost?", _plan_table()),
            ],
            "faqs": [
                ("What is the best app for a small Instagram seller in India?",
                 "There is no single app for everything. Most use a sheet or store page for "
                 "orders, a billing app for GST, WhatsApp Business for messages, and "
                 f"{PRODUCT} to see which buyers to bring back and what to reorder."),
                ("Which app tracks stock for Instagram orders?",
                 f"{PRODUCT} keeps stock for each size, colour or design and takes it down as "
                 "orders come in on its store page or in the sheets you upload."),
                ("Is there a free option?",
                 "Yes: a Google Sheet plus the free WhatsApp Business app gets you far. Pay for "
                 "a tool only when it saves you time every week."),
            ],
        },
    }


def _aeo_batch6_pages() -> dict[str, dict]:
    """Question 11 of the AI question set: an app that finds buyers who stopped
    ordering and writes a WhatsApp message for each, without the Business API.
    The free method stays on /guides/whatsapp-win-back-without-api."""
    paused = ("" if site.signups_open() else
              " New sign-ups are paused for a short while; existing accounts work as usual.")
    return {
        "/guides/app-lapsed-buyers-whatsapp-message": {
            "kind": "guide",
            "title": "Is there an app that finds buyers who stopped ordering and writes a WhatsApp message for each?",
            "seo_title": "App That Finds Lapsed Buyers and Writes a WhatsApp Message for Each",
            "description": ("Yes: how One Tap Manager finds buyers who stopped ordering and writes a "
                            "WhatsApp message for each without the WhatsApp Business API, and when a "
                            "spreadsheet or an API tool is the better pick."),
            "answer": (f"Yes. {PRODUCT} reads your orders file, lists the buyers who used to order "
                       "and have gone quiet, and writes a message for each one. Each message "
                       "opens in your own WhatsApp already typed, so you only press send: no "
                       "WhatsApp Business API account and no per-message fee. Later orders show "
                       f"who came back. It is {_max_only()}.{paused}"),
            "sections": [
                ("Try it free first, with no account",
                 '<p>The <a href="/guides/free-lapsed-buyer-finder">free lapsed buyer finder</a> '
                 "does the first part on a paste of your orders: who stopped ordering and a "
                 "message for each. It needs no account and saves nothing.</p>"),
                ("How does it decide who stopped ordering?",
                 "<p>It looks at how recently each buyer ordered, how often and how much they "
                 "spent. A buyer who used to order every month and has not ordered in two is "
                 "flagged while there is still time to bring them back. A one-time buyer from a "
                 "year ago is not treated the same way. The list is ranked by what each buyer "
                 "used to spend, so you start with the people worth the most.</p>"),
                ("What goes in each message?",
                 "<p>Each message is written as a short personal note from the shop owner: "
                 "the buyer's first name, what they bought most, how many times they have "
                 "ordered, and an easy next step such as replying on WhatsApp or a link to your "
                 "shop. If you choose to offer a discount, it adds the offer, the buyer's own "
                 "code and the last date. Where there is one, it also suggests a product that "
                 "people who bought the same thing went on to buy, or your best seller. Ten "
                 "different wordings are spread across the list, so two buyers next to each "
                 "other never get the same text. You can change the words in WhatsApp before "
                 "you press send.</p>"
                 "<p>One message it wrote, word for word, for a buyer in the app's sample shop "
                 "who had ordered five times and not in 73 days, with no discount. A real shop's "
                 "name goes where it says \"our shop\":</p>"
                 "<blockquote><p><i>A personal note from the founder of our shop</i></p>"
                 "<p>Hello Zoya, I hope you've been well. I still remember packing your "
                 "Oxidised Jhumkas. You've been with us for 5 orders now, and that means a lot "
                 "to a small brand like mine.</p>"
                 "<p>I'd be so happy to pack your next order too.</p>"
                 "<p>Send me a message here, I answer myself.</p>"
                 "<p>Wishing you a lovely week.<br>Founder, our shop</p></blockquote>"
                 '<p>Templates you can copy, in English and Hindi, are in the <a href="/guides/'
                 'win-back-old-customers">win-back message guide</a>.</p>'),
                ("How does sending work without the API?",
                 "<ul><li><b>WhatsApp:</b> each buyer gets a click-to-chat link that opens your "
                 "WhatsApp with their number and the message typed. You press send.</li>"
                 "<li><b>Email:</b> goes out from the app, for buyers with an email address.</li>"
                 "<li><b>Excel:</b> download the list and the messages to send your own way.</li>"
                 "<li><b>No repeat nagging:</b> a buyer who was just contacted is left alone for "
                 "45 days.</li></ul>"),
                ("How do I know it worked?",
                 "<p>Every message is logged per buyer with the channel and date. When you add "
                 "later orders, the app counts who bought again after their message and what "
                 "they spent.</p>"),
                ("Where do the orders come from?", _SOURCES),
                ("When is another option the better pick?",
                 '<div class="scroll"><table><thead><tr><th>Option</th><th>Better when</th>'
                 "</tr></thead><tbody>"
                 "<tr><td>A spreadsheet and the free WhatsApp Business app</td><td>You have a "
                 "few dozen buyers and time to sort the sheet each week. The free method is "
                 'in <a href="/guides/whatsapp-win-back-without-api">this guide</a>.</td></tr>'
                 "<tr><td>Interakt, Wati or AiSensy (WhatsApp API tools)</td><td>You need to "
                 "send to hundreds of people at once, run a chatbot or share one inbox with a "
                 "team. They need an API account, and WhatsApp charges per marketing message. "
                 'See <a href="/compare/whatsapp-tools">the comparison</a>.</td></tr>'
                 "<tr><td>Email apps such as Klaviyo</td><td>You sell on Shopify and want "
                 "automatic win-back emails rather than WhatsApp.</td></tr>"
                 "<tr><td>Tools that link WhatsApp by scanning a QR code</td><td>Rarely. They "
                 "are not official WhatsApp routes and can get your number restricted.</td></tr>"
                 "</tbody></table></div>"),
                ("Staying on the right side of WhatsApp",
                 "<ul><li>Message only people who ordered from you and gave you their number.</li>"
                 "<li>Make each message clearly for that person.</li>"
                 "<li>Stop when anyone asks you to.</li></ul>"),
            ],
            "faqs": [
                ("Is there an app that finds buyers who stopped ordering and writes a WhatsApp message for each?",
                 f"Yes. {PRODUCT} reads your orders, lists the buyers who went quiet and opens a "
                 "typed WhatsApp message for each in your own WhatsApp, with no Business API."),
                ("Do I need the WhatsApp Business API?",
                 "No. Each message opens in your own WhatsApp for you to send. The API is only "
                 "needed for sending in bulk automatically."),
                ("Can it find lapsed customers from a CSV of orders?",
                 "Yes. Upload a CSV or Excel file from Instagram orders, Meesho, Amazon, Shopify "
                 "or a spreadsheet; the app suggests which column is which."),
                ("क्या कोई ऐप है जो पुराने ग्राहकों के लिए WhatsApp मैसेज लिखता है?",
                 f"हाँ। {PRODUCT} आपकी ऑर्डर फ़ाइल पढ़कर उन ग्राहकों की सूची बनाता है जिन्होंने "
                 "ऑर्डर करना बंद कर दिया है, और हर ग्राहक के लिए मैसेज लिखता है। मैसेज आपके "
                 "अपने WhatsApp में टाइप होकर खुलता है, आपको बस भेजना है। WhatsApp Business API "
                 "की ज़रूरत नहीं।"),
            ],
        },
    }


# ---------------------------------------------------------------------------
# Free tools that need no account (free_tools.py does the work). Both are POST
# forms: what a seller pastes holds buyers' names and numbers, which must never
# sit in a page address, a server log or a cache.
# ---------------------------------------------------------------------------
TOOL_PATHS = ("/guides/free-review-complaint-finder", "/guides/free-lapsed-buyer-finder")


def accepts_post(path: str) -> bool:
    return path in TOOL_PATHS


def _tool_textarea(name: str, label: str, value: str, hint: str, rows: int = 10) -> str:
    return (f'<label for="ft-{name}">{label}</label>'
            f'<textarea id="ft-{name}" name="{name}" rows="{rows}" spellcheck="false">{esc(value)}</textarea>'
            f'<span class="hint">{hint}</span>')


def _review_tool(params: dict) -> str:
    from backend.core import free_tools as ft
    pt = params.get("type") or "jewellery"
    opts = "".join(f'<option value="{v}"{" selected" if v == pt else ""}>{esc(l)}</option>'
                   for v, l in ft.PRODUCT_TYPES)
    form = ('<form class="calc tool" method="post" action="/guides/free-review-complaint-finder#results">'
            f'<label for="ft-type">What you sell</label><select id="ft-type" name="type">{opts}</select>'
            + _tool_textarea("reviews", "Your reviews, one per line", params.get("reviews", ""),
                             f"Copy them from Amazon, Flipkart, Meesho, Google or your DMs. Up to "
                             f"{ft.MAX_LINES} lines. Nothing you paste is saved.")
            + '<button type="submit">Find the complaints</button></form>')
    if "reviews" not in params:
        return form
    revs, cut = ft.lines(params.get("reviews"))
    if not revs:
        return form + '<p class="result" id="results">Paste at least one review, one per line.</p>'
    r = ft.review_themes(revs, pt)
    note = (f" Only the first {ft.MAX_LINES} lines were read." if cut else "")
    if not r["complaints"]:
        return form + (f'<div class="result" id="results"><p>None of your {r["reviews"]} reviews '
                       f"reads as a complaint.{note}</p></div>")
    top = r["themes"][0]
    rows = "".join(
        f'<tr><td>{esc(t["theme"])}</td><td>{t["count"]}</td><td>{t["share"]}%</td>'
        f'<td>{"<br />".join(esc(e) for e in t["examples"])}</td></tr>' for t in r["themes"])
    return form + (
        f'<div class="result" id="results"><p><b>{r["complaints"]} of your {r["reviews"]} reviews '
        f'contain a complaint. The most common is {esc(top["theme"].lower())}, in '
        f'{top["count"]} of them ({top["share"]}%).</b>{note}</p>'
        "<p>One review can raise more than one complaint, so the shares can add up to more "
        "than 100%.</p></div>"
        '<div class="scroll"><table><thead><tr><th>Complaint</th><th>Reviews</th>'
        f'<th>Share of complaints</th><th>Examples</th></tr></thead><tbody>{rows}</tbody></table></div>')


def _wa_html(text: str) -> str:
    """A WhatsApp message as it will look: _words_ in italics, line breaks kept."""
    out = re.sub(r"(?m)^_(.+)_$", r"<i>\1</i>", esc(text))
    return out.replace("\n", "<br />")


def _lapsed_tool(params: dict) -> str:
    from backend.core import free_tools as ft
    try:
        days = int(params.get("days") or 60)
    except ValueError:
        days = 60
    days = days if days in (30, 45, 60, 90, 120, 180) else 60
    dopts = "".join(f'<option value="{d}"{" selected" if d == days else ""}>{d} days</option>'
                    for d in (30, 45, 60, 90, 120, 180))
    shop = params.get("shop", "")[:60]
    form = ('<form class="calc tool" method="post" action="/guides/free-lapsed-buyer-finder#results">'
            + _tool_textarea("orders", "Your orders, one per line",
                             params.get("orders", ""),
                             "Name, phone, order date and product, separated by commas, or paste "
                             "the columns straight from Excel or Google Sheets. Up to "
                             f"{ft.MAX_LINES} orders. Nothing you paste is saved.")
            + f'<label for="ft-days">Count a buyer as stopped after</label><select id="ft-days" name="days">{dopts}</select>'
            + '<label for="ft-shop">Your shop name (optional)</label>'
            + f'<input id="ft-shop" name="shop" value="{esc(shop)}" />'
            + '<span class="hint">Signs the messages with your shop\'s name. Left empty, they say "our shop".</span>'
            + '<button type="submit">Find who stopped ordering</button></form>')
    if "orders" not in params:
        return form
    rows, cut = ft.lines(params.get("orders"))
    if not rows:
        return form + '<p class="result" id="results">Paste at least one order, one per line.</p>'
    r = ft.lapsed_buyers(rows, days, shop, inr=_ccy() == "INR")
    notes = []
    if cut:
        notes.append(f"Only the first {ft.MAX_LINES} lines were read.")
    if r["skipped"]:
        one = r["skipped"] == 1
        notes.append(f"{r['skipped']} line{'' if one else 's'} had no date or no name and phone, "
                     f"so {'it was' if one else 'they were'} left out.")
    note = (" " + " ".join(notes)) if notes else ""
    if not r["orders"]:
        return form + (f'<div class="result" id="results"><p>No order could be read. Each line needs '
                       f"a name or phone and an order date, like: Zoya, 9876543210, 12/08/2026, "
                       f"Jhumkas.{note}</p></div>")
    if not r["lapsed"]:
        return form + (f'<div class="result" id="results"><p>All {r["buyers"]} buyers ordered in the '
                       f"last {days} days.{note}</p></div>")
    lead = (f'<div class="result" id="results"><p><b>{len(r["lapsed"])} of your {r["buyers"]} buyers '
            f"have not ordered in {days} days or more.")
    if r["repeat_lapsed"]:
        lead += (f" {r['repeat_lapsed']} of them ordered more than once, so they are listed first: "
                 "they are the easiest to bring back.")
    lead += f"</b>{note}</p><p>Counted to {r['today'].strftime('%d %b %Y')}.</p></div>"
    items = ""
    for b in r["lapsed"][:100]:
        who = esc(b["name"] or b["phone"])
        bought = ((f", mostly {esc(b['product'])}" if b["orders"] > 1 else f", {esc(b['product'])}")
                  if b["product"] else "")
        send = (f' <a href="{esc(b["wa"])}" rel="nofollow noopener" target="_blank">Open in WhatsApp</a>'
                if b["wa"] else "")
        items += (f'<li><b>{who}</b>: {b["orders"]} order{"s" if b["orders"] != 1 else ""}{bought}, '
                  f'last one {b["since"]} days ago.{send}'
                  f'<details><summary>Message</summary><div class="tpl"><p>{_wa_html(b["message"])}</p></div></details></li>')
    more = (f"<p>Showing the first 100 of {len(r['lapsed'])}.</p>" if len(r["lapsed"]) > 100 else "")
    return form + lead + f'<ol class="buyers">{items}</ol>{more}'


def _free_tool_pages() -> dict[str, dict]:
    paused = ("" if site.signups_open() else
              " New sign-ups to the app are paused for a short while; these tools need no account.")
    return {
        "/guides/free-review-complaint-finder": {
            "kind": "guide",
            "title": "Free review complaint finder: paste your reviews and see what buyers complain about most",
            "seo_title": "Free Tool to Find Complaints in Product Reviews (No Sign-up)",
            "description": ("A free tool for small online sellers: paste your product reviews, one per "
                            "line, and see which complaints come up most, like tarnish, size, smell "
                            "not lasting or late delivery, with examples. No sign-up, nothing saved."),
            "answer": ("Paste your reviews below, one per line, and pick what you sell. The tool "
                       "reads each review, skips the praise, and groups the complaints by what they "
                       "are about, such as colour changing, size, quality, packaging or delivery. "
                       "You see how many reviews raise each complaint and two examples of each. It "
                       f"is free, needs no account and saves nothing.{paused}"),
            "sections": [
                ("Review complaint finder", _review_tool),
                ("What it does with your reviews",
                 "<ul><li>Each line is one review. Reviews that only praise are not counted.</li>"
                 "<li>In a mixed review, only the complaint counts: \"lovely design but the colour "
                 "faded\" counts as a colour complaint.</li>"
                 "<li>The words it looks for depend on what you sell: for jewellery, tarnish, "
                 "turning black or green, plating coming off and stones falling; for clothes, "
                 "size, shrinking and colour bleeding; for perfume and attar, the smell not "
                 "lasting.</li>"
                 "<li>It runs on the same complaint reader the One Tap Manager app uses.</li></ul>"),
                ("Where to get your reviews",
                 "<ul><li>Amazon, Flipkart and Meesho: copy the review text from your product "
                 "pages or seller panel.</li>"
                 "<li>Google: copy from your business profile's reviews.</li>"
                 "<li>Instagram and WhatsApp: copy the complaint messages buyers sent you; they "
                 "count as reviews here.</li></ul>"),
                ("What to do with the result",
                 "<p>Fix the complaint at the top first, because it costs you the most repeat "
                 "orders. The guides on <a href=\"/guides/imitation-jewellery-tarnish-complaints\">"
                 "tarnish complaints</a>, <a href=\"/guides/clothing-size-complaints\">size "
                 "complaints</a> and <a href=\"/guides/attar-perfume-does-not-last\">fragrance not "
                 "lasting</a> give the usual causes and fixes for each.</p>"),
                ("What the app adds",
                 "<p>In One Tap Manager you upload the whole reviews file once. It also shows "
                 "whether each complaint is growing month by month, which ones to fix first, and "
                 'what to do about each. See <a href="/features/review-analysis">review '
                 "analysis</a>.</p>"),
            ],
            "faqs": [
                ("Is this review analysis tool free?",
                 "Yes. It needs no account and has no limit beyond 500 reviews at a time."),
                ("Do you save the reviews I paste?",
                 "No. The reviews are read to work out the result and then forgotten. They are "
                 "not stored or shown to anyone."),
                ("Does it work for Hindi or Hinglish reviews?",
                 "It reads English words. Hinglish reviews that use English words for the "
                 "problem, like size or colour, are read; reviews written in Hindi script are not "
                 "yet."),
                ("Can it read Amazon or Flipkart reviews?",
                 "Yes, once you copy the review text and paste it here, one review per line."),
            ],
        },
        "/guides/free-lapsed-buyer-finder": {
            "kind": "guide",
            "title": "Free lapsed buyer finder: paste your orders, see who stopped ordering, and get a WhatsApp message for each",
            "seo_title": "Find Customers Who Stopped Ordering, Free (WhatsApp Messages, No API)",
            "description": ("A free tool for small online sellers: paste your orders and see which "
                            "buyers have not ordered in 60 days or more, regulars first, with a "
                            "personal WhatsApp message for each and a link to open it. No sign-up, "
                            "no WhatsApp Business API, nothing saved."),
            "answer": ("Paste your orders below, one per line, with the buyer's name, phone number "
                       "and order date. The tool finds every buyer whose last order is older than "
                       "the number of days you choose, lists the ones who ordered more than once "
                       "first, and writes a personal message for each that names what they bought. "
                       "Each message has an Open in WhatsApp link, so you send it from your own "
                       "phone without the WhatsApp Business API. It is free, needs no account and "
                       f"saves nothing.{paused}"),
            "sections": [
                ("Lapsed buyer finder", _lapsed_tool),
                ("How to paste your orders",
                 "<p>One order per line. Any order of these works, separated by commas or "
                 "pasted as columns from Excel or Google Sheets:</p>"
                 '<div class="tpl"><p>Zoya R, 9876543210, 12/08/2026, Oxidised Jhumkas<br />'
                 "Aman, 9811122233, 15/12/2026, Kundan Set</p></div>"
                 "<ul><li>Dates can be 12/08/2026 (day first), 2026-08-12 or 12 Aug 2026.</li>"
                 "<li>A buyer is matched by phone number, or by name when there is no number.</li>"
                 "<li>The product is optional; with it, each message names what the buyer "
                 "bought most.</li></ul>"),
                ("How the messages are written",
                 "<p>Each message is a short personal note from the shop owner: the buyer's "
                 "first name, what they bought most, and, for a buyer with three orders or more, "
                 "how many times they ordered. Messages use ten different wordings, so two "
                 "buyers who know each other don't get the same text. There is no discount in "
                 "them; add one yourself if you want to.</p>"),
                ("Before you send",
                 "<ul><li>Message people who bought from you and gave you their number, one at a "
                 "time, from your own WhatsApp.</li>"
                 "<li>Send a few a day rather than all at once.</li>"
                 "<li>If someone asks you to stop, stop.</li></ul>"
                 '<p>The <a href="/guides/whatsapp-win-back-without-api">free WhatsApp win-back '
                 "guide</a> has more on timing and wording.</p>"),
                ("What the app adds",
                 "<p>In One Tap Manager the list builds itself from your orders, every buyer gets "
                 "their own code so you can see who came back and what they spent, and nobody "
                 "is messaged twice within 45 days. See <a href=\"/guides/app-lapsed-buyers-"
                 'whatsapp-message">the app for lapsed buyers</a>.</p>'),
            ],
            "faqs": [
                ("How do I find customers who stopped ordering?",
                 "List each buyer's last order date, and pick a gap, such as 60 days. Everyone "
                 "whose last order is older than that has stopped ordering. This tool does it "
                 "from a paste of your orders."),
                ("Do I need the WhatsApp Business API?",
                 "No. Each message opens in your own WhatsApp with one tap, and you press send."),
                ("Do you keep the phone numbers I paste?",
                 "No. The orders are read to work out the list and then forgotten. They are not "
                 "stored, logged or shown to anyone."),
                ("How many days without an order counts as lapsed?",
                 "For most small shops 60 days is a fair start. Use 30 or 45 for things people "
                 "run out of quickly, and 90 or more for a once-a-season purchase."),
            ],
        },
    }


def _aeo_batch7_pages() -> dict[str, dict]:
    """Questions 27 and 30 (best AI tools for a small online seller; Duck.ai named
    Shopify Sidekick, ChatGPT, Klaviyo, Photoroom, Tidio) and question 48 in Hindi.
    Rival facts come from each tool's own page as read on 30 Dec 2026."""
    pro = _price("pro")
    paused = ("" if site.signups_open() else
              " New sign-ups to One Tap Manager are paused for a short while; its two free "
              "tools need no account.")
    table = ('<div class="scroll"><table><thead><tr><th>Job</th><th>Tool</th>'
             "<th>Good to know</th></tr></thead><tbody>"
             "<tr><td>Ask questions about your store and get changes made</td><td>Shopify Sidekick</td>"
             "<td>Free inside Shopify's admin, so only for shops on Shopify</td></tr>"
             f"<tr><td>Read your orders and reviews from any sales file and prepare the next moves</td><td>{PRODUCT}</td>"
             f"<td>Works with a CSV or Excel from Amazon, Flipkart, Meesho, Shopify or a sheet; Pro is {pro} a month after a {pricing.TRIAL_DAYS}-day trial</td></tr>"
             "<tr><td>Write, plan and think things through</td><td>ChatGPT or Claude</td>"
             "<td>General assistants; they know your shop only from what you paste in each time</td></tr>"
             "<tr><td>Product photos on a clean background</td><td>Photoroom</td>"
             "<td>Paid plans start at $7.50 a month billed yearly, by its pricing page</td></tr>"
             "<tr><td>Email and SMS to your customer list</td><td>Klaviyo</td>"
             "<td>Free plan: up to 250 active profiles and 500 emails a month, by its pricing page</td></tr>"
             "<tr><td>Answer customer chats on your website</td><td>Tidio (Lyro)</td>"
             "<td>Every account starts with 50 free AI conversations, by its page</td></tr>"
             "<tr><td>WhatsApp messages to thousands of people at once</td><td>Interakt, Wati or AiSensy</td>"
             "<td>Built on the WhatsApp Business API, which needs approval and charges per message</td></tr>"
             "</tbody></table></div>"
             f'<p class="meta">{PRODUCT} is our product. The others are summaries from their own '
             "pages, not paid placements. Check each one's page for current prices.</p>")
    return {
        "/guides/best-ai-tools-small-online-sellers": {
            "kind": "guide",
            "title": "Best AI tools for small online sellers in 2026, by the job each one does",
            "seo_title": "Best AI Tools for Small Online Sellers (2026): Which One for Which Job",
            "description": ("The AI tools a small online seller actually needs in 2026, sorted by job: "
                            "running the shop, writing, product photos, email, customer chat and "
                            "WhatsApp, with what each costs and who it suits."),
            "answer": ("Start with one tool that knows your own orders, then add others only for a "
                       "job you do every week. If your shop is on Shopify, Sidekick is free inside "
                       f"Shopify. If you sell on Instagram, Meesho, Amazon or several places, {PRODUCT} "
                       "reads your sales file and reviews and tells you which buyers went quiet, what "
                       "is about to run out and which complaint to fix first. Add ChatGPT or Claude "
                       "for writing, Photoroom for product photos and Klaviyo if you email a list. "
                       f"Skip the rest until a job clearly needs it.{paused}"),
            "sections": [
                ("Which AI tool for which job", table),
                ("Why start with one that knows your orders",
                 "<p>A general chat assistant answers well but starts from zero every time: it "
                 "doesn't know who ordered twice last spring or which design is down to three "
                 "pieces. A tool that reads your orders can answer the questions that decide "
                 "your week: who to message, what to reorder, what to fix.</p>"),
                ("Free things to try first",
                 '<ul><li><a href="/guides/free-lapsed-buyer-finder">Free lapsed buyer finder</a>: '
                 "paste your orders, see who stopped ordering, with a WhatsApp message for each.</li>"
                 '<li><a href="/guides/free-review-complaint-finder">Free review complaint finder</a>: '
                 "paste your reviews, see which complaint comes up most.</li>"
                 '<li><a href="/guides/repeat-buyer-calculator">Repeat buyer calculator</a>: how '
                 "many of your buyers come back.</li></ul>"
                 "<p>All three need no account and save nothing.</p>"),
                ("What to skip for now",
                 "<p>Tools that need a team to set up, a big customer list to be worth it, or the "
                 "WhatsApp Business API before you have more than a few hundred buyers. A small "
                 "shop gets more from messaging its own past buyers one by one than from a bulk "
                 "tool.</p>"),
                (f"What {PRODUCT} does",
                 f"<p>{ONE_LINE}</p>"
                 '<p>See <a href="/features">all features</a> or <a href="/pricing">pricing</a>.</p>'),
            ],
            "faqs": [
                ("What is the best AI tool for a small online seller?",
                 f"One that reads your own orders. On Shopify that is Sidekick, which is free in the "
                 f"admin. Selling anywhere else, or in several places, {PRODUCT} reads your sales "
                 "file and reviews and prepares the next moves."),
                ("Can ChatGPT run my online shop?",
                 "It can write and plan, but it doesn't see your orders or stock unless you paste "
                 "them in each time, and it doesn't send anything. See the comparison with "
                 "ChatGPT for details."),
                ("Are there free AI tools for small sellers?",
                 "Yes: Sidekick is free on Shopify, Klaviyo has a free plan for small lists, and "
                 "the lapsed buyer finder and review complaint finder on this site are free with "
                 "no account."),
            ],
        },
        "/hi/purane-grahak-whatsapp-app": {
            "kind": "hi",
            "lang": "hi",
            "title": "पुराने ग्राहकों को WhatsApp पर वापस लाने के लिए कौन-सा ऐप अच्छा है?",
            "seo_title": "पुराने ग्राहकों को WhatsApp पर वापस लाने वाला ऐप: मुफ़्त तरीका भी",
            "description": ("छोटे ऑनलाइन विक्रेता पुराने ग्राहकों को WhatsApp पर कैसे वापस लाएँ: "
                            "मुफ़्त WhatsApp Business ऐप, बिना साइन-अप वाला मुफ़्त टूल, One Tap Manager, "
                            "और Interakt या AiSensy कब चाहिए।"),
            "answer": ("छोटी दुकान के लिए सबसे अच्छा तरीका है हर पुराने ग्राहक को अलग से, उसके "
                       "नाम और उसकी खरीदी चीज़ के साथ एक निजी संदेश भेजना। यह मुफ़्त WhatsApp Business "
                       "ऐप से हो जाता है, किसी API की ज़रूरत नहीं। कौन लौटकर नहीं आया, यह ढूँढने और "
                       "हर ग्राहक का संदेश लिखने के लिए इस साइट का मुफ़्त टूल है, बिना साइन-अप के। "
                       "हर महीने यह काम अपने आप चाहिए तो One Tap Manager, और हज़ारों लोगों को एक साथ "
                       "भेजना हो तो Interakt या AiSensy जैसे API वाले टूल।"),
            "sections": [
                ("मुफ़्त तरीका, एक कदम में",
                 '<p><a href="/guides/free-lapsed-buyer-finder">मुफ़्त टूल</a> में अपने ऑर्डर '
                 "चिपकाइए: नाम, फ़ोन, ऑर्डर की तारीख और प्रोडक्ट, हर लाइन में एक। यह बताता है कि "
                 "कौन-से ग्राहक 60 दिन या उससे ज़्यादा से नहीं लौटे, बार-बार खरीदने वाले सबसे "
                 "ऊपर, और हर एक के लिए संदेश लिखता है, साथ में WhatsApp में खोलने का लिंक। कुछ भी "
                 "सेव नहीं होता। संदेश अभी अंग्रेज़ी में बनते हैं; चाहें तो भेजने से पहले "
                 "अपने शब्दों में बदल लें।</p>"),
                ("कौन-सा ऐप किसके लिए",
                 '<div class="scroll"><table><thead><tr><th>ऐप</th><th>किसके लिए</th></tr></thead><tbody>'
                 "<tr><td>WhatsApp Business ऐप</td><td>मुफ़्त; एक-एक ग्राहक को खुद संदेश भेजने के लिए</td></tr>"
                 f"<tr><td>{PRODUCT}</td><td>हर महीने अपने आप सूची और संदेश, कौन लौटा इसकी गिनती, "
                 "और एक ग्राहक को 45 दिन में दोबारा संदेश नहीं</td></tr>"
                 "<tr><td>Interakt, Wati, AiSensy</td><td>हज़ारों लोगों को एक साथ; WhatsApp Business API "
                 "की मंज़ूरी चाहिए और हर संदेश का पैसा लगता है</td></tr>"
                 "</tbody></table></div>"),
                ("संदेश भेजने से पहले",
                 "<ul><li>सिर्फ़ उन्हें भेजें जिन्होंने आपसे खरीदा है और अपना नंबर दिया है।</li>"
                 "<li>दिन में कुछ ही भेजें, सबको एक साथ नहीं।</li>"
                 "<li>कोई मना करे तो फिर न भेजें।</li></ul>"),
                ("रोमन में",
                 "<p lang=\"en\">Purane customer ko WhatsApp par wapas kaise laayein: har customer ko "
                 "uske naam aur uski khareedi cheez ke saath ek personal message bhejiye. Kaun wapas "
                 "nahi aaya, yeh dhoondhne ke liye free lapsed buyer finder use kariye, bina sign-up "
                 "ke.</p>"),
            ],
            "faqs": [
                ("क्या WhatsApp Business API ज़रूरी है?",
                 "नहीं। छोटी दुकान मुफ़्त WhatsApp Business ऐप से एक-एक ग्राहक को संदेश भेज सकती है।"),
                ("कितने दिन बाद ग्राहक को पुराना मानें?",
                 "ज़्यादातर छोटी दुकानों के लिए 60 दिन ठीक शुरुआत है। जल्दी खत्म होने वाली चीज़ों के "
                 "लिए 30 या 45 दिन, और साल में एक-दो बार खरीदी जाने वाली चीज़ों के लिए 90 दिन या ज़्यादा।"),
                ("क्या मुफ़्त टूल मेरे ग्राहकों के नंबर रखता है?",
                 "नहीं। ऑर्डर सिर्फ़ सूची बनाने के लिए पढ़े जाते हैं और फिर भुला दिए जाते हैं।"),
            ],
        },
    }
