"""Two free tools on the public site that need no account.

Both run on the same code the app uses, on text the visitor pastes into a form:

  * review_themes   reads pasted reviews and groups the complaints by what they
                    are about (complaints.py, the app's own theme engine).
  * lapsed_buyers   reads pasted orders and lists the buyers who stopped ordering,
                    with a personal message for each (campaign_writer.py, the
                    app's own writer).

Nothing is stored. The text arrives in a POST body, is worked on in memory and
the answer page is sent back with no-store. Paste limits keep one request small.
"""
from __future__ import annotations

import re
import urllib.parse
from collections import Counter, defaultdict
from datetime import date, datetime

from backend.core import campaign_writer, complaints, product_config

MAX_CHARS = 60_000
MAX_LINES = 500

PRODUCT_TYPES = [("jewellery", "Jewellery"), ("clothes", "Clothes"),
                 ("perfumes", "Perfume and attar"), ("generic", "Something else")]


def lines(text: str | None) -> tuple[list[str], bool]:
    """Non-empty lines of a paste, and whether the paste was cut to the limits."""
    raw = str(text or "")
    cut = len(raw) > MAX_CHARS
    out = [ln.strip() for ln in raw[:MAX_CHARS].splitlines() if ln.strip()]
    if len(out) > MAX_LINES:
        out, cut = out[:MAX_LINES], True
    return out, cut


# ---------------------------------------------------------------- reviews
def review_themes(reviews: list[str], product_type: str | None) -> dict:
    """Which complaints come up and how often, one review per line.

    A line counts as a complaint when the theme engine finds a complaint in it
    (praise clauses are skipped, so "lovely design but the colour faded" is a
    colour complaint), or when its wording is negative even though no theme
    matched; those go under "Something else"."""
    pt = product_type if product_type in {p for p, _ in PRODUCT_TYPES} else "generic"
    lex = product_config.complaint_lexicon(pt)
    counts: Counter = Counter()
    examples: dict[str, list[str]] = defaultdict(list)
    n_complaints = 0
    for text in reviews:
        themes = complaints._tag_complaint(text, lex)
        if not themes:
            clean = complaints._clean(text)
            if complaints.sentiment_score(clean) <= -0.05 or complaints._has_negative_cue(clean + " "):
                themes = ["Something else"]
        if not themes:
            continue
        n_complaints += 1
        for t in dict.fromkeys(themes):
            counts[t] += 1
            if len(examples[t]) < 2:
                examples[t].append(text[:180])
    rows = [{"theme": t, "count": c,
             "share": round(c / n_complaints * 100) if n_complaints else 0,
             "examples": examples[t]}
            for t, c in counts.most_common()]
    return {"reviews": len(reviews), "complaints": n_complaints, "themes": rows}


# ---------------------------------------------------------------- orders
_DIGITS = re.compile(r"\D")
_HEADER_WORDS = {"name", "customer", "phone", "mobile", "date", "order date", "product", "item"}


def _as_date(tok: str) -> date | None:
    t = tok.strip()
    if not re.search(r"\d", t) or len(_DIGITS.sub("", t)) >= 9:
        return None                      # a phone number is not a date
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%y",
                "%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y", "%d %b %y"):
        try:
            return datetime.strptime(t.replace(",", ""), fmt).date()
        except ValueError:
            continue
    return None


def parse_orders(rows: list[str]) -> tuple[list[dict], int]:
    """(orders, lines it could not read). One order per line: name, phone,
    date and, if there is one, the product, in any order, split by commas or
    tabs (a paste from Excel or Google Sheets comes with tabs)."""
    orders, skipped = [], 0
    for i, ln in enumerate(rows):
        parts = [p.strip() for p in (ln.split("\t") if "\t" in ln else ln.split(","))]
        parts = [p for p in parts if p]
        if i == 0 and parts and all(p.lower() in _HEADER_WORDS for p in parts):
            continue                     # a header row
        name = phone = product = ""
        when = None
        rest = []
        for p in parts:
            digits = _DIGITS.sub("", p)
            if not phone and 10 <= len(digits) <= 13 and len(digits) >= len(p.replace(" ", "")) - 2:
                phone = digits
            elif when is None and _as_date(p):
                when = _as_date(p)
            else:
                rest.append(p)
        if rest:
            name = rest[0]
            product = ", ".join(rest[1:])
        if when is None or not (name or phone):
            skipped += 1
            continue
        orders.append({"name": name, "phone": phone, "date": when, "product": product})
    return orders, skipped


def wa_number(digits: str, inr: bool) -> str:
    """A number wa.me accepts, or "" when the country code cannot be known.
    A bare 10-digit number is read as Indian only on the rupee version of the
    page, where the visitor is in India."""
    if len(digits) == 10:
        return "91" + digits if inr else ""
    if len(digits) == 11 and digits.startswith("0") and inr:
        return "91" + digits[1:]
    return digits if 11 <= len(digits) <= 13 else ""


def lapsed_buyers(rows: list[str], days: int, shop: str, inr: bool,
                  today: date | None = None) -> dict:
    today = today or date.today()
    orders, skipped = parse_orders(rows)
    by_buyer: dict[str, list[dict]] = defaultdict(list)
    for o in orders:
        key = o["phone"] or o["name"].lower()
        by_buyer[key].append(o)
    buyers = []
    for key, os_ in by_buyer.items():
        last = max(o["date"] for o in os_)
        names = [o["name"] for o in os_ if o["name"]]
        prods = Counter(o["product"] for o in os_ if o["product"])
        buyers.append({"name": names[-1] if names else "", "phone": os_[0]["phone"],
                       "orders": len(os_), "last": last, "since": (today - last).days,
                       "product": campaign_writer.clean_product_name(
                           prods.most_common(1)[0][0]) if prods else ""})
    lapsed = [b for b in buyers if b["since"] >= days]
    lapsed.sort(key=lambda b: (-b["orders"], b["since"]))
    ctx = {"reason": "winback", "brand": shop.strip()[:60] or "our shop",
           "offer": {"kind": "none"}}
    for i, b in enumerate(lapsed):
        row = {"customer_name": b["name"], "product_display": b["product"],
               "frequency": b["orders"], "voice": i}
        b["message"] = campaign_writer.message_for(row, ctx)["message"]
        num = wa_number(b["phone"], inr)
        # Encoded as the browser's encodeURIComponent does, so both versions match.
        text = urllib.parse.quote(b["message"], safe="-_.!~*'()")
        b["wa"] = f"https://wa.me/{num}?text={text}" if num else ""
    return {"orders": len(orders), "skipped": skipped, "buyers": len(buyers),
            "lapsed": lapsed, "repeat_lapsed": sum(1 for b in lapsed if b["orders"] >= 2),
            "days": days, "today": today}
