# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Run the independent MCP on loopback only."""
import argparse
from pathlib import Path
import sqlite3

import uvicorn

from .http_mcp import build_app
from .query import Reader
from .snapshot import Snapshot


def parse(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind",default="127.0.0.1",help="Local validation accepts IPv4 loopback only.")
    parser.add_argument("--port",type=int,default=19741)
    parser.add_argument("--root", type=Path, default=Path("runtime") / "extension-data",
                        help="Trusted root holding snapshot.json; defaults to ./runtime/extension-data")
    args,rest=parser.parse_known_args(argv)
    if rest or args.bind!="127.0.0.1" or not 10000<=args.port<=65535:
        raise ValueError("only_local_validation_profile_allowed")
    return args


def read_sealed_snapshot(root):
    return Snapshot.open_current(root)


def main(argv=None):
    try:
        opts=parse(argv)
        root=opts.root.absolute()
        data=read_sealed_snapshot(root)
        host=f"{opts.bind}:{opts.port}"
        app=build_app(Reader(data),host=host)
    except (OSError,ValueError,AttributeError,TypeError,sqlite3.Error):
        raise SystemExit("FCC/KC local MCP not started: local profile or snapshot validation failed.") from None
    config=uvicorn.Config(app,host=opts.bind,port=opts.port,access_log=False,proxy_headers=False,ws="none",
                          limit_concurrency=16,timeout_graceful_shutdown=3)
    uvicorn.Server(config).run()


if __name__=="__main__":
    main()
