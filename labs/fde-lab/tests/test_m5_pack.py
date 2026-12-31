"""Files module 5 adds to the support pack."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_workflow_spec_has_the_contract_fields():
    spec = json.loads((ROOT / "packs" / "support" / "docs" / "workflow.spec.json").read_text())
    assert spec["kind"] == "workflow"
    assert [f["label"] for f in spec["fields"]] == ["Current workflow", "Proposed workflow", "Bottleneck"]


def test_ticket_history_message_exists_and_says_synthetic():
    text = (ROOT / "packs" / "support" / "messages" / "ticket-history.md").read_text()
    assert "where the time goes" in text and "synthetic" in text


def test_compose_publishes_5460_with_a_healthcheck_and_pinned_tag():
    text = (ROOT / "compose.yaml").read_text()
    assert "5460:5432" in text and "healthcheck:" in text and "postgres:17.12-alpine" in text


def test_schema_has_both_schemas_and_read_only_grants():
    schema = (ROOT / "db" / "01-schema.sql").read_text()
    grants = (ROOT / "db" / "03-grants.sql").read_text()
    assert "CREATE SCHEMA customer" in schema and "CREATE SCHEMA app" in schema
    assert "GRANT SELECT ON ALL TABLES IN SCHEMA customer" in grants and "INSERT" not in grants


def test_restore_points_hold_the_same_two_files():
    for d in ("start", "solution"):
        names = {p.name for p in (ROOT.parent / "m5" / d).glob("*.sql")}
        assert {"01_by_category.sql", "02_medians_and_gaps.sql"} <= names
