"""`fde preflight`: tools, memory, disk and free ports. A missing required tool is a FAIL (exit 1)."""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass

GB = 1024**3
# SPINE-CONTRACT section 5 ports, plus the two the module 1 diagnostic uses (8601 mock API, 8602 web view).
CONTRACT_PORTS = (8600, 8601, 8602, 8610, 8611, 8612, 8613, 5460)
MIN_MEM_GB, REC_MEM_GB, MIN_DISK_GB = 4, 7, 10


@dataclass
class Result:
    status: str  # PASS, WARN or FAIL
    name: str
    detail: str = ""
    final: str | None = None

    def line(self) -> str:
        if self.final is not None:
            return self.final
        return f"{self.status} {self.name}" + (f": {self.detail}" if self.detail else "")


class Probes:
    """Everything preflight asks of the machine. Tests replace these methods."""

    def which(self, name: str):
        return shutil.which(name)

    def run(self, cmd: list[str]):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            return p.returncode, (p.stdout + p.stderr).strip()
        except (OSError, subprocess.TimeoutExpired) as e:
            return 127, str(e)

    def python_version(self):
        return tuple(sys.version_info[:3])

    def mem_bytes(self):
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")

    def disk_free_bytes(self, path: str):
        return shutil.disk_usage(path).free

    def port_free(self, port: int) -> bool:
        with socket.socket() as s:
            s.settimeout(0.3)
            return s.connect_ex(("127.0.0.1", port)) != 0


def _first_line(text: str) -> str:
    return (text.splitlines() or [""])[0].strip()


def run_preflight(p: Probes | None = None, path: str = ".") -> tuple[list[Result], int]:
    p = p or Probes()
    out: list[Result] = []

    def tool(cmd: list[str], label: str):
        if not p.which(cmd[0]):
            out.append(Result("FAIL", label, f"{cmd[0]} is not installed"))
            return
        rc, text = p.run(cmd)
        if rc != 0:
            out.append(Result("FAIL", label, _first_line(text) or f"{' '.join(cmd)} exited {rc}"))
        else:
            out.append(Result("PASS", label, _first_line(text)))

    tool(["git", "--version"], "git")
    if not p.which("docker"):
        out.append(Result("FAIL", "docker", "docker is not installed"))
        out.append(Result("FAIL", "docker compose", "docker is not installed"))
    else:
        rc, text = p.run(["docker", "version", "--format", "{{.Server.Version}}"])
        if rc != 0:
            out.append(Result("FAIL", "docker", "the Docker daemon is not running; start Docker Desktop or the docker service"))
        else:
            out.append(Result("PASS", "docker", _first_line(text)))
        tool(["docker", "compose", "version", "--short"], "docker compose")
    tool(["uv", "--version"], "uv")
    v = p.python_version()
    ok = v >= (3, 12)
    out.append(Result("PASS" if ok else "FAIL", "python", ".".join(map(str, v)) + ("" if ok else " (need 3.12 or newer; uv installs it from .python-version)")))
    tool(["curl", "--version"], "curl")
    tool(["jq", "--version"], "jq")

    mem = p.mem_bytes() / GB
    if mem < MIN_MEM_GB:
        out.append(Result("FAIL", "memory", f"{mem:.0f} GB; need at least {MIN_MEM_GB} GB"))
    elif mem < REC_MEM_GB:
        out.append(Result("WARN", "memory", f"{mem:.0f} GB is enough for the early modules; 8 GB is recommended for the tracing modules"))
    else:
        out.append(Result("PASS", "memory", f"{mem:.0f} GB"))
    disk = p.disk_free_bytes(path) / GB
    out.append(Result("PASS" if disk >= MIN_DISK_GB else "FAIL", "disk", f"{disk:.0f} GB free" + ("" if disk >= MIN_DISK_GB else f"; need at least {MIN_DISK_GB} GB")))
    busy = [port for port in CONTRACT_PORTS if not p.port_free(port)]
    if busy:
        out.append(Result("FAIL", "ports", f"in use: {', '.join(map(str, busy))}. Stop whatever listens there"))
    else:
        out.append(Result("PASS", "ports", f"{len(CONTRACT_PORTS)} lab ports are free"))

    failed = sum(r.status == "FAIL" for r in out)
    out.append(Result("", "preflight", final="PASS preflight" if not failed else f"FAIL preflight: {failed} check(s) failed"))
    return out, 1 if failed else 0
