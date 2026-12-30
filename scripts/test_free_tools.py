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

print("\n== the browser version gives the same answer ==")
import json, subprocess, shutil
from backend.core.founder_voices import CTA_CHAT_NONE, VOICES
CASES = [
    (["Name,Phone,Date,Product", "Zoya R, 9876543210, 12/08/2026, Oxidised Jhumkas, Gold",
      "Zoya R, 9876543210, 02/10/2026, Oxidised Jhumkas", "Zoya R, 9876543210, 01/06/2026, Kundan Set",
      "Aman\t+91 98111 22233\t15 Sep 2026\tKundan Set - Red", "Priya S, 05 Sep 26, Pearl Studs",
      "Rahul, 2026-07-01, Silver Ring", "C102, 9812345678, Aug 3 2026", "junk line", "Neha, 31/02/2026, Ring"],
     60, "Zoya Jewels", True),
    (["Asha, 07900123456, 01-07-2026, Attar | 6 ml", "Asha, 07900123456, 01.08.2026, Attar | 6 ml",
      "Ben, 4155550101, 2026-09-01"] + [f"Buyer {i}, 98{i:08d}, 0{1 + i % 9}/0{1 + i % 8}/2026, Item {i % 4}" for i in range(30)],
     90, "", False),
]
node = shutil.which("node")
check("node is here to run the browser version", bool(node))
if node:
    js = open("backend/core/lapsed_finder.js", encoding="utf-8").read()
    voices = [{k: v[k] for k in ("open", "bought", "loyal", "none", "close") if k in v} for v in VOICES["winback"]]
    for n, (rows, days, shop, inr) in enumerate(CASES, 1):
        py = ft.lapsed_buyers(rows, days, shop, inr, today=date(2026, 12, 30))
        prog = ("var window={OTM_VOICES:%s,OTM_CTA:%s};var document={getElementById:function(){return null}};%s;"
                "var r=window.OTM_LAPSED.lapsed(%s,%d,%s,%s,new Date(Date.UTC(2026,11,30)));"
                "console.log(JSON.stringify({orders:r.orders,skipped:r.skipped,buyers:r.buyers,repeat:r.repeat,"
                "lapsed:r.lapsed.map(function(b){return [b.name,b.phone,b.orders,b.since,b.product,b.message,b.wa]})}))"
                % (json.dumps(voices), json.dumps(CTA_CHAT_NONE), js, json.dumps(rows), days, json.dumps(shop),
                   "true" if inr else "false"))
        out = json.loads(subprocess.run([node, "-e", prog], capture_output=True, text=True, check=True).stdout)
        want = {"orders": py["orders"], "skipped": py["skipped"], "buyers": py["buyers"], "repeat": py["repeat_lapsed"],
                "lapsed": [[b["name"], b["phone"], b["orders"], b["since"], b["product"], b["message"], b["wa"]]
                           for b in py["lapsed"]]}
        check(f"case {n}: same buyers, counts, messages and links ({len(want['lapsed'])} lapsed)", out == want,
              json.dumps([x for x in zip(out["lapsed"], want["lapsed"]) if x[0] != x[1]][:1])[:600] or (out, want))

print("\n== the pages ==")
c = TestClient(app)
before = {f: os.path.getmtime(f) for f in glob.glob("data/**/*", recursive=True) if os.path.isfile(f)}
g = c.get("/guides/free-lapsed-buyer-finder")
check("the lapsed buyer finder sends nothing: no post form", 'method="post"' not in g.text and 'id="lapsed-form"' in g.text)
check("it says plainly without scripts that it runs in the browser", "<noscript>" in g.text)
check("it has no address to send to", "fetch(" not in g.text and "XMLHttpRequest" not in g.text and "sendBeacon" not in g.text)
check("the lapsed buyer finder takes no post", c.post("/guides/free-lapsed-buyer-finder", data={"orders": "x"}).status_code == 405)
path, data, word = "/guides/free-review-complaint-finder", {"type": "clothes", "reviews": "Size runs small\nFabric tore"}, "contain a complaint"
g = c.get(path)
check(f"{path} opens with its form", g.status_code == 200 and 'method="post"' in g.text)
check(f"{path} is indexable before use", "index, follow" in g.text)
r = c.post(path, data=data, headers={"CF-IPCountry": "IN"})
check(f"{path} answers", r.status_code == 200 and word in r.text, r.status_code)
check(f"{path} answer is never cached", r.headers.get("cache-control") == "no-store")
check(f"{path} answer is never indexed", "noindex" in r.text and r.headers.get("x-robots-tag") == "noindex")
for p_ in ("/guides/free-lapsed-buyer-finder", path, "/guides/best-ai-tools-small-online-sellers", "/hi/purane-grahak-whatsapp-app"):
    check(f"{p_} has no em dash", "\u2014" not in c.get(p_).text)
after = {f: os.path.getmtime(f) for f in glob.glob("data/**/*", recursive=True) if os.path.isfile(f)}
pasted = [f for f in after if f not in before or after[f] != before[f]]
check("nothing pasted is written to disk", not any("Fabric tore" in open(f, errors="ignore").read() for f in pasted), pasted)
check("other guides take no form", c.post("/guides/repeat-buyer-calculator", data={"x": "1"}).status_code == 405)
check("a huge paste is refused", c.post(path, data={"reviews": "x" * 100000}).status_code == 413)

print(f"\n{P} passed, {F} failed")
sys.exit(1 if F else 0)
