"""
E-commerce order connectors — pull a seller's orders straight into the sales
dataset that powers all the analytics.

Two live integrations, chosen for the least setup effort for the seller:

  Shopify  — the owner creates a *custom app* in their Shopify admin
             (Settings -> Apps and sales channels -> Develop apps), grants it
             read_orders / read_products, and copies the Admin API access
             token. We call the REST Admin API with the X-Shopify-Access-Token
             header. No app review, no OAuth redirect, works in minutes.

  Amazon   — Selling Partner API. The seller registers a (self-authorised)
             SP-API app in Seller Central, which yields an LWA refresh token +
             client id/secret. We exchange the refresh token for a short-lived
             access token and call the Orders API with the x-amz-access-token
             header. AWS SigV4 request signing is no longer required.

Everything normalises to the canonical transaction schema so analytics,
RFM, menu engineering, etc. work unchanged:

    date, order_id, customer_id, customer_name, product, category,
    subcategory, quantity, amount
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

from backend.core import legal

CANONICAL = ["date", "order_id", "customer_id", "customer_name",
             "product", "category", "subcategory", "quantity", "amount"]

# Amazon region -> SP-API host
_AMZ_HOSTS = {
    "na": "https://sellingpartnerapi-na.amazon.com",
    "eu": "https://sellingpartnerapi-eu.amazon.com",
    "fe": "https://sellingpartnerapi-fe.amazon.com",
}
# a few common marketplaces (id -> region) for the picker / defaults
AMZ_MARKETPLACES = {
    "A21TJRUUN4KGV": {"label": "India (amazon.in)", "region": "eu"},
    "ATVPDKIKX0DER": {"label": "US (amazon.com)", "region": "na"},
    "A1F83G8C2ARO7P": {"label": "UK (amazon.co.uk)", "region": "eu"},
    "A1PA6795UKMFR9": {"label": "Germany (amazon.de)", "region": "eu"},
    "A2EUQ1WTGCTBG2": {"label": "Canada (amazon.ca)", "region": "na"},
    "A39IBJ37TRP1C6": {"label": "Australia (amazon.com.au)", "region": "fe"},
}


class CommerceError(RuntimeError):
    """Message safe to show the seller."""


# ---------------------------------------------------------
# Registry / metadata for the UI
# ---------------------------------------------------------
# Making these keys is the hardest step for a seller, and for new Shopify stores
# it changed in January 2026, so every form says a person will do it with them.
_WITH_YOU = ("Write to " + legal.contact_email() + " and we set it up with you. You can also "
             "skip this and upload your order export instead.")


def catalog() -> list[dict]:
    return [
        {
            "id": "shopify", "label": "Shopify", "icon": "bag",
            "fields": [
                {"key": "shop_domain", "label": "Store domain", "placeholder": "your-store.myshopify.com"},
                {"key": "access_token", "label": "Private key from Shopify", "placeholder": "shpat_…", "secret": True},
            ],
            "help": "This key lets us read your orders and products and nothing else. If you already have "
                    "one, it starts with shpat_ and is in Shopify under Settings, Apps and sales channels, "
                    "Develop apps. No key? " + _WITH_YOU,
        },
        {
            "id": "woocommerce", "label": "WooCommerce", "icon": "grid",
            "fields": [
                {"key": "store_url", "label": "Store URL", "placeholder": "https://yourstore.com"},
                {"key": "consumer_key", "label": "Consumer key", "placeholder": "ck_…", "secret": True},
                {"key": "consumer_secret", "label": "Consumer secret", "placeholder": "cs_…", "secret": True},
            ],
            "help": "WordPress admin → WooCommerce → Settings → Advanced → REST API → Add key, "
                    "give it Read access, then copy the Consumer key and Consumer secret.",
        },
        {
            "id": "wix", "label": "Wix", "icon": "globe",
            "fields": [
                {"key": "api_key", "label": "API key", "placeholder": "IST.…", "secret": True},
                {"key": "site_id", "label": "Site ID", "placeholder": "xxxxxxxx-xxxx-xxxx-…"},
            ],
            "help": "Wix dashboard → Settings → Headless / API Keys → generate an API key with the "
                    "Wix Stores (Orders) permission, then copy the key and your Site ID.",
        },
        {
            "id": "amazon", "label": "Amazon", "icon": "package",
            "fields": [
                {"key": "refresh_token", "label": "Refresh key from Amazon", "placeholder": "Atzr|…", "secret": True},
                {"key": "lwa_client_id", "label": "App ID from Amazon", "placeholder": "amzn1.application-oa2-client…"},
                {"key": "lwa_client_secret", "label": "App secret from Amazon", "placeholder": "amzn1.oa2-cs…", "secret": True},
                {"key": "marketplace_id", "label": "Marketplace ID", "placeholder": "A21TJRUUN4KGV (India)"},
            ],
            "help": "These three keys let us read your Amazon orders. They are in Seller Central under "
                    "Apps and Services, Develop Apps. Amazon has to approve you first, which can take "
                    "time. " + _WITH_YOU,
        },
    ]


def _blank_needed(creds: dict, keys: list[str]) -> None:
    missing = [k for k in keys if not str(creds.get(k) or "").strip()]
    if missing:
        raise CommerceError("Missing: " + ", ".join(missing))


# ---------------------------------------------------------
# Shopify
# ---------------------------------------------------------
def _shop_host(domain: str) -> str:
    d = (domain or "").strip().replace("https://", "").replace("http://", "").strip("/")
    if not d:
        raise CommerceError("Enter your Shopify store domain.")
    if "." not in d:
        d = f"{d}.myshopify.com"
    return d


def shopify_test(creds: dict) -> dict:
    _blank_needed(creds, ["shop_domain", "access_token"])
    host = _shop_host(creds["shop_domain"])
    r = requests.get(f"https://{host}/admin/api/2024-07/shop.json",
                     headers={"X-Shopify-Access-Token": creds["access_token"]}, timeout=25)
    if r.status_code == 401:
        raise CommerceError("Shopify did not accept that key. Copy it again and paste the whole key.")
    if r.status_code == 404:
        raise CommerceError("We could not find that store. Check the store address.")
    if not r.ok:
        raise CommerceError(f"Shopify error {r.status_code}: {r.text[:200]}")
    shop = (r.json() or {}).get("shop", {})
    return {"account": shop.get("myshopify_domain") or host, "name": shop.get("name")}


def shopify_pull(creds: dict, start: datetime, end: datetime) -> pd.DataFrame:
    _blank_needed(creds, ["shop_domain", "access_token"])
    host = _shop_host(creds["shop_domain"])
    headers = {"X-Shopify-Access-Token": creds["access_token"]}
    url = f"https://{host}/admin/api/2024-07/orders.json"
    params = {
        "status": "any", "limit": 250,
        "created_at_min": start.astimezone(timezone.utc).isoformat(),
        "created_at_max": end.astimezone(timezone.utc).isoformat(),
    }
    rows: list[dict] = []
    pages = 0
    while url and pages < 40:  # safety cap: 40 * 250 = 10k orders
        r = requests.get(url, headers=headers, params=params if pages == 0 else None, timeout=30)
        if not r.ok:
            raise CommerceError(f"Shopify error {r.status_code}: {r.text[:200]}")
        orders = (r.json() or {}).get("orders", [])
        for o in orders:
            cust = o.get("customer") or {}
            cname = " ".join(x for x in [cust.get("first_name"), cust.get("last_name")] if x)
            for li in (o.get("line_items") or [{}]):
                qty = li.get("quantity") or 1
                price = float(li.get("price") or 0)
                rows.append({
                    "date": o.get("created_at"),
                    "order_id": o.get("name") or o.get("id"),
                    "customer_id": cust.get("id"),
                    "customer_name": cname or (o.get("email") or None),
                    "product": li.get("title") or "Shopify order",
                    "category": (li.get("product_type") or None),
                    "subcategory": (li.get("vendor") or None),
                    "quantity": qty,
                    "amount": round(price * qty, 2),
                })
        # pagination via Link header
        url = _shopify_next(r.headers.get("Link", ""))
        pages += 1
    if not rows:
        raise CommerceError("No Shopify orders in that date range.")
    return pd.DataFrame(rows)[CANONICAL]


def _shopify_next(link_header: str) -> str | None:
    for part in (link_header or "").split(","):
        if 'rel="next"' in part:
            s = part.find("<"); e = part.find(">")
            if s != -1 and e != -1:
                return part[s + 1:e]
    return None


# ---------------------------------------------------------
# Amazon SP-API
# ---------------------------------------------------------
def _amz_access_token(creds: dict) -> str:
    r = requests.post("https://api.amazon.com/auth/o2/token", data={
        "grant_type": "refresh_token",
        "refresh_token": creds["refresh_token"],
        "client_id": creds["lwa_client_id"],
        "client_secret": creds["lwa_client_secret"],
    }, timeout=25)
    if not r.ok:
        raise CommerceError(f"Amazon login failed ({r.status_code}): {r.text[:200]}")
    tok = (r.json() or {}).get("access_token")
    if not tok:
        raise CommerceError("Amazon did not return an access token — check the LWA credentials.")
    return tok


def _amz_host(creds: dict) -> str:
    mkt = (creds.get("marketplace_id") or "A21TJRUUN4KGV").strip()
    region = AMZ_MARKETPLACES.get(mkt, {}).get("region") or creds.get("region") or "eu"
    return _AMZ_HOSTS.get(region, _AMZ_HOSTS["eu"])


def amazon_test(creds: dict) -> dict:
    _blank_needed(creds, ["refresh_token", "lwa_client_id", "lwa_client_secret"])
    tok = _amz_access_token(creds)
    return {"account": "Amazon Seller", "token_ok": bool(tok),
            "marketplace": (creds.get("marketplace_id") or "A21TJRUUN4KGV")}


def amazon_pull(creds: dict, start: datetime, end: datetime) -> pd.DataFrame:
    _blank_needed(creds, ["refresh_token", "lwa_client_id", "lwa_client_secret"])
    mkt = (creds.get("marketplace_id") or "A21TJRUUN4KGV").strip()
    host = _amz_host(creds)
    token = _amz_access_token(creds)
    headers = {"x-amz-access-token": token, "accept": "application/json"}
    params = {
        "MarketplaceIds": mkt,
        "CreatedAfter": start.astimezone(timezone.utc).isoformat(),
        "CreatedBefore": end.astimezone(timezone.utc).isoformat(),
    }
    rows: list[dict] = []
    next_token = None
    pages = 0
    while pages < 40:
        p = dict(params)
        if next_token:
            p = {"MarketplaceIds": mkt, "NextToken": next_token}
        r = requests.get(f"{host}/orders/v0/orders", headers=headers, params=p, timeout=30)
        if r.status_code == 403:
            raise CommerceError("Amazon denied access (403) — the SP-API app needs the Orders role and authorisation.")
        if not r.ok:
            raise CommerceError(f"Amazon Orders error {r.status_code}: {r.text[:200]}")
        payload = (r.json() or {}).get("payload", {})
        for o in payload.get("Orders", []):
            total = (o.get("OrderTotal") or {})
            rows.append({
                "date": o.get("PurchaseDate"),
                "order_id": o.get("AmazonOrderId"),
                "customer_id": (o.get("BuyerInfo") or {}).get("BuyerEmail"),
                "customer_name": (o.get("BuyerInfo") or {}).get("BuyerName"),
                "product": "Amazon order",
                "category": o.get("SalesChannel"),
                "subcategory": o.get("OrderStatus"),
                "quantity": o.get("NumberOfItemsShipped") or o.get("NumberOfItemsUnshipped") or 1,
                "amount": float(total.get("Amount") or 0),
            })
        next_token = payload.get("NextToken")
        pages += 1
        if not next_token:
            break
    if not rows:
        raise CommerceError("No Amazon orders in that date range.")
    return pd.DataFrame(rows)[CANONICAL]


# ---------------------------------------------------------
# WooCommerce (WordPress REST API, consumer key + secret over HTTPS Basic auth)
# ---------------------------------------------------------
def _woo_base(url: str) -> str:
    u = (url or "").strip().rstrip("/")
    if not u:
        raise CommerceError("Enter your WooCommerce store URL.")
    if not u.startswith("http"):
        u = "https://" + u
    return u


def woocommerce_test(creds: dict) -> dict:
    _blank_needed(creds, ["store_url", "consumer_key", "consumer_secret"])
    base = _woo_base(creds["store_url"])
    r = requests.get(f"{base}/wp-json/wc/v3/orders",
                     params={"per_page": 1},
                     auth=(creds["consumer_key"], creds["consumer_secret"]), timeout=25)
    if r.status_code in (401, 403):
        raise CommerceError("WooCommerce rejected the keys — check the consumer key and secret "
                            "(and that the key has Read access).")
    if r.status_code == 404:
        raise CommerceError("WooCommerce REST API not found — check the store URL and that WooCommerce is installed.")
    if not r.ok:
        raise CommerceError(f"WooCommerce error {r.status_code}: {r.text[:200]}")
    return {"account": base.replace("https://", "").replace("http://", ""), "name": "WooCommerce store"}


def woocommerce_pull(creds: dict, start: datetime, end: datetime) -> pd.DataFrame:
    _blank_needed(creds, ["store_url", "consumer_key", "consumer_secret"])
    base = _woo_base(creds["store_url"])
    auth = (creds["consumer_key"], creds["consumer_secret"])
    rows: list[dict] = []
    page = 1
    while page <= 40:  # safety cap: 40 * 100 = 4k orders
        r = requests.get(f"{base}/wp-json/wc/v3/orders", auth=auth, timeout=30, params={
            "per_page": 100, "page": page, "orderby": "date", "order": "desc",
            "after": start.astimezone(timezone.utc).isoformat(),
            "before": end.astimezone(timezone.utc).isoformat(),
        })
        if not r.ok:
            raise CommerceError(f"WooCommerce error {r.status_code}: {r.text[:200]}")
        orders = r.json() or []
        if not orders:
            break
        for o in orders:
            bill = o.get("billing") or {}
            cname = " ".join(x for x in [bill.get("first_name"), bill.get("last_name")] if x)
            for li in (o.get("line_items") or [{}]):
                qty = li.get("quantity") or 1
                rows.append({
                    "date": o.get("date_created_gmt") or o.get("date_created"),
                    "order_id": o.get("number") or o.get("id"),
                    "customer_id": o.get("customer_id") or bill.get("email"),
                    "customer_name": cname or (bill.get("email") or None),
                    "product": li.get("name") or "WooCommerce order",
                    "category": None,
                    "subcategory": li.get("sku") or None,
                    "quantity": qty,
                    "amount": round(float(li.get("total") or 0) or (float(li.get("price") or 0) * qty), 2),
                })
        # WooCommerce reports the total pages in a response header.
        try:
            if page >= int(r.headers.get("X-WP-TotalPages") or page):
                break
        except (TypeError, ValueError):
            pass
        page += 1
    if not rows:
        raise CommerceError("No WooCommerce orders in that date range.")
    return pd.DataFrame(rows)[CANONICAL]


# ---------------------------------------------------------
# Wix (eCommerce Orders API, API key + site id)
# ---------------------------------------------------------
def _wix_headers(creds: dict) -> dict:
    return {"Authorization": creds["api_key"], "wix-site-id": creds["site_id"],
            "Content-Type": "application/json"}


def _wix_amount(node: dict) -> float:
    """Wix money objects vary: {amount}, {value}, or a bare string."""
    if not isinstance(node, dict):
        try:
            return float(node or 0)
        except (TypeError, ValueError):
            return 0.0
    for k in ("amount", "value"):
        if node.get(k) is not None:
            try:
                return float(node[k])
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def wix_test(creds: dict) -> dict:
    _blank_needed(creds, ["api_key", "site_id"])
    r = requests.post("https://www.wixapis.com/ecom/v1/orders/search",
                      headers=_wix_headers(creds),
                      json={"search": {"cursorPaging": {"limit": 1}}}, timeout=25)
    if r.status_code in (401, 403):
        raise CommerceError("Wix rejected the key — check the API key has the Stores (Orders) "
                            "permission and that the Site ID is correct.")
    if not r.ok:
        raise CommerceError(f"Wix error {r.status_code}: {r.text[:200]}")
    return {"account": creds["site_id"], "name": "Wix site"}


def wix_pull(creds: dict, start: datetime, end: datetime) -> pd.DataFrame:
    _blank_needed(creds, ["api_key", "site_id"])
    headers = _wix_headers(creds)
    rows: list[dict] = []
    cursor = None
    pages = 0
    while pages < 40:
        if cursor:
            body = {"search": {"cursorPaging": {"cursor": cursor}}}
        else:
            body = {"search": {
                "filter": {"createdDate": {
                    "$gte": start.astimezone(timezone.utc).isoformat(),
                    "$lte": end.astimezone(timezone.utc).isoformat()}},
                "cursorPaging": {"limit": 100}}}
        r = requests.post("https://www.wixapis.com/ecom/v1/orders/search",
                          headers=headers, json=body, timeout=30)
        if not r.ok:
            raise CommerceError(f"Wix error {r.status_code}: {r.text[:200]}")
        data = r.json() or {}
        orders = data.get("orders") or []
        for o in orders:
            buyer = o.get("buyerInfo") or {}
            contact = ((o.get("billingInfo") or {}).get("contactDetails")) or {}
            cname = " ".join(x for x in [contact.get("firstName"), contact.get("lastName")] if x)
            total = _wix_amount((o.get("priceSummary") or {}).get("total") or {})
            items = o.get("lineItems") or [{}]
            for li in items:
                pname = li.get("productName")
                if isinstance(pname, dict):
                    pname = pname.get("original") or pname.get("translated")
                qty = li.get("quantity") or 1
                amt = _wix_amount(li.get("totalPriceAfterTax") or li.get("price") or {})
                rows.append({
                    "date": o.get("createdDate") or o.get("_createdDate"),
                    "order_id": o.get("number") or o.get("id"),
                    "customer_id": buyer.get("email") or buyer.get("contactId"),
                    "customer_name": cname or (buyer.get("email") or None),
                    "product": pname or "Wix order",
                    "category": None,
                    "subcategory": None,
                    "quantity": qty,
                    # fall back to splitting the order total across its lines
                    "amount": round(amt or (total / max(1, len(items))), 2),
                })
        cursor = (((data.get("pagingMetadata") or {}).get("cursors")) or {}).get("next")
        pages += 1
        if not cursor or not orders:
            break
    if not rows:
        raise CommerceError("No Wix orders in that date range.")
    return pd.DataFrame(rows)[CANONICAL]


# ---------------------------------------------------------
# Dispatch
# ---------------------------------------------------------
def test_connection(connector: str, creds: dict) -> dict:
    if connector == "shopify":
        return shopify_test(creds)
    if connector == "woocommerce":
        return woocommerce_test(creds)
    if connector == "wix":
        return wix_test(creds)
    if connector == "amazon":
        return amazon_test(creds)
    raise CommerceError(f"Unknown connector: {connector}")


# ---------------------------------------------------------
# Product reviews (feed Review Analytics)
# ---------------------------------------------------------
# Only platforms with an official reviews API. Shopify retired its own Product
# Reviews app and has no reviews API (reviews live in third-party apps such as
# Judge.me); Amazon's Selling Partner API does not expose customer reviews.
REVIEWS_SUPPORTED = {"woocommerce", "wix"}
REVIEW_COLUMNS = ["Review", "Rating", "Date", "Product", "Reviewer"]


def _strip_html(s) -> str:
    import html
    import re
    return html.unescape(re.sub(r"<[^>]+>", " ", str(s or ""))).strip()


def woocommerce_reviews(creds: dict, max_pages: int = 20) -> pd.DataFrame:
    """Approved product reviews from the WooCommerce REST API (wc/v3)."""
    _blank_needed(creds, ["store_url", "consumer_key", "consumer_secret"])
    base = _woo_base(creds["store_url"])
    auth = (creds["consumer_key"], creds["consumer_secret"])
    rows = []
    for page in range(1, max_pages + 1):
        r = requests.get(f"{base}/wp-json/wc/v3/products/reviews", auth=auth, timeout=30,
                         params={"per_page": 100, "page": page, "status": "approved"})
        if r.status_code in (401, 403):
            raise CommerceError("WooCommerce did not allow reading reviews with these keys.")
        if not r.ok:
            raise CommerceError(f"WooCommerce reviews error {r.status_code}: {r.text[:200]}")
        batch = r.json() or []
        for x in batch:
            text = _strip_html(x.get("review"))
            if not text:
                continue
            rows.append({"Review": text, "Rating": x.get("rating"),
                         "Date": x.get("date_created"), "Product": x.get("product_name") or "",
                         "Reviewer": x.get("reviewer") or ""})
        if len(batch) < 100:
            break
    return pd.DataFrame(rows, columns=REVIEW_COLUMNS)


def wix_reviews(creds: dict, max_pages: int = 20) -> pd.DataFrame:
    """Published reviews from the Wix Reviews API (needs the "Read reviews"
    permission on the API key)."""
    _blank_needed(creds, ["api_key", "site_id"])
    headers = _wix_headers(creds)
    rows, offset = [], 0
    for _ in range(max_pages):
        r = requests.post("https://www.wixapis.com/reviews/v1/reviews/query", headers=headers,
                          timeout=30, json={"query": {"paging": {"limit": 100, "offset": offset}}})
        if r.status_code in (401, 403):
            raise CommerceError("Wix did not allow reading reviews: give the API key the "
                                "'Read reviews' permission.")
        if not r.ok:
            raise CommerceError(f"Wix reviews error {r.status_code}: {r.text[:200]}")
        batch = (r.json() or {}).get("reviews") or []
        for x in batch:
            content = x.get("content") or {}
            text = " ".join(t for t in (content.get("title"), content.get("body")) if t).strip()
            if not text:
                continue
            rows.append({"Review": text, "Rating": content.get("rating"),
                         "Date": x.get("createdDate"), "Product": "",
                         "Reviewer": (x.get("author") or {}).get("authorName") or ""})
        if len(batch) < 100:
            break
        offset += 100
    return pd.DataFrame(rows, columns=REVIEW_COLUMNS)


def pull_reviews(connector: str, creds: dict) -> pd.DataFrame:
    if connector == "woocommerce":
        return woocommerce_reviews(creds)
    if connector == "wix":
        return wix_reviews(creds)
    raise CommerceError("not_supported")


def pull_orders(connector: str, creds: dict, days: int = 90) -> pd.DataFrame:
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=max(1, int(days)))
    if connector == "shopify":
        df = shopify_pull(creds, start, end)
    elif connector == "woocommerce":
        df = woocommerce_pull(creds, start, end)
    elif connector == "wix":
        df = wix_pull(creds, start, end)
    elif connector == "amazon":
        df = amazon_pull(creds, start, end)
    else:
        raise CommerceError(f"Unknown connector: {connector}")
    for col in CANONICAL:
        if col not in df.columns:
            df[col] = None
    return df[CANONICAL]
