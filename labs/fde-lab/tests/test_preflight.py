from fieldkit.preflight import CONTRACT_PORTS, Probes, run_preflight

GB = 1024**3


class Good(Probes):
    def which(self, name):
        return f"/usr/bin/{name}"

    def run(self, cmd):
        text = {
            "git": "git version 2.39.5",
            "docker": "29.5.2",
            "compose": "5.3.1",
            "uv": "uv 0.6.14",
            "curl": "curl 8.7.1",
            "jq": "jq-1.7.1",
        }
        return 0, text.get(cmd[0] if cmd[0] != "docker" or "compose" not in cmd else "compose", "ok")

    def python_version(self):
        return (3, 12, 11)

    def mem_bytes(self):
        return 8 * GB

    def disk_free_bytes(self, path):
        return 50 * GB

    def port_free(self, port):
        return True


def lines(results):
    return [r.line() for r in results]


def test_everything_present_passes():
    results, code = run_preflight(Good())
    assert code == 0
    assert lines(results)[-1] == "PASS preflight"


def test_a_missing_required_tool_exits_1():
    class NoJq(Good):
        def which(self, name):
            return None if name == "jq" else super().which(name)

    results, code = run_preflight(NoJq())
    assert code == 1
    assert any(l.startswith("FAIL jq") for l in lines(results))
    assert lines(results)[-1] == "FAIL preflight: 1 check(s) failed"


def test_old_python_fails():
    class Old(Good):
        def python_version(self):
            return (3, 10, 0)

    assert run_preflight(Old())[1] == 1


def test_docker_daemon_down_fails():
    class Down(Good):
        def run(self, cmd):
            if cmd[:2] == ["docker", "version"]:
                return 1, "Cannot connect to the Docker daemon"
            return super().run(cmd)

    results, code = run_preflight(Down())
    assert code == 1
    assert any("daemon" in l for l in lines(results) if l.startswith("FAIL"))


def test_low_memory_fails_and_mid_memory_warns():
    class Low(Good):
        def mem_bytes(self):
            return 2 * GB

    class Mid(Good):
        def mem_bytes(self):
            return 6 * GB

    assert run_preflight(Low())[1] == 1
    results, code = run_preflight(Mid())
    assert code == 0
    assert any(l.startswith("WARN memory") for l in lines(results))


def test_low_disk_fails():
    class Full(Good):
        def disk_free_bytes(self, path):
            return 1 * GB

    assert run_preflight(Full())[1] == 1


def test_busy_contract_port_fails_and_names_the_port():
    class Busy(Good):
        def port_free(self, port):
            return port != 8611

    results, code = run_preflight(Busy())
    assert code == 1
    assert any("8611" in l for l in lines(results) if l.startswith("FAIL"))


def test_contract_ports_are_the_locked_ones():
    for p in (8600, 8610, 8611, 8612, 8613, 5460):
        assert p in CONTRACT_PORTS
