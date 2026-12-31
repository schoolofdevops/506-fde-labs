from pathlib import Path


def test_doc_new_creates_template(run, lab):
    code, out, _ = run("doc", "new", "note", "_demo")
    assert code == 0
    target = lab / "deliverables" / "_demo" / "note.md"
    assert target.exists()
    assert "## Request" in target.read_text()
    assert "deliverables/_demo/note.md" in out


def test_doc_new_never_overwrites(run, lab):
    run("doc", "new", "note", "_demo")
    target = lab / "deliverables" / "_demo" / "note.md"
    target.write_text("my work")
    code, _, err = run("doc", "new", "note", "_demo")
    assert code == 1
    assert target.read_text() == "my work"
    assert "already exists" in err


def test_doc_new_unknown_kind_is_exit_2(run):
    code, _, err = run("doc", "new", "poem", "_demo")
    assert code == 2


def test_fresh_template_fails_the_check(run):
    run("doc", "new", "note", "_demo")
    code, out, _ = run("doc", "check", "note", "_demo")
    assert code == 1
    last = out.strip().splitlines()[-1]
    assert last.startswith("FAIL doc-note:")
    assert "request" in last.lower()


def test_filled_document_passes(run, lab):
    run("doc", "new", "note", "_demo")
    target = lab / "deliverables" / "_demo" / "note.md"
    target.write_text(
        "# Note\n\n## Request\nShip it.\n\n## Decision\nYes.\n\n## Owner\nSam\n"
    )
    code, out, _ = run("doc", "check", "note", "_demo")
    assert code == 0
    assert out.strip().splitlines()[-1] == "PASS doc-note"


def test_comments_and_todo_do_not_count_as_content(run, lab):
    target = lab / "deliverables" / "_demo"
    target.mkdir(parents=True)
    (target / "note.md").write_text(
        "## Request\n<!-- write here -->\n\n## Decision\nTODO\n\n## Owner\nSam\n"
    )
    code, out, _ = run("doc", "check", "note", "_demo")
    assert code == 1
    last = out.strip().splitlines()[-1]
    assert "request" in last.lower() and "decision" in last.lower()
    assert "owner" not in last.lower().split(":", 1)[1]


def test_missing_document_is_exit_2(run):
    code, out, _ = run("doc", "check", "note", "_demo")
    assert code == 2
    assert out.strip().splitlines()[-1].startswith("SKIP doc-note:")


def test_choice_field_accepts_only_listed_values(run, lab):
    d = lab / "deliverables" / "_demo"
    d.mkdir(parents=True)
    (d / "agreement.md").write_text("## Scope\nSmall\n\n## Commitment type\nforever\n")
    code, out, _ = run("doc", "check", "agreement", "_demo")
    assert code == 1
    assert "commitment type" in out.strip().splitlines()[-1].lower()
    (d / "agreement.md").write_text("## Scope\nSmall\n\n## Commitment type\npilot\n")
    code, out, _ = run("doc", "check", "agreement", "_demo")
    assert code == 0


def test_forbidden_pattern_fails_the_check(run, lab):
    d = lab / "deliverables" / "_demo"
    d.mkdir(parents=True)
    (d / "agreement.md").write_text(
        "## Scope\nWe will deliver by 2027-03-01\n\n## Commitment type\npilot\n"
    )
    code, out, _ = run("doc", "check", "agreement", "_demo")
    assert code == 1
    assert "date" in out.strip().splitlines()[-1].lower()


def test_line_style_fields_inside_sections(run, lab):
    d = lab / "deliverables" / "_demo"
    d.mkdir(parents=True)
    (d / "table.md").write_text(
        "## Posting A\nCode: the customer\nGo-live:\n\n## Posting B\nCode: us\nGo-live: shared\n"
    )
    code, out, _ = run("doc", "check", "table", "_demo")
    assert code == 1
    last = out.strip().splitlines()[-1]
    assert "Posting A / Go-live" in last
    assert "Posting B" not in last
    (d / "table.md").write_text(
        "## Posting A\nCode: the customer\nGo-live: us\n\n## Posting B\nCode: us\nGo-live: shared\n"
    )
    assert run("doc", "check", "table", "_demo")[0] == 0
