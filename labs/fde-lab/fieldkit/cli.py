"""The `fde` command. Exit codes: 0 pass, 1 fail, 2 cannot tell (see SPINE-CONTRACT section 2)."""
from __future__ import annotations

import argparse
import sys

from . import docs, interview, lifecycle, packs, services
from .errors import UsageError
from .paths import rel
from .preflight import run_preflight


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse would exit 2 by itself; keep it, but through our own path
        raise UsageError(message)


def _build() -> argparse.ArgumentParser:
    ap = _Parser(prog="fde", description="Forward deployed engineer lab kit. Exit 0 pass, 1 fail, 2 cannot tell.")
    sub = ap.add_subparsers(dest="cmd", parser_class=_Parser)

    sub.add_parser("preflight", help="check tools, memory, disk and ports")

    s = sub.add_parser("message", help="print the customer message that opens a lab")
    s.add_argument("pack")
    s.add_argument("id", nargs="?")
    s.add_argument("--list", action="store_true", help="list the message ids in the pack")

    s = sub.add_parser("transcript", help="print a meeting transcript")
    s.add_argument("pack")
    s.add_argument("meeting", nargs="?")
    s.add_argument("--list", action="store_true", help="list the meetings in the pack")

    s = sub.add_parser("ask", help="ask a person a question (logged)")
    s.add_argument("pack")
    s.add_argument("person")
    s.add_argument("question", nargs="+")

    d = sub.add_parser("doc", help="create or check a written deliverable")
    dsub = d.add_subparsers(dest="doc_cmd", parser_class=_Parser)
    for name in ("new", "check"):
        x = dsub.add_parser(name)
        x.add_argument("kind")
        x.add_argument("pack")

    s = sub.add_parser("reset", help="reset a pack's fixtures to the seeded state")
    s.add_argument("pack")

    s = sub.add_parser("unlock", help="reveal a worked solution after a decision file is committed")
    s.add_argument("pack")
    s.add_argument("id")

    s = sub.add_parser("fault", help="set a fault switch on a mock service")
    s.add_argument("service")
    s.add_argument("name")
    return ap


def _print_file(path) -> int:
    sys.stdout.write(path.read_text(encoding="utf-8"))
    return 0


def _dispatch(a: argparse.Namespace) -> int:
    if a.cmd == "preflight":
        results, code = run_preflight()
        print("\n".join(r.line() for r in results))
        return code

    if a.cmd in ("message", "transcript"):
        folder, field, what = ("messages", "id", "message") if a.cmd == "message" else ("transcripts", "meeting", "meeting")
        if a.list:
            print("\n".join(packs.list_ids(a.pack, folder)))
            return 0
        name = getattr(a, field)
        if not name:
            raise UsageError(f"give a {what} id, or use --list to see them")
        return _print_file(packs.text_file(a.pack, folder, name, what))

    if a.cmd == "ask":
        print(interview.ask(a.pack, a.person, " ".join(a.question)))
        return 0

    if a.cmd == "doc":
        if a.doc_cmd == "new":
            try:
                where = docs.new_document(a.pack, a.kind)
            except FileExistsError as e:
                print(str(e), file=sys.stderr)
                return 1
            print(f"created {where}\nOpen it in your editor and fill in each section.")
            return 0
        if a.doc_cmd == "check":
            ident = f"doc-{a.kind}"
            try:
                res = docs.check_document(a.pack, a.kind)
            except (UsageError, FileNotFoundError) as e:
                print(f"SKIP {ident}: {e}")
                return 2
            print(f"PASS {ident}" if res.ok else f"FAIL {ident}: {'; '.join(res.problems)}")
            return 0 if res.ok else 1
        raise UsageError("use: fde doc new <kind> <pack>  or  fde doc check <kind> <pack>")

    if a.cmd == "reset":
        code, text = lifecycle.reset(a.pack)
        print(text)
        return code

    if a.cmd == "unlock":
        code, text = lifecycle.unlock(a.pack, a.id)
        print(text)
        return code

    if a.cmd == "fault":
        status, detail = services.send_fault(a.service, a.name)
        ident = f"fault-{a.service}"
        if status == "ok":
            print(f"set {a.name} on {a.service}\nPASS {ident}")
            return 0
        if status == "rejected":
            print(f"FAIL {ident}: {detail}")
            return 1
        print(f"SKIP {ident}: {detail}. The mock services arrive with the module that uses them.")
        return 2

    raise UsageError("no subcommand given; try: fde --help")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        ns = _build().parse_args(argv)
        if ns.cmd is None:
            raise UsageError("no subcommand given; try: fde --help")
        return _dispatch(ns)
    except UsageError as e:
        print(f"fde: {e}", file=sys.stderr)
        return 2
    except SystemExit as e:  # --help exits 0, anything else is a usage problem
        return int(e.code or 0)


if __name__ == "__main__":
    sys.exit(main())
