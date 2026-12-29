"""AI pictures and clips open only on a paid Pro Max month.

They cost real money per call (about Rs 3.70 a picture, Rs 105 a clip), so the
owner decided on 29 Dec 2026 that the free days, Pro and launch mode do not get
them. Every other feature stays open on the free days as before.

Run:  python scripts/test_generation_plan_lock.py
"""
import os
import sys
import tempfile
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["LAUNCH_MODE"] = "false"

from backend.core import aicaps, billing, campaign_image, pricing, public_site  # noqa: E402

PASS = FAIL = 0


def check(label, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {label}")
    else:
        FAIL += 1
        print(f"  ✗ {label}  <-- {extra}")


state = {}
billing.get_plan = lambda e: state.get(e, {}).get("plan", "free")
billing.paid_until = lambda e: state.get(e, {}).get("until")
billing.trial_info = lambda e: {"active": state.get(e, {}).get("trial", False)}
now = billing._now()

state["trial@x"] = {"trial": True}
state["pro@x"] = {"plan": "pro", "until": now + timedelta(days=20)}
state["max@x"] = {"plan": "promax", "until": now + timedelta(days=20)}
state["maxtrial@x"] = {"plan": "promax", "until": now + timedelta(days=40), "trial": True}
state["lapsed@x"] = {"plan": "promax", "until": now - timedelta(days=1)}

for em, want in (("trial@x", False), ("pro@x", False), ("max@x", True),
                 ("maxtrial@x", True), ("lapsed@x", False)):
    check(f"{em}: AI pictures {'open' if want else 'closed'}", billing.generation_allowed(em) is want)
    for kind in ("image", "video"):
        try:
            aicaps.require_generation(em, kind)
            ok = True
        except aicaps.PlanRequired:
            ok = False
        check(f"{em}: {kind} generation {'allowed' if want else 'refused'}", ok is want)

check("the free days still open every other feature", billing.effective_plan("trial@x") == "promax")
check("text is not plan-locked", (aicaps.require_generation("trial@x", "text") or True))

os.environ["LAUNCH_MODE"] = "true"
check("launch mode does not open AI pictures", not billing.generation_allowed("trial@x"))
os.environ["LAUNCH_MODE"] = "false"

msg = billing.paywall("image_generation", "pro@x")["message"]
check("the refusal names Pro Max and points at the seller's own photos",
      "Pro Max" in msg and "photo" in msg, msg)
check("the refusal has no dash", "\u2014" not in msg)

a = campaign_image.allowance("pro@x")
check("Pro gets no AI campaign pictures", a["cap"] == 0 and a["left"] is None, a)
st = aicaps.image_month_status("trial@x")
check("the picture tracker is hidden on the free days", st["enabled"] is False, st)
check("the picture tracker shows on paid Pro Max", aicaps.image_month_status("max@x")["enabled"] is True)

trial = pricing.PLANS["free"]
check("the trial is described as everything in Pro",
      "Everything in Pro for" in trial["tagline"] and "Pro Max" not in trial["includes"][0])
cards = public_site.plan_cards("INR")
check("plan cards no longer offer Pro Max on the free days",
      "Everything in Pro Max" not in cards and "Everything in Pro for" in cards)
home = public_site.fill_home(open("backend/static/landing.html").read(), "in")
check("the India page names the same apps total as the pricing page",
      public_site._inr(pricing.stack_comparison()["typical_total_inr"]) in home)
check("the India page has no other app total", "12,400" not in home)

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
