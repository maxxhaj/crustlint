"""crustlint: check a Crustdata search request before you spend a call on it.

  crustlint check body.json --api person      lint a JSON body
  crustlint curl  request.sh                  lint a pasted curl command (or '-' for stdin)
  crustlint explain 403 "Access denied to fields: skills"
"""

import argparse
import json
import sys

from . import lint, explain, parse_curl, to_curl

RED, YEL, GRN, DIM, OFF = "\033[31m", "\033[33m", "\033[32m", "\033[2m", "\033[0m"


def _redact(h):
    if not h:
        return h
    return {k: ("Bearer ***" if k.lower() == "authorization" else v) for k, v in h.items()}


def _print_report(rep, path=None, color=True):
    c = (lambda code, s: f"{code}{s}{OFF}") if color else (lambda code, s: s)
    if not rep.issues:
        print(c(GRN, f"✓ No problems found in this {rep.api} search request."))
        return
    n_err = len(rep.errors)
    n_fix = sum(1 for i in rep.issues if i.fixed)
    print(f"{len(rep.issues)} problem(s), {n_err} would fail or return nothing. Fixed {n_fix} automatically.\n")
    for i in rep.issues:
        tag = c(RED, "ERROR") if i.severity == "error" else c(YEL, "WARN ")
        print(f"{tag} {i.where}: {i.message}")
        if i.fix:
            mark = c(GRN, "  fixed:") if i.fixed else c(DIM, "  how to fix:")
            print(f"{mark} {i.fix}")
    print()
    if rep.remaining:
        print(c(RED, f"Self-check: {len(rep.remaining)} error(s) still need a human:"))
        for i in rep.remaining:
            print(f"  - {i.where}: {i.message}")
    else:
        print(c(GRN, "Self-check: the fixed request passes every rule."))
    print("\nFixed request:")
    if path and rep.fixed_headers is not None:
        print(to_curl(path, rep.fixed_headers, rep.fixed_body))
    else:
        print(json.dumps(rep.fixed_body, indent=2))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="crustlint", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("check", help="lint a JSON request body")
    a.add_argument("file", help="path to JSON, or - for stdin")
    a.add_argument("--api", required=True, choices=["company", "person", "job"])
    b = sub.add_parser("curl", help="lint a curl command")
    b.add_argument("file", help="path to a file holding the curl command, or - for stdin")
    e = sub.add_parser("explain", help="explain an error response")
    e.add_argument("status", type=int)
    e.add_argument("message", nargs="?", default="")
    e.add_argument("--type", dest="etype")
    for p in (a, b, e):
        p.add_argument("--json", action="store_true", help="machine-readable output")
        p.add_argument("--no-color", action="store_true")
    args = ap.parse_args(argv)
    color = not args.no_color and sys.stdout.isatty()

    def read(f):
        return sys.stdin.read() if f == "-" else open(f).read()

    if args.cmd == "explain":
        out = explain(args.status, args.etype, args.message)
        if args.json:
            print(json.dumps(out, indent=2))
        else:
            print(f"{out['status']}: {out['cause']}\nNext step: {out['next_step']}\n"
                  f"Retry: {'yes' if out['retry'] else 'no'}\nDocs: {out['doc']}")
        return 0

    if args.cmd == "check":
        rep, path = lint(args.api, json.loads(read(args.file))), None
    else:
        req = parse_curl(read(args.file))
        if req["api"] is None:
            print(f"{req['path']} isn't one of the search endpoints crustlint covers "
                  "(/company/search, /person/search, /job/search).")
            return 2
        rep, path = lint(req["api"], req["body"], req["headers"]), req["path"]
    if args.json:
        d = rep.as_dict()
        d["fixed_headers"] = _redact(d["fixed_headers"])
        print(json.dumps(d, indent=2))
    else:
        _print_report(rep, path, color)
    return 1 if rep.remaining else 0


if __name__ == "__main__":
    sys.exit(main())
