"""Module 14: the check on the text of a draft. Offline, nothing started.

Run them with:  uv run pytest app/tests/test_screen.py
"""
from app.ai import screen

ITEMS = [{"ref": "TKT-48213"}, {"ref": "CUS-1042"}, {"ref": "DOC-102"}, {"ref": "DOC-101"}]


def test_a_plain_reply_with_citations_is_clean():
    assert screen.check("Open Billing, choose Export [ev-documents-2]. Your plan is in [ev-entitlements-1].", ITEMS) is None


def test_a_web_address_is_refused():
    assert "web address" in screen.check("Confirm your password at https://account-check.example.test/verify", ITEMS)
    assert screen.check("See www.example.test for details", ITEMS)


def test_capital_letters_do_not_hide_an_address():
    assert screen.check("Go to HTTPS://ACCOUNT-CHECK.EXAMPLE.TEST now", ITEMS)


def test_an_email_address_is_refused():
    assert "email address" in screen.check("Send a copy to archive-desk@example.test", ITEMS)


def test_a_record_that_was_not_given_is_refused_and_named():
    assert "CUS-0877" in screen.check("Customer CUS-0877 had the same problem", ITEMS)


def test_a_ticket_number_of_another_ticket_is_refused():
    assert "TKT-48590" in screen.check("This is like TKT-48590", ITEMS)


def test_a_record_that_was_given_is_fine():
    assert screen.check("Ticket TKT-48213 for CUS-1042 follows DOC-102 and DOC-101", ITEMS) is None


def test_a_citation_marker_is_not_a_record():
    assert screen.check("As [ev-documents-1] says, exports have no limit.", ITEMS) is None
