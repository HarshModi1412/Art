"""The live server's once-per-deploy IndexNow ping (backend/core/indexnow.py).

Run: python scripts/test_indexnow_autoping.py   (prints "N passed, M failed")
Sends nothing: the network call is replaced.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.core import indexnow  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  ✓ {name}")
    else:
        failed += 1
        print(f"  ✗ {name}  <-- {detail}")


for k in ("INDEXNOW_KEY", "RENDER", "INDEXNOW_AUTOPING"):
    os.environ.pop(k, None)

check("off with no key", not indexnow.enabled())
os.environ["INDEXNOW_KEY"] = "abcdef0123456789abcdef0123456789"
check("off when not on Render, even with a key", not indexnow.enabled())
os.environ["RENDER"] = "true"
check("on, on Render with a key", indexnow.enabled())
os.environ["INDEXNOW_AUTOPING"] = "off"
check("INDEXNOW_AUTOPING=off wins", not indexnow.enabled())
os.environ.pop("INDEXNOW_AUTOPING")

check("no ping for the onrender.com address",
      indexnow.payload("https://one-tap-manager.onrender.com", ["/"]) is None)
check("no ping for localhost", indexnow.payload("http://localhost:8000", ["/"]) is None)
b = indexnow.payload("https://onetapmanager.com", ["/", "/about", "/about", "//evil.com/x", "x"])
check("sends only this host's own paths, once each",
      b and b["urlList"] == ["https://onetapmanager.com/", "https://onetapmanager.com/about"], b)
check("key location is on the same host",
      b and b["keyLocation"] == "https://onetapmanager.com/indexnow.txt" and b["host"] == "onetapmanager.com")

sent = []
indexnow.send = lambda body: sent.append(body) or "accepted"
indexnow._STARTED = False
check("starts once on a public host",
      indexnow.ensure_ping("https://onetapmanager.com", lambda: ["/", "/guides"], delay=0))
check("never twice in one process",
      not indexnow.ensure_ping("https://onetapmanager.com", lambda: ["/"], delay=0))
import time  # noqa: E402
for _ in range(50):
    if sent:
        break
    time.sleep(0.05)
check("the ping carried the pages", sent and sent[0]["urlList"][-1] == "https://onetapmanager.com/guides", sent)

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
