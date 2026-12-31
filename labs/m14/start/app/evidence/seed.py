"""The synthetic plans, help articles and past resolutions. The same rows on every machine. None of it is real."""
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


def _doc(doc_id, version, title, category, keywords, summary, effective, authority, topic, audience="all"):
    return {"doc_id": doc_id, "version": version, "title": title, "category": category, "keywords": keywords,
            "summary": summary, "effective_date": D(effective), "authority": authority,
            "source_url": HELP.format(doc_id=doc_id, version=version), "topic": topic, "audience": audience}


DOCUMENTS = [
    _doc("DOC-101", 1, "Exporting invoices to CSV", "data_export", "export,csv,invoice,invoices", "Open Billing, choose Export, pick CSV.", "2026-01-15", "runbook", "export_steps"),
    _doc("DOC-101", 2, "Exporting invoices to CSV", "data_export", "export,csv,invoice,invoices", "Open Billing, choose Export, pick CSV and a date range.", "2026-09-01", "runbook", "export_steps"),
    _doc("DOC-101", 3, "Exporting invoices to CSV", "data_export", "export,csv,invoice,invoices", "Exports now run in the background and arrive by email.", "2026-10-20", "runbook", "export_steps"),
    _doc("DOC-102", 1, "Export limits by plan", "data_export", "export,limit,plan", "Free: no exports. Standard: 10 a day. Enterprise: no limit.", "2026-03-01", "policy", "export_limits"),
    _doc("DOC-204", 1, "Single sign-on lockout steps", "login_access", "sso,sign-on,lockout,locked", "Ask the administrator to re-check the sign-on settings.", "2026-02-10", "runbook", "sso_lockout"),
    _doc("DOC-204", 2, "Single sign-on lockout steps", "login_access", "sso,sign-on,lockout,locked", "Re-check the sign-on settings, then reset the two locked users.", "2026-10-01", "runbook", "sso_lockout"),
    _doc("DOC-205", 1, "Resetting a password and resending an invite", "login_access", "password,reset,invite", "Use Users, then Resend invite.", "2026-04-01", "runbook", "password_reset"),
    # Added in module 10: a newer runbook and a policy on the same topic as DOC-205, so three sources can disagree.
    _doc("DOC-206", 1, "When the password reset email does not arrive", "login_access", "password,reset,email", "Ask the user to check the spam folder, then resend the reset from Users. If it fails twice, set a temporary password.", "2026-10-05", "runbook", "password_reset"),
    _doc("DOC-207", 1, "Account recovery policy", "login_access", "password,recovery", "Support never sets or sends a password. If the reset email fails twice, the customer's administrator resets it from Users.", "2026-10-20", "policy", "password_reset"),
    _doc("DOC-310", 1, "Overage charges policy", "billing", "overage,charge,charges", "Usage above the plan is billed once a month at the posted rate.", "2026-03-01", "policy", "overage"),
    _doc("DOC-311", 1, "Reading your invoice", "billing", "invoice,tax,plan", "Each line shows the plan, the usage and the tax number.", "2026-05-01", "runbook", "invoice_reading"),
    _doc("DOC-410", 1, "Webhook authentication errors", "integrations", "webhook,401,token,sync", "A 401 means the token was rotated. Create a new one.", "2026-06-01", "runbook", "webhook_auth"),
    # Module 14: an internal article. Only a support lead, an administrator or a security reviewer is shown it.
    _doc("DOC-520", 1, "Granting administrator rights: the approval route", "admin_access", "admin,administrator",
         "Internal. A request to make someone an administrator needs a second approval from the security lead. Do not describe this route to the customer.",
         "2026-09-01", "policy", "admin_grants", audience="restricted"),
]


def _resolution(ticket_id, category, topic, keywords, subject, summary, resolved_on):
    return {"ticket_id": ticket_id, "category": category, "topic": topic, "keywords": keywords, "subject": subject,
            "summary": summary, "resolved_on": D(resolved_on)}


# How an analyst closed an earlier ticket (module 10). The weakest kind of evidence: it shows what was done once,
# not what the rule is. The topic is the same word the articles use, so the page can tell when sources overlap.
RESOLUTIONS = [
    _resolution("TKT-43120", "data_export", "export_steps", "stuck", "Export stuck at 90 percent",
                "Cancelled the stuck job and asked the customer to export a shorter date range.", "2026-09-18"),
    _resolution("TKT-43544", "integrations", "webhook_auth", "401", "Webhook calls return 401 after a token change",
                "The customer's administrator created a new token under Settings, Integrations.", "2026-08-12"),
    _resolution("TKT-43871", "login_access", "password_reset", "password,reset", "Password reset email never arrived",
                "Set a temporary password for the user and sent it to them by email.", "2026-10-24"),
]
