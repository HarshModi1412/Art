"""Test-only operator details, so a test may create accounts and orders.

The site closes sign-ups and payments until the legal pages can say who runs it
(public_site.signups_open). Tests of everything behind the sign-up need it open,
so they import this before backend.main. The values are made up and end in
.test, which cannot exist as a real address. test_public_site.py covers the
closed state.
"""
import os

for _k, _v in {"LEGAL_NAME": "Test Operator", "BUSINESS_ADDRESS": "1 Test Street, Bengaluru 560001",
               "SUPPORT_EMAIL": "support@example.test", "SUPPORT_PHONE": "0000000000",
               "GRIEVANCE_NAME": "Test Officer", "GRIEVANCE_EMAIL": "grievance@example.test"}.items():
    os.environ.setdefault(_k, _v)
