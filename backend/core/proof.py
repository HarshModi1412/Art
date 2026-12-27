"""The two things a visitor can check for themselves: a sample audit and the
practice shop.

There are no customer results to show yet, so nothing here pretends otherwise.
Both pages are worked out from data/sample_transactions.csv, the same 90 days of
made-up orders the app loads as its practice shop, and both say so at the top.
Every figure is computed from that file when the page is first asked for. None is
typed in, so none can drift from the data behind it.
"""
from __future__ import annotations

import os
from functools import lru_cache

from backend.core import public_site as site
from backend.core.public_site import esc, _inr

_CSV = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                    "data", "sample_transactions.csv")
QUIET_DAYS = 30
_SHOTS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "practice")


@lru_cache(maxsize=1)
def figures() -> dict:
    import pandas as pd
    d = pd.read_csv(_CSV)
    d["date"] = pd.to_datetime(d["date"])
    orders = (d.groupby("order_id")
              .agg(cid=("customer_id", "first"), name=("customer_name", "first"),
                   date=("date", "min"), value=("amount", "sum")).reset_index())
    end = orders["date"].max().normalize()
    start = orders["date"].min().normalize()
    c = orders.groupby("cid").agg(name=("name", "first"), orders=("order_id", "size"),
                                  spent=("value", "sum"), last=("date", "max"))
    c["quiet"] = (end - c["last"].dt.normalize()).dt.days
    fav = (d.groupby(["customer_id", "product"])["amount"].sum().reset_index()
           .sort_values(["amount", "product"], ascending=[False, True])
           .drop_duplicates("customer_id").set_index("customer_id")["product"])
    c["product"] = fav
    rep = c[c["orders"] > 1]
    gaps = (orders.sort_values("date").groupby("cid")["date"].diff().dt.days.dropna())
    quiet = rep[rep["quiet"] >= QUIET_DAYS].sort_values("spent", ascending=False)
    once = c[(c["orders"] == 1) & (c["quiet"] >= QUIET_DAYS)]
    sold = d.groupby("product")["amount"].sum().sort_values(ascending=False)

    def day(t):
        return f"{t.day} {t:%b %Y}"
    return {
        "start": day(start), "end": day(end), "days": int((end - start).days) + 1,
        "orders": len(orders), "customers": len(c), "sales": int(orders["value"].sum()),
        "average": round(float(orders["value"].mean())),
        "repeat": len(rep), "repeat_sales": int(rep["spent"].sum()),
        "repeat_share": round(100 * rep["spent"].sum() / orders["value"].sum()),
        "usual_gap": int(gaps.median()),
        "quiet": len(quiet), "quiet_spent": int(quiet["spent"].sum()),
        "once": len(once), "once_spent": int(once["spent"].sum()),
        "best": [(p, int(v)) for p, v in sold.head(5).items()],
        "rows": [{"name": r["name"], "orders": int(r["orders"]), "spent": int(r["spent"]),
                  "last": day(r["last"]), "quiet": int(r["quiet"]), "product": r["product"]}
                 for _, r in quiet.head(10).iterrows()],
    }


def _customers(rows: list[dict], full: bool) -> str:
    head = "<th>Customer</th><th>Orders</th><th>Last order</th>" + (
        "<th>Bought most</th>" if full else "") + "<th>Spent</th>"
    body = "".join(
        f"<tr><td>{esc(r['name'])}</td><td>{r['orders']}</td><td>{esc(r['last'])}</td>"
        + (f"<td>{esc(r['product'])}</td>" if full else "")
        + f"<td>{esc(_inr(r['spent']))}</td></tr>" for r in rows)
    return (f'<div class="scroll"><table class="money"><thead><tr>{head}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def audit_card() -> str:
    """The first lines of the sample audit, for a home page."""
    f = figures()
    return (f'<figure class="sheet"><figcaption><b>From the sample audit</b>'
            f"<span>Demo data</span></figcaption>"
            f'<p class="lead-fig">{f["quiet"]} repeat customers have not ordered for {QUIET_DAYS} days '
            f"or more. Together they had spent {esc(_inr(f['quiet_spent']))}.</p>"
            f"{_customers(f['rows'][:5], False)}"
            f'<p class="small"><a href="/sample-audit">Read the whole sample audit</a></p></figure>')


def _height(key: str) -> int:
    """The real height, read from the PNG header, so the page never jumps."""
    with open(os.path.join(_SHOTS, key + ".png"), "rb") as fh:
        return int.from_bytes(fh.read(24)[20:24], "big")


def shots() -> list[tuple[str, str, str]]:
    """(file, title, what it shows) for the screens that exist on disk."""
    want = [("home", "Today", "The home screen: what to do today, and the sales it was worked out from."),
            ("sales", "Sales", "What sold, what changed since last month and what to do about it."),
            ("customers", "Messages to past customers",
             "Pick who to write to and the offer. You see every message before it is sent."),
            ("products", "Kinds of product", "Which kinds of product bring in the money, and which do not.")]
    return [w for w in want if os.path.exists(os.path.join(_SHOTS, w[0] + ".png"))]


def practice_card() -> str:
    f = figures()
    s = shots()
    img = (f'<a href="/practice-shop"><img src="/static/practice/{s[0][0]}.png" width="1280" height="{_height(s[0][0])}" '
           f'loading="lazy" alt="The app open on the practice shop: {esc(s[0][2])}" /></a>') if s else ""
    return (f'<figure class="shot">{img}<figcaption>The app on its practice shop: {f["days"]} days of '
            f'demo sales, {f["orders"]} orders from {f["customers"]} customers. '
            f'<a href="/practice-shop">See more screens</a></figcaption></figure>')


# ---------------------------------------------------------------------------
# the pages (geo.py puts the header, footer and head around these)
# ---------------------------------------------------------------------------
_NOTE = ('<p class="answer">This page uses demo data. The orders and names come from the practice shop '
         "inside One Tap Manager. They are not a real store or a customer's result.</p>")


def _message(r: dict, text: str) -> str:
    return f'<div class="tpl"><p>{esc(text.format(name=r["name"].split()[0], product=r["product"]))}</p></div>'


def sample_audit_body() -> str:
    f = figures()
    r = f["rows"]
    mail = esc(site.audit_mailto())
    msgs = (_message(r[0], "Hi {name}, thank you for shopping with us. You bought the {product} from us "
                           "earlier. We have new pieces in the same style. Shall I send you photos?")
            + _message(r[1], "Hi {name}, it has been a while. Was everything all right with your {product}? "
                             "If anything was wrong with it, tell me and I will help.")
            + _message(r[2], "Hi {name}, we have the {product} in stock again. Would you like me to keep "
                             "one aside for you?"))
    best = "".join(f"<tr><td>{esc(p)}</td><td>{esc(_inr(v))}</td></tr>" for p, v in f["best"])
    return f"""<h1>Sample Repeat Customer Audit</h1>
{_NOTE}
<h2 id="summary">What we found</h2>
<div class="scroll"><table class="money"><tbody>
<tr><td>Period covered</td><td>{f['start']} to {f['end']}</td></tr>
<tr><td>Orders</td><td>{f['orders']}</td></tr>
<tr><td>Customers</td><td>{f['customers']}</td></tr>
<tr><td>Sales</td><td>{esc(_inr(f['sales']))}</td></tr>
<tr><td>Customers who ordered more than once</td><td>{f['repeat']}</td></tr>
<tr><td>Share of sales from those customers</td><td>{f['repeat_share']}%</td></tr>
<tr class="sum"><td>Repeat customers quiet for {QUIET_DAYS} days or more</td><td>{f['quiet']}</td></tr>
<tr class="sum"><td>What those {f['quiet']} had spent before</td><td>{esc(_inr(f['quiet_spent']))}</td></tr>
</tbody></table></div>
<p>In this shop a repeat customer usually orders again after about {f['usual_gap']} days. Someone who has been
quiet for {QUIET_DAYS} days is well past that, so {QUIET_DAYS} days is where this list starts. In your audit
the number comes from your own orders.</p>
<h2 id="who-to-write-to">Who to write to first</h2>
<p>The ten who had spent the most, out of {f['quiet']}. A real audit lists all of them.</p>
{_customers(r, True)}
<h2 id="messages">What to send them</h2>
<p>One message each, about something they bought. You send them from your own number or email, so the reply
comes to you. Three examples:</p>
{msgs}
<h2 id="bought-once">Customers who bought once</h2>
<p>Another {f['once']} people ordered once and have been quiet for {QUIET_DAYS} days or more. They had spent
{esc(_inr(f['once_spent']))}. Write to the repeat customers first: they already chose to come back once.</p>
<h2 id="best-sellers">What sells most</h2>
<div class="scroll"><table class="money"><thead><tr><th>Product</th><th>Sales in the period</th></tr></thead><tbody>{best}</tbody></table></div>
<h2 id="get-yours">Get this for your store</h2>
<p>The audit is for Indian Shopify brands. It costs {site.audit_price()}, the founding price, and takes
{site.AUDIT_DAYS} working days from the day we have your order export. We do not need a login to your store.</p>
<p>{esc(site.audit_refund())}</p>
<p><a class="cta btn btn-primary" href="{mail}">Email us about an audit</a></p>
<p class="small">Or write to {esc(site.contact_email())}, or message
<a href="{site.INSTAGRAM_URL}" rel="noopener" target="_blank">{site.INSTAGRAM_HANDLE}</a> on Instagram.</p>"""


def practice_shop_body(home: str) -> str:
    f = figures()
    figs = "".join(
        f'<h2 id="{k}">{esc(t)}</h2><p>{esc(what)}</p><figure class="shot">'
        f'<a href="/static/practice/{k}.png"><img src="/static/practice/{k}.png" width="1280" height="{_height(k)}" loading="lazy" '
        f'alt="{esc(t)} screen of the practice shop. {esc(what)}" /></a></figure>'
        for k, t, what in shots())
    return f"""<h1>The practice shop</h1>
<p class="answer">This is One Tap Manager running on demo data: {f['days']} days of made-up sales,
{f['orders']} orders from {f['customers']} customers, worth {esc(_inr(f['sales']))}. The screens below are
the real app. The shop is not.</p>
<p>Every account can load the same practice shop with one button, so you can try each screen before you
upload any orders of your own.</p>
<p>The app counts someone as slipping away by how often they usually order. The sample audit uses a fixed
{QUIET_DAYS} days, so its number is different.</p>
{figs}
<h2 id="try-it">Try it yourself</h2>
<p>Start the free trial, then choose the sample shop when the app asks for your sales.</p>
<p>{site.trial_link(home, "Start your free trial")}</p>
{site.paused_note()}"""
