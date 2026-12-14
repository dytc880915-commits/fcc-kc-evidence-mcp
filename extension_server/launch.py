# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Run the independent MCP on loopback only."""
import argparse
import json
from pathlib import Path
import re
import sqlite3

import uvicorn

from .http_mcp import build_app
from .query import Reader
from .snapshot import Snapshot


def parse(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind",default="127.0.0.1",help="Local validation accepts IPv4 loopback only.")
    parser.add_argument("--port",type=int,default=19741)
    args,rest=parser.parse_known_args(argv)
    if rest or args.bind!="127.0.0.1" or not 10000<=args.port<=65535:
        raise ValueError("only_local_validation_profile_allowed")
    return args


def read_sealed_snapshot(root):
    pointer=root/"snapshot.json"
    if pointer.resolve(strict=True)!=pointer or not pointer.is_file() or pointer.stat().st_nlink!=1:
        raise ValueError("invalid_snapshot_pointer")
    with pointer.open("rb") as f:
        raw=f.read(1025)
    if len(raw)>1024:
        raise ValueError("invalid_snapshot_pointer")
    config=json.loads(raw)
    if (not isinstance(config,dict) or not {"version","sha256"}<=set(config)
            or set(config)-{"version","sha256","knownNonFinalDates"}
            or not isinstance(config["sha256"],str) or not re.fullmatch("[a-f0-9]{64}",config["sha256"])):
        raise ValueError("invalid_snapshot_pointer")
    return Snapshot.load(root,config["version"],expected_sha256=config["sha256"],
                         known_non_final_dates=config.get("knownNonFinalDates"))


def main(argv=None):
    try:
        opts=parse(argv)
        root=Path(__file__).resolve().parents[1]/"runtime/extension-data"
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
