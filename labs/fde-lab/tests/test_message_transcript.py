def test_message_prints_the_file(run):
    code, out, _ = run("message", "_demo", "welcome")
    assert code == 0
    assert "Welcome to the demo pack" in out


def test_message_unknown_id_is_exit_2(run):
    code, out, err = run("message", "_demo", "nope")
    assert code == 2
    assert "nope" in err


def test_message_unknown_pack_is_exit_2(run):
    code, _, err = run("message", "ghostpack", "welcome")
    assert code == 2
    assert "ghostpack" in err


def test_message_list_shows_ids(run):
    code, out, _ = run("message", "_demo", "--list")
    assert code == 0
    assert "welcome" in out.split() and "change-1" in out.split()


def test_transcript_prints_the_file(run):
    code, out, _ = run("transcript", "_demo", "kickoff")
    assert code == 0
    assert "Maya:" in out


def test_transcript_unknown_is_exit_2(run):
    code, _, err = run("transcript", "_demo", "missing")
    assert code == 2
    assert "missing" in err


def test_path_traversal_is_refused(run):
    code, _, err = run("message", "_demo", "../people/maya")
    assert code == 2
