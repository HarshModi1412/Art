"""
Storefront runtime — shopper accounts, cart pricing, orders, and the loop back
into the seller's own analytics.

Design decisions this file encodes:

  * Customers are PER STORE. A shopper who signs up on one seller's site is
    that seller's customer and nobody else's — their rows land in the seller's
    RFM / Win-Back modules like any other customer.
  * A shopper must be logged in to place an order (the seller asked for this).
    Sessions are tokens persisted on the seller's account so a server restart
    does not sign every shopper out.
  * The cart is priced SERVER-SIDE at checkout. Whatever the browser sends is
    treated as a list of (product_id, qty) intents, nothing more.
  * Orders deduct stock from Product Management and, when the product is linked
    to inventory in Supply Management, consume those materials too — so EOQ and
    restock suggestions see real site demand.
  * Site orders are mirrored into the seller's Sales dataset as rows tagged
    channel="site", rebuilt idempotently on every change. The "My site" toggle
    in Listed Platforms is what includes or excludes them.
"""
from __future__ import annotations

import re
import secrets
import hashlib
import json

import pandas as pd

from backend.core import auth, products, sitebuilder, smart, store_payments, user_store

CUSTOMERS_KEY = "store_customers"
SESSIONS_KEY = "store_sessions"
ORDERS_KEY = "store_orders"
CHANNEL_KEY = "channel_toggles"

STATUSES = ["new", "confirmed", "packed", "shipped", "delivered", "cancelled"]
STATUS_LABELS = {
    "new": "New", "confirmed": "Confirmed", "packed": "Packed",
    "shipped": "Shipped", "delivered": "Delivered", "cancelled": "Cancelled",
}
# statuses whose revenue counts as real sales
SALES_STATUSES = {"new", "confirmed", "packed", "shipped", "delivered"}

_SESSION_LIMIT = 400          # trim the oldest tokens beyond this per store
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class StoreError(RuntimeError):
    """Message safe to show a shopper."""


def _now() -> str:
    # milliseconds, not seconds: two orders placed in the same second must still
    # sort in the order they were actually placed.
    return pd.Timestamp.now().isoformat(timespec="milliseconds")


def _norm_email(v) -> str:
    return str(v or "").strip().lower()


def _money(v) -> float:
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return 0.0


def _spreadsheet_safe(v):
    """Prevent a shopper-controlled cell becoming an Excel formula on export."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v


# =========================================================================
# customers
# =========================================================================
def _customers(seller: str) -> list[dict]:
    rows = user_store.get_key(seller, CUSTOMERS_KEY, []) or []
    return rows if isinstance(rows, list) else []


def _save_customers(seller: str, rows: list[dict]) -> None:
    user_store.set_key(seller, CUSTOMERS_KEY, rows)


def _public_customer(c: dict) -> dict:
    return {"id": c["id"], "name": c.get("name") or "", "email": c.get("email") or "",
            "phone": c.get("phone") or "", "address": c.get("address") or {},
            "guest": bool(c.get("guest")) and not c.get("password"),
            "created_at": c.get("created_at")}


def register(seller: str, email: str, password: str, name: str = "", phone: str = "") -> dict:
    seller, email = _norm_email(seller), _norm_email(email)
    if not _EMAIL_RE.match(email):
        raise StoreError("Enter a valid email address.")
    if len(password or "") < 6:
        raise StoreError("Use a password of at least 6 characters.")
    rows = _customers(seller)
    existing = next((c for c in rows if _norm_email(c.get("email")) == email), None)
    if existing and (existing.get("password") or ""):
        raise StoreError("An account with that email already exists here — log in instead.")
    if existing:
        # they ordered as a guest first; claiming the account keeps their orders
        existing["password"] = auth.hash_password(password)
        existing["password_set"] = True
        existing["guest"] = False
        if name and not existing.get("name"):
            existing["name"] = str(name).strip()[:80]
        if phone and not existing.get("phone"):
            existing["phone"] = re.sub(r"[^0-9+]", "", str(phone))[:16]
        _save_customers(seller, rows)
        return existing
    cust = {
        "id": secrets.token_hex(8),
        "email": email,
        "password": auth.hash_password(password),
        "password_set": True,
        "guest": False,
        "name": str(name or "").strip()[:80],
        "phone": re.sub(r"[^0-9+]", "", str(phone or ""))[:16],
        "address": {},
        "created_at": _now(),
    }
    rows.append(cust)
    _save_customers(seller, rows)
    return cust


def guest_customer(seller: str, name: str = "", phone: str = "",
                   email: str = "") -> dict:
    """Take the order first; make the account quietly afterwards.

    Forcing a first-time cash-on-delivery buyer to invent a password before
    they can pay is the single most expensive rule a small store can have. So
    a guest checkout creates — or reuses — a real customer record keyed on
    their phone number (the thing they must give us anyway for delivery), with
    no password set. They appear in the seller's RFM and Win-Back lists exactly
    like anyone else, and they can claim the account later by setting a
    password with the reset flow, which is why `password_set` is tracked.
    """
    seller = _norm_email(seller)
    phone_digits = re.sub(r"[^0-9+]", "", str(phone or ""))
    email = _norm_email(email)
    if len(re.sub(r"\D", "", phone_digits)) < 10:
        raise StoreError("Enter a valid 10-digit phone number.")

    rows = _customers(seller)
    match = None
    if email:
        match = next((c for c in rows if _norm_email(c.get("email")) == email), None)
    if not match:
        match = next((c for c in rows
                      if re.sub(r"\D", "", str(c.get("phone") or "")) ==
                         re.sub(r"\D", "", phone_digits)), None)
    if match:
        # A phone number is needed for delivery, not proof of account ownership.
        # Reusing a password-backed customer here would let anybody who knew a
        # shopper's phone receive a session for their account at checkout.
        if match.get("password"):
            raise StoreError("An account already uses that phone or email. Log in to place an order for it.")
        # a returning guest — keep their history, refresh what they just told us
        patch = {}
        if name and not match.get("name"):
            patch["name"] = str(name).strip()[:80]
        if email and not match.get("email"):
            patch["email"] = email
        if patch:
            match = update_customer(seller, match["id"], patch)
        return match

    cust = {
        "id": secrets.token_hex(8),
        "email": email,
        "password": "",
        "password_set": False,
        "guest": True,
        "name": str(name or "").strip()[:80],
        "phone": phone_digits[:16],
        "address": {},
        "created_at": _now(),
    }
    rows.append(cust)
    _save_customers(seller, rows)
    return cust


def login(seller: str, email: str, password: str) -> dict:
    seller, email = _norm_email(seller), _norm_email(email)
    rows = _customers(seller)
    cust = next((c for c in rows if _norm_email(c.get("email")) == email), None)
    if cust and not (cust.get("password") or ""):
        raise StoreError("You have ordered here as a guest but never set a password. "
                         "Use “Forgot password” and we will email you a link to set one.")
    if not cust or not auth.verify_password(password or "", cust.get("password") or ""):
        raise StoreError("Wrong email or password.")
    return cust


def _sessions(seller: str) -> dict:
    s = user_store.get_key(seller, SESSIONS_KEY, {}) or {}
    return s if isinstance(s, dict) else {}


def issue_token(seller: str, customer_id: str) -> str:
    seller = _norm_email(seller)
    token = secrets.token_urlsafe(24)
    sess = _sessions(seller)
    sess[token] = {"customer_id": customer_id, "at": _now()}
    if len(sess) > _SESSION_LIMIT:
        ordered = sorted(sess.items(), key=lambda kv: kv[1].get("at") or "")
        sess = dict(ordered[-_SESSION_LIMIT:])
    user_store.set_key(seller, SESSIONS_KEY, sess)
    return token


def customer_from_token(seller: str, token: str) -> dict | None:
    seller = _norm_email(seller)
    if not token:
        return None
    entry = _sessions(seller).get(token.strip())
    if not entry:
        return None
    return next((c for c in _customers(seller) if c["id"] == entry.get("customer_id")), None)


def revoke_token(seller: str, token: str) -> None:
    seller = _norm_email(seller)
    sess = _sessions(seller)
    if sess.pop((token or "").strip(), None) is not None:
        user_store.set_key(seller, SESSIONS_KEY, sess)


def update_customer(seller: str, customer_id: str, patch: dict) -> dict:
    seller = _norm_email(seller)
    rows = _customers(seller)
    out = None
    for c in rows:
        if c["id"] == customer_id:
            if "name" in patch:
                c["name"] = str(patch["name"] or "").strip()[:80]
            if "phone" in patch:
                c["phone"] = re.sub(r"[^0-9+]", "", str(patch["phone"] or ""))[:16]
            if "email" in patch:
                email = _norm_email(patch["email"])
                if email and not _EMAIL_RE.match(email):
                    raise StoreError("Enter a valid email address.")
                if email:
                    c["email"] = email
            if isinstance(patch.get("address"), dict):
                c["address"] = _clean_address(patch["address"])
            out = c
    if not out:
        raise StoreError("Account not found.")
    _save_customers(seller, rows)
    return out


def _clean_address(a: dict) -> dict:
    g = lambda k, n: str((a or {}).get(k) or "").strip()[:n]   # noqa: E731
    return {
        "line1": g("line1", 120), "line2": g("line2", 120), "city": g("city", 60),
        "state": g("state", 60), "pincode": re.sub(r"[^0-9]", "", str((a or {}).get("pincode") or ""))[:6],
        "landmark": g("landmark", 80),
    }


# =========================================================================
# cart pricing
# =========================================================================
def price_cart(seller: str, lines: list[dict], coupon: str = "") -> dict:
    """Server-side truth for a cart. `lines` is [{product_id, qty}].

    Unknown, unlisted and out-of-stock products are reported back rather than
    silently dropped, so the storefront can tell the shopper what changed.

    `coupon` is a Marketing Campaign code (backend/core/discounts.py). A code
    that does not apply never fails the cart: it comes back as `coupon_error`
    and the cart is priced without it, so a typo cannot block a sale."""
    seller = _norm_email(seller)
    site = sitebuilder.get_site(seller)
    c = site["commerce"]
    catalogue = {p["id"]: p for p in products.listed_products(seller)}

    items, issues = [], []
    for raw in (lines or [])[:60]:
        pid = str((raw or {}).get("product_id") or "").strip()
        vid = str((raw or {}).get("variant_id") or "").strip()
        try:
            qty = int(float((raw or {}).get("qty") or 0))
        except (TypeError, ValueError):
            qty = 0
        if qty <= 0:
            continue
        p = catalogue.get(pid)
        if not p:
            issues.append({"product_id": pid, "reason": "unavailable"})
            continue

        # A product with a variant matrix can only be bought one cell at a time
        # — a cart line naming no variant is a bug, not a default.
        variant = None
        if p.get("variants"):
            variant = products.get_variant(p, vid)
            if not variant:
                issues.append({"product_id": pid, "name": p["name"],
                               "reason": "choose_variant"})
                continue
            vid = variant["id"]
        else:
            vid = ""

        label = (variant or {}).get("label") or ""
        display = f"{p['name']} — {label}" if label else p["name"]

        avail = products.available_units(p, vid or None)
        if avail is not None and avail <= 0:
            issues.append({"product_id": pid, "variant_id": vid, "name": display,
                           "reason": "out_of_stock"})
            continue
        if avail is not None and qty > avail:
            issues.append({"product_id": pid, "variant_id": vid, "name": display,
                           "reason": "reduced", "available": avail})
            qty = avail
        unit = _money(products.variant_price(p, variant))
        line_mrp = products.variant_mrp(p, variant)
        items.append({
            "product_id": pid,
            "variant_id": vid,
            "variant_label": label,
            "sku": (variant or {}).get("sku") or p.get("sku") or "",
            # `name` stays the canonical product name so every downstream
            # roll-up (sales mirror, Supply recipes, analytics) keeps matching;
            # `display_name` is what a human reads.
            "name": p["name"],
            "display_name": display,
            "category": p.get("category") or "",
            "image_url": (variant or {}).get("image_url") or p.get("image_url") or "",
            "unit_price": unit,
            "mrp": _money(line_mrp) if line_mrp else None,
            "qty": qty, "line_total": _money(unit * qty),
            "unit_label": p.get("unit_label") or "",
        })

    subtotal = _money(sum(i["line_total"] for i in items))

    discount, coupon_code, coupon_error = 0.0, "", ""
    if str(coupon or "").strip() and items:
        from backend.core import discounts
        try:
            from backend.core import currency
            d = discounts.check(seller, coupon, subtotal,
                                symbol=currency.symbol(c.get("currency") or "INR") or "")
            discount, coupon_code = _money(d["amount"]), d["code"]
            discounts.track(seller, coupon_code, "applied")   # funnel: code used at checkout
        except discounts.DiscountError as e:
            coupon_error = str(e)
    # Everything below works on what the shopper actually pays for the goods.
    # Free-shipping thresholds read the pre-discount subtotal: a shopper who
    # filled their bag past the line should not lose free delivery for using
    # the code the shop sent them.
    goods = _money(subtotal - discount)
    ship = 0.0
    if items and c.get("shipping_fee"):
        free_above = _money(c.get("free_shipping_above"))
        if not free_above or subtotal < free_above:
            ship = _money(c["shipping_fee"])
    gst_pct = _money(c.get("gst_percent"))
    if gst_pct and not c.get("gst_inclusive", True):
        tax = _money(goods * gst_pct / 100.0)
    elif gst_pct:
        # prices already include GST — show the component, don't add it again
        tax = _money(goods - goods / (1 + gst_pct / 100.0))
    else:
        tax = 0.0
    added_tax = tax if (gst_pct and not c.get("gst_inclusive", True)) else 0.0
    total = _money(goods + ship + added_tax)

    return {
        "items": items, "issues": issues,
        "subtotal": subtotal, "shipping": ship,
        "discount": discount, "coupon": coupon_code, "coupon_error": coupon_error,
        "gst_percent": gst_pct, "gst_inclusive": bool(c.get("gst_inclusive", True)),
        "tax": tax, "total": total,
        "currency": c.get("currency") or "INR",
        "min_order": _money(c.get("min_order")),
        "free_shipping_above": _money(c.get("free_shipping_above")),
        "cod_enabled": bool(c.get("cod_enabled", True)),
        "online_enabled": bool(c.get("online_enabled")) and store_payments.connected(seller),
        "cod_advance": _money(c.get("cod_advance")),
        "cod_note": store_payments.describe(c),
        "upi_enabled": store_payments.upi_ready(c),
        "upi_id": store_payments.clean_upi(c.get("upi_id")) if store_payments.upi_ready(c) else "",
        "due": {
            "prepaid": store_payments.split_due(c, total, "prepaid"),
            "cod": store_payments.split_due(c, total, "cod"),
            "upi": store_payments.split_due(c, total, "upi"),
        },
    }


def cart_fingerprint(priced: dict, payment: str) -> str:
    """Stable server-side identity of the exact cart presented to Razorpay."""
    payload = {
        "payment": payment,
        "total": priced.get("total"),
        "coupon": priced.get("coupon") or "",
        "items": [{"product_id": i.get("product_id"), "variant_id": i.get("variant_id"),
                   "qty": i.get("qty"), "unit_price": i.get("unit_price")}
                  for i in priced.get("items") or []],
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


# =========================================================================
# orders
# =========================================================================
def _orders(seller: str) -> list[dict]:
    rows = user_store.get_key(_norm_email(seller), ORDERS_KEY, []) or []
    return rows if isinstance(rows, list) else []


def _save_orders(seller: str, rows: list[dict]) -> None:
    user_store.set_key(_norm_email(seller), ORDERS_KEY, rows)


def _next_order_no(seller: str) -> str:
    n = len(_orders(seller)) + 1
    return f"ORD-{pd.Timestamp.now():%y%m}-{n:04d}"


def place_order(seller: str, customer: dict, lines: list[dict],
                address: dict, payment: str = "cod", note: str = "",
                payment_ok: bool = False, payment_ref: str = "",
                coupon: str = "") -> dict:
    seller = _norm_email(seller)
    site = sitebuilder.get_site(seller)
    if not site.get("published"):
        raise StoreError("This store is not accepting orders right now.")

    priced = price_cart(seller, lines, coupon)
    if coupon and priced.get("coupon_error"):
        # The shopper saw a discounted total. Placing the order at full price
        # without saying so would be the one thing worse than refusing.
        raise StoreError(priced["coupon_error"] + " Remove the code to order at the full price.")
    if not priced["items"]:
        raise StoreError("Your cart is empty — nothing left in stock for these items.")
    if priced["min_order"] and priced["subtotal"] < priced["min_order"]:
        raise StoreError(f"Minimum order value is ₹{priced['min_order']:.0f}.")

    addr = _clean_address(address)
    if not addr["line1"] or not addr["city"] or not addr["pincode"]:
        raise StoreError("Address line, city and PIN code are required.")
    phone = re.sub(r"[^0-9+]", "", str((address or {}).get("phone") or customer.get("phone") or ""))
    if len(re.sub(r"\D", "", phone)) < 10:
        raise StoreError("Enter a valid 10-digit phone number.")

    pay = payment if payment in ("cod", "prepaid", "upi") else "cod"
    if pay == "upi" and not priced["upi_enabled"]:
        raise StoreError("This store does not take UPI payments right now.")
    if pay == "cod" and not priced["cod_enabled"]:
        raise StoreError("Cash on delivery is not available for this store.")
    if pay == "prepaid" and not priced["online_enabled"]:
        raise StoreError("This store is not set up to take online payments yet.")

    # What the shopper owed online, recomputed here from the server's own
    # prices — never from anything the browser sent.
    due = store_payments.split_due(site["commerce"], priced["total"], pay)
    if due["online"] > 0 and not payment_ok:
        raise StoreError("That payment did not go through, so the order was not placed.")

    order = {
        "id": secrets.token_hex(8),
        "order_no": _next_order_no(seller),
        "created_at": _now(),
        "updated_at": _now(),
        "status": "new",
        "payment": pay,
        "payment_status": ("to_check" if pay == "upi"
                           else "paid" if due["on_delivery"] <= 0 and due["online"] > 0
                           else "part_paid" if due["online"] > 0 else "pending"),
        "paid_online": due["online"],
        "due_on_delivery": due["on_delivery"],
        "payment_ref": str(payment_ref or "")[:64],
        # Paid by the shopper to the seller's own UPI ID; the seller confirms it.
        "upi_due": due.get("upi", 0.0),
        "customer_id": customer.get("id") or "",
        "customer_name": str((address or {}).get("name") or customer.get("name") or "").strip()[:80],
        "customer_email": _norm_email(customer.get("email")),
        "phone": phone[:16],
        "address": addr,
        "note": str(note or "").strip()[:300],
        "items": priced["items"],
        "subtotal": priced["subtotal"],
        "discount": priced.get("discount") or 0.0,
        "coupon": priced.get("coupon") or "",
        "shipping": priced["shipping"],
        "tax": priced["tax"],
        "gst_percent": priced["gst_percent"],
        "gst_inclusive": priced["gst_inclusive"],
        "total": priced["total"],
        "currency": priced["currency"],
        "history": [{"at": _now(), "status": "new", "by": "shopper"}],
    }

    if order["coupon"]:
        from backend.core import discounts
        try:
            discounts.redeem(seller, order["coupon"], priced["subtotal"],
                             order["order_no"], order["total"])
        except discounts.DiscountError as e:
            # used up by another order in the last few seconds
            raise StoreError(f"{e} Remove the code to order at the full price.")

    rows = _orders(seller)
    rows.append(order)
    _save_orders(seller, rows)

    _consume_stock(seller, order["items"], sign=-1)
    # Every order re-checks the raw materials it used: any whose days of
    # supply fell below 1.2 × lead time gets a purchase order drafted for the
    # Approval panel. Never raises — see replenish.after_order.
    try:
        from backend.core import replenish
        replenish.after_order(seller, order)
    except Exception:  # noqa: BLE001
        pass
    # remember the shopper's address for next time
    try:
        update_customer(seller, customer["id"], {"address": addr, "phone": phone,
                                                 "name": order["customer_name"]})
    except StoreError:
        pass
    sync_sales(seller)
    return order


def import_customer(seller: str, record: dict) -> None:
    """Add a shopper who joined where the shop is hosted, or update them. The
    record is complete, password hash included."""
    seller = _norm_email(seller)
    rows = _customers(seller)
    old = next((c for c in rows if c["id"] == record["id"]), None)
    if old is None:
        rows.append(dict(record))
    else:
        # An order carries the customer as they were when it was placed, which
        # must not undo a password they have set since.
        password = record.get("password") or old.get("password") or ""
        old.update(record, password=password, password_set=bool(password),
                   guest=not password)
    _save_customers(seller, rows)


def import_order(seller: str, order: dict, customer: dict) -> bool:
    """Save an order placed where the shop is hosted (the Android app's shops run
    on a web host, not on the phone). It was priced and checked there. False if it
    is here already, so handing one in twice is safe.

    The caller then runs import_stock for each line, and does what place_order does
    after that: replenish.after_order and sync_sales. They are apart so that a phone
    that loses its signal halfway can go on where it stopped (phone_shop.py)."""
    seller = _norm_email(seller)
    if get_order(seller, order["id"]):
        return False
    import_customer(seller, customer)
    if order.get("coupon"):
        from backend.core import discounts
        discounts.record_use(seller, order["coupon"], order["order_no"],
                             order["total"], order["discount"])
    rows = _orders(seller)
    rows.append(order)
    _save_orders(seller, rows)
    return True


def import_stock(seller: str, item: dict, was: int | None) -> None:
    """Take one line of an imported order out of stock. `was` is what
    products.stock_of said before the first try: any other number now means that
    a try was saved although its answer got lost. Raises when it can't be saved."""
    seller = _norm_email(seller)
    which = item["product_id"], item.get("variant_id") or None
    if products.stock_of(seller, *which) == was:
        products.adjust_stock(seller, which[0], -int(item["qty"]), variant_id=which[1])
    _consume_materials(seller, [item], sign=-1)


def _consume_stock(seller: str, items: list[dict], sign: int = -1) -> None:
    """Move product stock and, where a product is linked to inventory in Supply
    Management, the materials behind it. Never raises — a stock-keeping problem
    must not lose an order that a shopper already placed."""
    for it in items:
        try:
            products.adjust_stock(seller, it["product_id"], sign * int(it["qty"]),
                                  variant_id=it.get("variant_id") or None)
        except Exception:  # noqa: BLE001
            pass
    _consume_materials(seller, items, sign)


def _consume_materials(seller: str, items: list[dict], sign: int = -1) -> None:
    from backend.core import supply
    try:
        maps = supply.get_maps(seller)
    except Exception:  # noqa: BLE001
        return
    if not maps:
        return
    by_product: dict[str, list[dict]] = {}
    for m in maps:
        by_product.setdefault(str(m.get("product") or "").strip().lower(), []).append(m)
    for it in items:
        for m in by_product.get(str(it["name"]).strip().lower(), []):
            try:
                qty = float(m.get("qty_per_unit") or 0) * int(it["qty"])
                if qty <= 0:
                    continue
                item = next((i for i in supply.get_inventory(seller)
                             if i.get("id") == m.get("inventory_id")), None)
                if not item:
                    continue
                updated = dict(item)
                cur = float(updated.get("current_stock") or 0)
                updated["current_stock"] = max(0.0, cur + sign * qty)
                supply.upsert_item(seller, updated)
            except Exception:  # noqa: BLE001
                continue


def set_status(seller: str, order_id: str, status: str, by: str = "seller",
               reason: str = "") -> dict:
    seller = _norm_email(seller)
    if status not in STATUSES:
        raise StoreError("Unknown status.")
    rows = _orders(seller)
    order = next((o for o in rows if o["id"] == order_id), None)
    if not order:
        raise StoreError("Order not found.")
    was = order["status"]
    if was == status:
        return order
    order["status"] = status
    order["updated_at"] = _now()
    entry = {"at": _now(), "status": status, "by": by}
    if status == "cancelled":
        # Captured at the moment of cancelling, because asking later never
        # happens and a reason breakdown with no reasons is worthless. The
        # stage is derivable from the history, so only the reason is stored.
        order["cancel_reason"] = str(reason or "").strip()[:40]
        order["cancelled_by"] = by
        order["cancelled_at"] = _now()
        if order["cancel_reason"]:
            entry["reason"] = order["cancel_reason"]
    order.setdefault("history", []).append(entry)
    if status == "delivered" and order.get("payment") == "cod":
        order["payment_status"] = "paid"
    _save_orders(seller, rows)

    # cancelling puts the stock back; un-cancelling takes it out again
    if status == "cancelled" and was != "cancelled":
        _consume_stock(seller, order["items"], sign=+1)
        if order.get("coupon"):
            # the shopper did not get the order, so they get their code back
            try:
                from backend.core import discounts
                discounts.release(seller, order["coupon"], order.get("order_no") or "")
            except Exception:  # noqa: BLE001
                pass
    elif was == "cancelled" and status != "cancelled":
        _consume_stock(seller, order["items"], sign=-1)
    sync_sales(seller)
    if was == "cancelled" and status != "cancelled":
        # the stock left again, so this counts as an order placement
        try:
            from backend.core import replenish
            replenish.after_restore(seller, order)
        except Exception:  # noqa: BLE001
            pass
    return order


def confirm_upi_payment(seller: str, order_id: str, received: bool) -> dict:
    """The seller's answer to "did this UPI payment arrive?".

    Yes marks the order paid. No cancels it through set_status, which puts the
    stock back and records why. Only an order still waiting to be checked can be
    answered, so a double tap or a stale screen cannot flip a settled order."""
    seller = _norm_email(seller)
    rows = _orders(seller)
    order = next((o for o in rows if o["id"] == order_id), None)
    if not order:
        raise StoreError("Order not found.")
    if order.get("payment") != "upi" or order.get("payment_status") != "to_check":
        raise StoreError("This order is not waiting for a UPI payment check.")
    if not received:
        return set_status(seller, order_id, "cancelled", by="seller",
                          reason="Payment not received")
    order["payment_status"] = "paid"
    order["paid_online"] = order.get("upi_due") or order.get("total") or 0
    order["updated_at"] = _now()
    order.setdefault("history", []).append({"at": _now(), "status": order["status"],
                                            "by": "seller", "note": "UPI payment received"})
    _save_orders(seller, rows)
    return order


def get_orders(seller: str, status: str = "", customer_id: str = "") -> list[dict]:
    rows = _orders(seller)
    if status and status != "all":
        rows = [o for o in rows if o.get("status") == status]
    if customer_id:
        rows = [o for o in rows if o.get("customer_id") == customer_id]
    return sorted(rows, key=lambda o: o.get("created_at") or "", reverse=True)


def get_order(seller: str, order_id: str) -> dict | None:
    return next((o for o in _orders(seller) if o["id"] == order_id), None)


def order_stats(seller: str) -> dict:
    rows = _orders(seller)
    live = [o for o in rows if o.get("status") in SALES_STATUSES]
    revenue = _money(sum(_money(o.get("total")) for o in live))
    by_status = {s: 0 for s in STATUSES}
    for o in rows:
        by_status[o.get("status", "new")] = by_status.get(o.get("status", "new"), 0) + 1
    units = sum(int(i.get("qty") or 0) for o in live for i in o.get("items") or [])
    return {
        "orders": len(rows), "live_orders": len(live), "revenue": revenue,
        "units": units, "by_status": by_status,
        "customers": len(_customers(seller)),
        "aov": _money(revenue / len(live)) if live else 0.0,
    }


def orders_csv(seller: str) -> str:
    rows = []
    for o in get_orders(seller):
        for it in o.get("items") or []:
            rows.append({
                "order_no": o["order_no"], "date": o["created_at"], "status": o["status"],
                "customer": o.get("customer_name"), "email": o.get("customer_email"),
                "phone": o.get("phone"), "city": (o.get("address") or {}).get("city"),
                "pincode": (o.get("address") or {}).get("pincode"),
                "product": it.get("name"), "qty": it.get("qty"),
                "unit_price": it.get("unit_price"), "line_total": it.get("line_total"),
                "order_total": o.get("total"), "payment": o.get("payment"),
            })
    frame = pd.DataFrame(rows)
    for col in frame.columns:
        if frame[col].dtype == object:
            frame[col] = frame[col].map(_spreadsheet_safe)
    return frame.to_csv(index=False)


# =========================================================================
# channel toggles (Listed Platforms strip) + sales mirror
# =========================================================================
def channel_enabled(seller: str, channel: str = "site") -> bool:
    t = user_store.get_key(_norm_email(seller), CHANNEL_KEY, {}) or {}
    return bool(t.get(channel, True))


def set_channel(seller: str, channel: str, enabled: bool) -> dict:
    seller = _norm_email(seller)
    t = user_store.get_key(seller, CHANNEL_KEY, {}) or {}
    t[channel] = bool(enabled)
    user_store.set_key(seller, CHANNEL_KEY, t)
    if channel == "site":
        sync_sales(seller)
    return t


def site_sales_frame(seller: str) -> pd.DataFrame:
    """Site orders as canonical transaction rows, one row per order line."""
    rows = []
    for o in _orders(seller):
        if o.get("status") not in SALES_STATUSES:
            continue
        for it in o.get("items") or []:
            rows.append({
                "date": o.get("created_at"),
                "order_id": o.get("order_no"),
                "customer_id": o.get("customer_email") or o.get("phone") or o.get("customer_id"),
                "customer_name": o.get("customer_name") or "",
                "product": it.get("name") or "",
                "category": it.get("category") or "",
                # None, not "" -- the catalogue has no sub-category concept at
                # all, and analytics._dimension_col() only falls back to
                # "category" when the sub-category column is genuinely empty
                # (pandas .notna()). A blank STRING still counts as "present",
                # so it used to win the fallback and Sub-Category Analysis
                # grouped every storefront sale under one nameless bucket.
                "subcategory": None,
                "quantity": int(it.get("qty") or 0),
                "amount": _money(it.get("line_total")),
                "channel": "site",
                # a website order always has a phone and often an email, which
                # is what a Marketing Campaign needs to reach this shopper again
                "customer_phone": o.get("phone") or None,
                "customer_email": o.get("customer_email") or None,
            })
    df = pd.DataFrame(rows, columns=["date", "order_id", "customer_id", "customer_name",
                                     "product", "category", "subcategory", "quantity",
                                     "amount", "channel", "customer_phone", "customer_email"])
    if len(df):
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"])
    return df


def sync_sales(seller: str) -> int:
    """Rebuild the site's contribution to the seller's Sales dataset.

    Idempotent by construction: every existing channel="site" row is dropped
    first, then the current order book is written back. Uploaded and connector
    rows (channel missing or something else) are never touched. Returns the
    number of site rows now in the dataset."""
    seller = _norm_email(seller)
    try:
        existing = smart.load_sales(seller)
    except Exception:  # noqa: BLE001
        existing = None

    base = None
    if existing is not None and len(existing):
        base = existing.copy()
        if "channel" in base.columns:
            base = base[base["channel"].fillna("upload") != "site"]
        else:
            base["channel"] = "upload"

    site_df = site_sales_frame(seller) if channel_enabled(seller, "site") else pd.DataFrame()

    if base is None or not len(base):
        merged = site_df
    elif len(site_df):
        merged = pd.concat([base, site_df], ignore_index=True)
    else:
        merged = base

    if merged is None or not len(merged):
        # nothing left at all — clear rather than save an empty frame
        if existing is not None:
            smart.clear(seller, "sales")
        return 0

    meta = {"source": "site+uploads", "filename": "site orders + uploads"}
    smart.save_sales(seller, merged.reset_index(drop=True), meta, mode="replace", channel=None)
    return int(len(site_df))
