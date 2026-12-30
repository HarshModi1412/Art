"""The two free tools on the public site: what they read, what they answer, and
that nothing a seller pastes is cached, indexed or written to disk."""
import os, sys, glob, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date
from fastapi.testclient import TestClient
from backend.main import app
from backend.core import free_tools as ft

P = F = 0
def check(name, ok, info=""):
    global P, F
    P, F = (P + 1, F) if ok else (P, F + 1)
    print(("  ✓ " if ok else "  ✗ ") + name + ("" if ok else f"  <-- {info}"))

print("== reading orders ==")
o, skipped = ft.parse_orders(["Name,Phone,Date,Product", "Zoya R, 9876543210, 12/08/2026, Jhumkas",
                              "Aman\t+91 98111 22233\t15 Dec 2026\tKundan Set", "no date here, 9999999999"])
check("header skipped, two orders read", len(o) == 2, o)
check("a line with no date is skipped", skipped == 1)
check("a phone is never read as a date", o[1]["phone"] == "919811122233" and o[1]["date"] == date(2026, 12, 15))
r = ft.lapsed_buyers(["Zoya, 9876543210, 12/08/2026, Jhumkas", "Zoya, 9876543210, 01/10/2026, Jhumkas",
                      "Aman, 9811122233, 25/12/2026, Set"], 60, "", True, today=date(2026, 12, 30))
check("only the buyer past the gap is listed", [b["name"] for b in r["lapsed"]] == ["Zoya"])
check("orders are counted per buyer", r["lapsed"][0]["orders"] == 2)
check("the message names what they bought", "Jhumkas" in r["lapsed"][0]["message"])
check("a 10-digit number gets India's code only in rupees", ft.wa_number("9876543210", True) == "919876543210"
      and ft.wa_number("9876543210", False) == "")
check("the message carries no discount", "%" not in r["lapsed"][0]["message"] and "code" not in r["lapsed"][0]["message"].lower())

print("\n== reading reviews ==")
t = ft.review_themes(["Earrings turned black in a week", "Beautiful, loved it", "Size runs small"], "jewellery")
check("praise is not a complaint", t["complaints"] == 2, t)
check("the themes are found", {x["theme"] for x in t["themes"]} >= {"Product Quality", "Sizing Issue"}, t)
check("pastes are capped", len(ft.lines("a\n" * 900)[0]) == ft.MAX_LINES)

print("\n== the pages ==")
c = TestClient(app)
before = {f: os.path.getmtime(f) for f in glob.glob("data/**/*", recursive=True) if os.path.isfile(f)}
for path, data, word in (("/guides/free-review-complaint-finder", {"type": "clothes", "reviews": "Size runs small\nFabric tore"}, "contain a complaint"),
                         ("/guides/free-lapsed-buyer-finder", {"days": "60", "orders": "Zoya, 9876543210, 12/08/2026, Jhumkas"}, "have not ordered")):
    g = c.get(path)
    check(f"{path} opens with its form", g.status_code == 200 and 'method="post"' in g.text)
    check(f"{path} is indexable before use", "index, follow" in g.text)
    r = c.post(path, data=data, headers={"CF-IPCountry": "IN"})
    check(f"{path} answers", r.status_code == 200 and word in r.text, r.status_code)
    check(f"{path} answer is never cached", r.headers.get("cache-control") == "no-store")
    check(f"{path} answer is never indexed", "noindex" in r.text and r.headers.get("x-robots-tag") == "noindex")
    check(f"{path} has no em dash", "—" not in g.text + r.text)
after = {f: os.path.getmtime(f) for f in glob.glob("data/**/*", recursive=True) if os.path.isfile(f)}
pasted = [f for f in after if f not in before or after[f] != before[f]]
check("nothing pasted is written to disk", not any("9876543210" in open(f, errors="ignore").read() for f in pasted), pasted)
check("other guides take no form", c.post("/guides/repeat-buyer-calculator", data={"x": "1"}).status_code == 405)
check("a huge paste is refused", c.post("/guides/free-lapsed-buyer-finder", data={"orders": "x" * 100000}).status_code == 413)

print(f"\n{P} passed, {F} failed")
sys.exit(1 if F else 0)
