"""The synthetic plans and help articles. The same rows on every machine. None of it is real."""
from datetime import date

D = date.fromisoformat
HELP = "https://help.example.test/articles/{doc_id}?version={version}"


def _entitlement(customer_id, plan, seats, tier, limit, valid_from="2026-01-01", valid_to="2026-12-31"):
    return {"customer_id": customer_id, "plan": plan, "seats": seats, "support_tier": tier,
            "export_limit_per_day": limit, "valid_from": D(valid_from), "valid_to": D(valid_to)}


# export_limit_per_day: None is no limit, 0 is no exports. Customers not listed here have no record on purpose.
ENTITLEMENTS = [
    _entitlement("CUS-1042", "enterprise", 500, "priority", None),
    _entitlement("CUS-2210", "standard", 25, "standard", 10),
    _entitlement("CUS-0877", "standard", 25, "standard", 10),
    _entitlement("CUS-2356", "free", 3, "community", 0),
    _entitlement("CUS-1033", "standard", 25, "standard", 10),
    _entitlement("CUS-1126", "standard", 25, "standard", 10, valid_to="2026-11-01"),
    _entitlement("CUS-2951", "enterprise", 200, "priority", None, valid_to="2026-11-20"),
    _entitlement("CUS-1146", "standard", 25, "standard", 10),
    _entitlement("CUS-2197", "free", 3, "community", 0),
]


def _doc(doc_id, version, title, category, keywords, summary, effective, authority):
    return {"doc_id": doc_id, "version": version, "title": title, "category": category, "keywords": keywords,
            "summary": summary, "effective_date": D(effective), "authority": authority,
            "source_url": HELP.format(doc_id=doc_id, version=version)}


DOCUMENTS = [
    _doc("DOC-101", 1, "Exporting invoices to CSV", "data_export", "export,csv,invoice,invoices", "Open Billing, choose Export, pick CSV.", "2026-01-15", "runbook"),
    _doc("DOC-101", 2, "Exporting invoices to CSV", "data_export", "export,csv,invoice,invoices", "Open Billing, choose Export, pick CSV and a date range.", "2026-09-01", "runbook"),
    _doc("DOC-101", 3, "Exporting invoices to CSV", "data_export", "export,csv,invoice,invoices", "Exports now run in the background and arrive by email.", "2026-10-20", "runbook"),
    _doc("DOC-102", 1, "Export limits by plan", "data_export", "export,limit,plan", "Free: no exports. Standard: 10 a day. Enterprise: no limit.", "2026-03-01", "policy"),
    _doc("DOC-204", 1, "Single sign-on lockout steps", "login_access", "sso,sign-on,lockout,locked", "Ask the administrator to re-check the sign-on settings.", "2026-02-10", "runbook"),
    _doc("DOC-204", 2, "Single sign-on lockout steps", "login_access", "sso,sign-on,lockout,locked", "Re-check the sign-on settings, then reset the two locked users.", "2026-10-01", "runbook"),
    _doc("DOC-205", 1, "Resetting a password and resending an invite", "login_access", "password,reset,invite", "Use Users, then Resend invite.", "2026-04-01", "runbook"),
    _doc("DOC-310", 1, "Overage charges policy", "billing", "overage,charge,charges", "Usage above the plan is billed once a month at the posted rate.", "2026-03-01", "policy"),
    _doc("DOC-311", 1, "Reading your invoice", "billing", "invoice,tax,plan", "Each line shows the plan, the usage and the tax number.", "2026-05-01", "runbook"),
    _doc("DOC-410", 1, "Webhook authentication errors", "integrations", "webhook,401,token,sync", "A 401 means the token was rotated. Create a new one.", "2026-06-01", "runbook"),
]
