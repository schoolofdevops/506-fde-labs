import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from fieldkit.cli import main


def test_reset_restores_fixtures(run, lab):
    code, out, _ = run("reset", "_demo")
    assert code == 0
    work = lab / "var" / "_demo" / "seed.csv"
    assert work.exists()
    work.write_text("changed")
    run("reset", "_demo")
    assert "changed" not in work.read_text()
    assert out.strip().splitlines()[-1] == "PASS reset-_demo"


def test_reset_keeps_the_learners_deliverables(run, lab):
    run("doc", "new", "note", "_demo")
    run("reset", "_demo")
    assert (lab / "deliverables" / "_demo" / "note.md").exists()


def _closed_port() -> int:
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_reset_needing_a_missing_service_is_exit_2_and_changes_nothing(run, lab, monkeypatch):
    # Point the service at a port that is closed, so the lab database may run on 5460.
    monkeypatch.setenv("FDE_PORT_OVERRIDES", f"postgres={_closed_port()}")
    cfg = lab / "packs" / "_demo" / "reset.json"
    data = json.loads(cfg.read_text())
    data["services"] = ["postgres"]  # its port is overridden to a closed one
    cfg.write_text(json.dumps(data))
    code, out, err = run("reset", "_demo")
    assert code == 2
    assert "postgres" in out + err
    assert out.strip().splitlines()[-1].startswith("SKIP reset-_demo:")
    assert not (lab / "var").exists()


def test_reset_unknown_pack_is_exit_2(run):
    assert run("reset", "ghostpack")[0] == 2


def test_reset_refuses_paths_outside_the_lab(run, lab):
    cfg = lab / "packs" / "_demo" / "reset.json"
    cfg.write_text(json.dumps({"fixtures": [{"from": "fixtures/seed.csv", "to": "../escape.csv"}]}))
    assert run("reset", "_demo")[0] == 2
    assert not (lab.parent / "escape.csv").exists()


def test_unlock_refuses_until_the_decision_file_is_complete(run, lab):
    code, out, _ = run("unlock", "_demo", "worked-note")
    assert code == 1
    assert "Worked answer" not in out
    assert out.strip().splitlines()[-1].startswith("FAIL unlock-worked-note:")
    d = lab / "deliverables" / "_demo"
    d.mkdir(parents=True)
    (d / "note.md").write_text("## Request\nA\n\n## Decision\nB\n\n## Owner\nC\n")
    code, out, _ = run("unlock", "_demo", "worked-note")
    assert code == 0
    assert "Worked answer" in out


def test_unlock_unknown_id_is_exit_2(run):
    assert run("unlock", "_demo", "nothing")[0] == 2


def test_fault_rejects_bad_names_with_exit_2(run):
    code, _, err = run("fault", "ticketing", "explode")
    assert code == 2
    assert "explode" in err


def test_fault_rejects_bad_slow_value(run):
    assert run("fault", "ticketing", "slow_ms:abc")[0] == 2


def test_fault_unknown_service_is_exit_2(run):
    assert run("fault", "toaster", "off")[0] == 2


def test_fault_service_not_running_is_clean_exit_2(run, monkeypatch):
    monkeypatch.setenv("FDE_PORT_OVERRIDES", "ticketing=9")  # port 9 refuses connections
    code, out, err = run("fault", "ticketing", "rate_limit")
    assert code == 2
    assert out.strip().splitlines()[-1].startswith("SKIP fault-ticketing:")


def test_fault_posts_to_a_running_service(run, monkeypatch):
    seen = {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["path"] = self.path
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    monkeypatch.setenv("FDE_PORT_OVERRIDES", f"ticketing={srv.server_port}")
    try:
        code, out, _ = run("fault", "ticketing", "slow_ms:250")
    finally:
        srv.shutdown()
    assert code == 0
    assert seen["path"] == "/_lab/fault"
    assert seen["body"] == {"fault": "slow_ms:250"}
    assert out.strip().splitlines()[-1] == "PASS fault-ticketing"


def test_no_arguments_is_exit_2(capsys):
    assert main([]) == 2


def test_unknown_subcommand_is_exit_2(capsys):
    assert main(["frobnicate"]) == 2
