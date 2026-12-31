"""The connector contract (module 22): the same six tests, run once for each source profile in deliverables/support/profiles/.

Each source is an in-process copy of its practice service, so nothing needs to be running. Run them from labs/fde-lab/ with:
    uv run pytest app/tests/test_connector_contract.py -vv --tb=no -rN
A test that fails for one source and passes for another says the connector still knows something about the source that passes.
"""
import json
import re
import urllib.request
from dataclasses import dataclass

import pytest

from app.reuse import mapping, profile, reader
from mocks.carrier.seed import events
from mocks.carrier.testing import running_mock as carrier_mock
from mocks.ticketing.seed import tickets
from mocks.ticketing.testing import running_mock as ticketing_mock

TOKEN = "lab-sandbox-token-not-real"
UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


@dataclass
class Case:
    profile: profile.Profile
    url: str
    raw: list[dict]
    log: object


@pytest.fixture(params=["corvane", "carrier"])
def case(request, tmp_path):
    name = request.param
    path = profile.PROFILE_DIR / f"{name}.toml"
    if not path.is_file():
        pytest.fail(f"{path.as_posix()} is not there: run uv run python -m app.reuse init")
    d = profile.read_dict(path)
    if profile.problems(d):
        pytest.fail(f"the profile {name} has {profile.summary(d)}: run uv run python -m app.reuse profile {name}")
    p = profile.from_dict(d, name)
    if name == "corvane":
        with ticketing_mock(log_file=tmp_path / "ticketing.log") as url:
            yield Case(p, url, [{k: v for k, v in t.items() if k != "events"} for t in tickets()], tmp_path / "reuse.log")
    else:
        with carrier_mock() as url:
            yield Case(p, url, events(), tmp_path / "reuse.log")


def read(c: Case, sleep=lambda s: None) -> reader.Result:
    return reader.run(c.profile, c.url, TOKEN, log_path=c.log, sleep=sleep)


def arm_rate_limit(url: str) -> None:
    req = urllib.request.Request(url + "/_lab/fault", data=json.dumps({"fault": "rate_limit"}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(req, timeout=5).read()


def test_every_page_is_read(case):
    assert read(case).source_count == len(case.raw)


def test_one_rate_limit_is_retried_once_and_no_record_is_lost(case):
    arm_rate_limit(case.url)
    waits = []
    result = read(case, sleep=waits.append)
    assert result.retries == 1 and waits == [1.0] and result.source_count == len(case.raw)


def test_a_clean_source_holds_nothing_back(case):
    result = read(case)
    assert result.held == [], f"{len(result.held)} of {result.source_count} held back, by reason {result.by_reason}"


def test_a_repeat_is_counted_once(case):
    p = case.profile
    distinct = len({(r[p.id_field], r[p.time_field]) for r in case.raw})
    result = read(case)
    assert len(result.mapped) == distinct and result.repeats == len(case.raw) - distinct and result.balanced


def test_every_status_and_every_time_is_in_the_form_the_profile_promises(case):
    result = read(case)
    assert result.mapped, "nothing was mapped"
    assert {m["status"] for m in result.mapped} <= set(case.profile.statuses)
    assert all(UTC.match(m["modified_at"]) and UTC.match(m["created_at"]) for m in result.mapped)


def test_a_record_with_a_bad_id_is_held_as_a_bad_id(case):
    bad = {**case.raw[0], case.profile.id_field: "NOT-AN-ID"}
    canonical, why = mapping.map_record(bad, case.profile)
    assert canonical is None and why is not None and why[0] == "bad_id"
