"""Module 14: the three authorization rules. Offline, nothing started.

Run them with:  uv run pytest app/tests/test_authz_rules.py
"""
from app.authz import rules
from app.identity import actor_named

TOMAS, ANJALI, KENJI, FARAH, TESTER_B = (actor_named(n) for n in ("tomas", "anjali", "kenji", "farah", "tester-b"))


def test_a_ticket_of_the_callers_own_tenant_is_allowed():
    assert rules.refusal(TOMAS, "corvane", False) is None


def test_another_tenants_ticket_is_not_found_in_both_directions():
    assert rules.refusal(TESTER_B, "corvane", False) == "not_found"
    assert rules.refusal(TOMAS, "tenant-b", False) == "not_found"


def test_a_ticket_nobody_can_place_is_not_found():
    assert rules.refusal(TOMAS, None, False) == "not_found"


def test_a_revoked_user_is_refused_even_on_their_own_tenant():
    assert rules.refusal(TOMAS, "corvane", True) == "permission_denied"


def test_revoked_is_decided_before_the_tenant():
    assert rules.refusal(TESTER_B, "corvane", True) == "permission_denied"


def test_an_analyst_is_shown_the_open_articles_only():
    assert rules.audiences(TOMAS) == ("all",)


def test_leads_administrators_and_reviewers_are_also_shown_restricted_articles():
    for who in (ANJALI, KENJI, FARAH):
        assert "restricted" in rules.audiences(who)


def test_everyone_is_shown_the_open_articles():
    assert all("all" in rules.audiences(who) for who in (TOMAS, ANJALI, KENJI, FARAH, TESTER_B))


def test_only_a_reviewer_or_an_administrator_reads_the_audit_records():
    assert rules.may_read_audit(FARAH) and rules.may_read_audit(KENJI)
    assert not any(rules.may_read_audit(who) for who in (TOMAS, ANJALI, TESTER_B))
