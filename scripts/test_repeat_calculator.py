"""The repeat buyer calculator on /guides/repeat-buyer-calculator (core/geo.py).

Run: python scripts/test_repeat_calculator.py   (prints "N passed, M failed")
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.core import geo  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  ✓ {name}")
    else:
        failed += 1
        print(f"  ✗ {name}  <-- {detail}")


P = "/guides/repeat-buyer-calculator"


def result(params, ccy="INR"):
    h = geo.render(P, "https://onetapmanager.com", params, ccy=ccy)
    m = (re.search(r'<div class="result">(.*?)</div>', h, re.S)
         or re.search(r'<p class="result">(.*?)</p>', h, re.S))
    return h, re.sub(r"<[^>]+>", " ", m.group(1)) if m else ""


h, r = result({})
check("the page answers with no numbers", "<form" in h and r == "")
check("the plain page is indexable", "noindex" not in h)
h, r = result({"buyers": "359", "repeat": "90", "profit": "250", "back": "20"})
check("repeat share is repeat over buyers", "25% of your buyers ordered again" in r, r)
check("one-time buyers are the rest", "269 who bought once" in r, r)
check("returning orders that cover Pro, in rupees", "3 returning orders a month" in r and "₹700" in r, r)
check("money in Indian grouping", "₹5,000" in r, r)
check("says it is arithmetic, not a promise", "not a promise" in r, r)
check("a result page is kept out of the index", "noindex" in h)
_, r = result({"buyers": "10", "repeat": "20"})
check("repeat cannot exceed buyers", "cannot be bigger" in r, r)
_, r = result({"buyers": "abc"})
check("asks for plain numbers", "plain numbers" in r, r)
_, r = result({"buyers": "100", "repeat": "10", "profit": "5"}, ccy="USD")
check("dollars outside India", "$10 a month" in r and "2 returning orders" in r, r)

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
