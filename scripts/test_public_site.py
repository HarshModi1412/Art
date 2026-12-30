"""The public website: who we are, what it costs, and what happens when sign-ups are closed.

Run: python scripts/test_public_site.py
"""
import os
import re
import sys
import tempfile

os.environ["CAFEX_DATA_DIR"] = tempfile.mkdtemp()
os.environ.setdefault("AUTOPLAN_SCHEDULER", "off")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import operator_test_env  # noqa: E402,F401  sign-ups are closed without it

from fastapi.testclient import TestClient  # noqa: E402

from backend import main  # noqa: E402
from backend.core import auth, commerce, geo, legal, pricing, public_site, sitebuilder  # noqa: E402

passed = failed = 0


def check(label, cond, extra=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"  ✓ {label}")
    else:
        failed += 1
        print(f"  ✗ {label}  <-- {str(extra)[:300]}")


FIELDS = {"LEGAL_NAME": "Test Operator", "BUSINESS_ADDRESS": "1 Test Street", "SUPPORT_EMAIL": "s@example.test",
          "SUPPORT_PHONE": "0000000000", "GRIEVANCE_NAME": "Test Officer", "GRIEVANCE_EMAIL": "g@example.test"}
for k in FIELDS:
    os.environ.pop(k, None)
os.environ.pop("PUBLIC_CONTACT_EMAIL", None)
c = TestClient(main.app)
EMAIL, INSTA = "onetapmanagerofficial@gmail.com", "https://www.instagram.com/onetapmanager/"


def page(path, region):
    c.cookies.clear()
    r = c.get(f"{path}?region={region}")
    assert r.status_code == 200, (path, region, r.status_code)
    return r.text


def words(html):
    html = re.sub(r"<!--.*?-->|<style.*?</style>|<script.*?</script>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


LEGAL = ["/legal"] + [f"/legal/{s}" for s in ("privacy", "terms", "refunds", "cookies", "acceptable-use", "grievance")]
# The two home pages keep their own older design (owner, 28 December 2026), so the
# shared header, footer and wording checks are for every other page.
HOMES = [("/", "us"), ("/in", "in")]
PAGES = HOMES + [(p, r) for p in geo.paths() + LEGAL for r in ("us", "in")]
HTML = {k: page(*k) for k in PAGES}

print("\n== on every page ==")
for (p, r), h in HTML.items():
    if (p, r) in HOMES:
        continue
    t = words(h)
    head, foot = h.split("<main")[0], h[h.rindex("<footer"):]
    problems = []
    for name, part in (("header", head), ("footer", foot)):
        if f"mailto:{EMAIL}" not in part or INSTA not in part:
            problems.append(f"no contact in {name}")
    if "region=in" not in head or "region=us" not in head:
        problems.append("no region switch")
    if '<details class="menu"' not in head or 'href="/pricing"' not in head or ('href="/hi"' not in head and not (p == "/hi" or p.startswith("/hi/"))):
        problems.append("no phone menu")
    for bad in ("{{", "—", "LTV", "not configured", "not finished", "salted", "billed monthly", "charged monthly",
                "free plan is free", "free account", "12,400", "family", "before tea", "7 person", "14 hour"):
        if bad.lower() in t.lower():
            problems.append(f"says {bad!r}")
    # "founder" alone would name a person; a seller's own message signed by the
    # founder of their shop (the win-back writer's sign-off) names nobody.
    # The lapsed buyer finder's script carries the seller's own sign-off
    # ("from the founder of <their shop>"), so scripts are left out here.
    visible = re.sub(r"<script>.*?</script>", "", h, flags=re.S)
    if re.search(r"\bharsh\b|\bfounder\b(?!,? (?:of )?(?:our|the|your|a|this) (?:shop|brand))", visible, re.I):
        problems.append("names a person")
    if re.search(r"border-radius:\s*(?:9{2,4}|[2-9]\d)px", h):
        problems.append("a pill shape")
    if "gradient(" in h:
        problems.append("a gradient")
    if r == "in" and "odoo" in t.lower() and p != "/compare/odoo":
        problems.append("Odoo in India")
    check(f"{p} ({r})", not problems, problems)

print("\n== one price story ==")
for (p, r) in (("/pricing", "us"), ("/pricing", "in"), ("/about", "us"), ("/about", "in")):
    t, ccy = words(HTML[(p, r)]), "INR" if r == "in" else "USD"
    check(f"{p} ({r}) shows both prices and the trial",
          all(pricing.price_label(pricing.PLANS[k], ccy) in t for k in ("pro", "promax") if k in pricing.PLANS)
          and "14" in t and "no free plan" in t.lower(), t[:80])
total = f"{pricing.stack_comparison()['typical_total_inr']:,}"
check("what separate apps cost is on /pricing", f"₹{total}" in words(HTML[("/pricing", "in")]), total)
check("extra credits are mentioned wherever rupee plans are, and nowhere in dollars",
      all("₹299" in words(HTML[(p, "in")]) for p in ("/pricing", "/about"))
      and "credits" not in words(HTML[("/pricing", "us")]))

print("\n== the audit ==")
for p in ("/legal/refunds",):
    t = words(HTML[(p, "in")])
    check(f"{p} states the refund the same way", public_site.audit_refund() in t, public_site.audit_refund())

home = HTML[("/in", "in")]
# December 2026: the India home sells the app, not the audit (his call: the
# audit framing read as low-value). The refunds page still covers past audits.
check("the India home no longer sells the audit",
      'id="audit"' not in home and "₹4,999" not in words(home))
check("it leads with the promise and the team",
      home.index("</header>") < home.index("Your shop's headquarters.") < home.index('id="team"'))
check("and gives a way to reach us", EMAIL in words(home) and "@onetapmanager" in words(home))
check("no marker is left unfilled on either home page", all("{{" not in HTML[k] for k in HOMES))
check("the audit is not on the US page", 'id="audit"' not in HTML[("/", "us")])
check("every link into /in from the other pages lands on something",
      all(f'id="{a}"' in home for h in HTML.values() for a in re.findall(r'href="/in#([\w-]+)"', h)))

print("\n== India goes to /in, and the switch wins ==")


def go(path, cookies=None, **headers):
    c.cookies.clear()
    r = c.get(path, headers={k.replace("_", "-"): v for k, v in headers.items()}, follow_redirects=False)
    return r


r = go("/", CF_IPCountry="IN")
check("a visitor in India is sent to /in", r.status_code == 302 and r.headers["location"] == "/in", r.headers)
check("and no cache keeps that for the next visitor",
      "no-store" in r.headers["cache-control"] and "CF-IPCountry" in r.headers["vary"])
check("the sign-up link survives", go("/?signup=1", CF_IPCountry="IN").headers["location"] == "/in?signup=1")
check("a US visitor stays", go("/", CF_IPCountry="US").status_code == 200)
check("a crawler with no country stays", go("/").status_code == 200)
check("choosing US from India works", go("/?region=us", CF_IPCountry="IN").status_code == 200)
check("and is remembered", c.get("/", headers={"CF-IPCountry": "IN"}, follow_redirects=False).status_code == 200)
c.cookies.clear()
c.get("/in", headers={"CF-IPCountry": "US"})
check("after /in, pricing is in rupees", "₹700" in c.get("/pricing", headers={"CF-IPCountry": "US"}).text)

print("\n== closed until the operator details are filled ==")
ACC = {"email": "new@example.test", "password": "pw12345678", "consent": {"terms": True, "privacy": True}}
r = c.post("/api/register", json=ACC)
check("no new account", r.status_code == 503 and EMAIL in r.text, r.text)
check("the home page shows the message, not the form",
      'id="suForm"' not in HTML[("/in", "in")] and "Sign-ups are paused" in HTML[("/in", "in")])
auth.register("old@example.test", "pw12345678")
r = c.post("/api/login", json={"email": "old@example.test", "password": "pw12345678"})
check("an existing account still logs in", r.status_code == 200, r.text)
H = {"Authorization": "Bearer " + r.json().get("token", "")}
r = c.post("/api/pay/create-order", json={"product": "pro"}, headers=H)
check("and cannot be charged", r.status_code == 503 and "paused" in r.text, r.text)
os.environ.update(FIELDS)
check("it opens by itself once all six are set", legal.ready() and public_site.signups_open())
check("the form is back", 'id="suForm"' in page("/in", "in"))
r = c.post("/api/register", json={**ACC, "password": "pw12345"})
check("a 7-character password is refused", r.status_code == 400 and "8 characters" in r.text, r.text)
r = c.post("/api/register", json={**ACC, "password": "pw123456"})
check("8 is enough", r.status_code == 200, r.text)

print("\n== the store connection form ==")
cat = str(commerce.catalog())
check("no developer words", not re.search(r"access token|custom app|Selling Partner|SP-API|LWA", cat), cat)
check("and an offer to do it together", cat.count("we set it up with you") >= 2)

print("\n== new addresses are never a shop's ==")
for seg in ("sample-audit", "practice-shop", "features"):
    check(f"'{seg}' is reserved", sitebuilder.handle_reserved(seg))

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
