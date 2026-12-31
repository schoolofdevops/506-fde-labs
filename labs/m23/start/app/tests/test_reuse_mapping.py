"""Map a record through a profile (module 22). Pure: nothing is running, no file is read.

map_record(record, profile)  (canonical, None) for a record the profile accepts, (None, (reason, detail)) for one it holds back

The two profiles are written out here, so the tests do not depend on the files you write. The Corvane cases pass with the function as it
was written for Corvane. The carrier cases pass only when the function reads its names from the profile.
"""
from app.reuse import profile
from app.reuse.mapping import map_record

CORVANE = profile.from_dict({
    "name": "corvane",
    "request": {"list_path": "/tickets", "items_key": "items", "next_key": "next_cursor", "cursor_param": "cursor", "limit_param": "limit",
                "since_param": "modified_since", "auth": "bearer", "page_size": 25, "base_url_env": "TICKETING_BASE_URL",
                "base_url_default": "http://127.0.0.1:8610", "token_env": "TICKETING_API_TOKEN"},
    "retry": {"max_retries": 3, "backoff_seconds": 0.5, "wait_cap_seconds": 10.0},
    "record": {"id_field": "id", "id_pattern": r"^TKT-\d{5}$", "title_field": "subject", "status_field": "status", "time_field": "modified_at",
               "created_field": "created_at", "time_format": "utc_z", "kind_field": "category", "account_field": "customer",
               "required": ["id", "customer", "category", "subject", "status", "created_at", "modified_at"],
               "compare": ["customer", "category", "subject", "status"], "statuses": ["new", "open", "pending_customer", "resolved", "closed"]},
})
CARRIER = profile.from_dict({
    "name": "carrier",
    "request": {"list_path": "/events", "items_key": "items", "next_key": "next_cursor", "cursor_param": "cursor", "limit_param": "limit",
                "since_param": "", "auth": "none", "page_size": 25, "base_url_env": "CARRIER_BASE_URL",
                "base_url_default": "http://127.0.0.1:8611", "token_env": ""},
    "retry": {"max_retries": 3, "backoff_seconds": 0.5, "wait_cap_seconds": 10.0},
    "record": {"id_field": "event_id", "id_pattern": r"^EVT-\d{5}$", "title_field": "order_id", "status_field": "status", "time_field": "ts",
               "created_field": "", "time_format": "iso_offset", "kind_field": "hub", "account_field": "",
               "required": ["event_id", "order_id", "status", "hub", "ts"], "compare": ["order_id", "status", "hub", "ts"],
               "statuses": ["picked_up", "in_transit", "delivered"]},
})

TICKET = {"id": "TKT-44003", "customer": "CUS-1042", "category": "billing", "subject": "Invoice copy", "status": "open",
          "created_at": "2026-10-01T08:00:00Z", "modified_at": "2026-10-05T10:00:00Z"}
EVENT = {"event_id": "EVT-00001", "shipment_id": "SHP-100011", "order_id": "ORD-10001", "status": "picked_up", "hub": "SIN",
         "ts": "2026-11-14T15:00:00+08:00"}


def test_a_good_ticket_becomes_the_canonical_record():
    canonical, why = map_record(TICKET, CORVANE)
    assert why is None
    assert canonical == {"id": "TKT-44003", "title": "Invoice copy", "status": "open", "kind": "billing", "account": "CUS-1042",
                         "created_at": "2026-10-01T08:00:00Z", "modified_at": "2026-10-05T10:00:00Z"}


def test_a_ticket_with_no_subject_is_held_and_the_field_is_named():
    canonical, why = map_record({**TICKET, "subject": ""}, CORVANE)
    assert canonical is None and why == ("missing_field", "missing: subject")


def test_a_ticket_id_of_the_wrong_form_is_held_as_a_bad_id():
    canonical, why = map_record({**TICKET, "id": "TKT-1"}, CORVANE)
    assert canonical is None and why == ("bad_id", "id 'TKT-1'")


def test_a_status_outside_the_five_is_held():
    canonical, why = map_record({**TICKET, "status": "on_hold"}, CORVANE)
    assert canonical is None and why == ("invalid_status", "status 'on_hold'")


def test_a_ticket_time_that_is_not_utc_is_held_as_a_bad_time():
    canonical, why = map_record({**TICKET, "modified_at": "2026-10-05T10:00:00+05:30"}, CORVANE)
    assert canonical is None and why[0] == "bad_time"


def test_a_good_carrier_event_becomes_the_canonical_record():
    canonical, why = map_record(EVENT, CARRIER)
    assert why is None
    assert canonical["id"] == "EVT-00001" and canonical["title"] == "ORD-10001" and canonical["status"] == "picked_up"
    assert canonical["kind"] == "SIN" and canonical["account"] == ""


def test_a_carrier_time_with_an_offset_is_written_in_utc_and_has_one_time_only():
    canonical, _ = map_record(EVENT, CARRIER)
    assert canonical["modified_at"] == "2026-11-14T07:00:00Z" and canonical["created_at"] == canonical["modified_at"]


def test_a_carrier_event_with_no_hub_is_held_and_the_carrier_field_is_named():
    canonical, why = map_record({**EVENT, "hub": None}, CARRIER)
    assert canonical is None and why == ("missing_field", "missing: hub")


def test_a_carrier_id_of_the_ticket_form_is_held_as_a_bad_id():
    canonical, why = map_record({**EVENT, "event_id": "TKT-44003"}, CARRIER)
    assert canonical is None and why == ("bad_id", "id 'TKT-44003'")


def test_a_carrier_status_the_carrier_never_uses_is_held():
    canonical, why = map_record({**EVENT, "status": "lost"}, CARRIER)
    assert canonical is None and why == ("invalid_status", "status 'lost'")


def test_the_profile_decides_not_the_record_so_a_ticket_read_with_the_carrier_profile_is_held():
    canonical, why = map_record(TICKET, CARRIER)
    assert canonical is None and why[0] == "missing_field" and "event_id" in why[1]


def test_the_record_that_was_passed_in_is_not_changed():
    before = dict(EVENT)
    map_record(EVENT, CARRIER)
    assert EVENT == before
