# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Build a local snapshot or run a grouped read. Network access is opt-in."""
import argparse
import json
from pathlib import Path
import sys

from .collect import fcc_rows, kc_rows
from .normalize import read_file
from .store import build, current
from .summary import GROUPS, summarize

DEFAULT = Path(__file__).resolve().parents[1] / "runtime" / "extension-data"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("build")
    create.add_argument("version")
    create.add_argument("--base", help="Required for subsequent builds: current version")
    create.add_argument("--fcc", type=Path)
    create.add_argument("--kc", type=Path)
    create.add_argument("--fetch", choices=("FCC", "KC", "both"))
    create.add_argument("--period", nargs=2, metavar=("START", "END"))
    create.add_argument("--non-final", action="append", metavar="SOURCE:YYYY-MM-DD")
    report = actions.add_parser("summary")
    report.add_argument("source", choices=("FCC", "KC"))
    report.add_argument("start")
    report.add_argument("end")
    report.add_argument("--by", nargs="+", choices=GROUPS, required=True)
    report.add_argument("--limit", type=int, default=10)
    args = parser.parse_args(argv)
    try:
        if args.action == "summary":
            result = summarize(current(args.root.resolve()), args.source, args.start,
                               args.end, args.by, args.limit)
        else:
            if bool(args.fetch) != bool(args.period):
                parser.error("use --fetch and --period together")
            inputs = []
            for source, path, collector in (("FCC", args.fcc, fcc_rows), ("KC", args.kc, kc_rows)):
                if args.fetch in (source, "both"):
                    if path:
                        parser.error("choose one input per source")
                    inputs.append((source, collector(*args.period)))
                elif path:
                    inputs.append((source, read_file(source, path)))
            if not inputs:
                parser.error("provide --fcc, --kc or --fetch")
            marks = None
            if args.non_final:
                marks = {"FCC": [], "KC": []}
                for entry in args.non_final:
                    source, value = entry.split(":", 1)
                    marks[source].append(value)
            result = build(args.root, args.version, inputs, base=args.base, partial=marks)
    except Exception as error:
        # Do not echo paths, raw records or server responses.
        import re
        code = type(error).__name__
        if isinstance(error, ValueError) and re.fullmatch("[a-zA-Z0-9_]{3,64}", str(error)):
            code = str(error)
        if isinstance(error, ModuleNotFoundError):
            code = "install_optional_source_dependencies"
        print("Not completed: " + code, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
