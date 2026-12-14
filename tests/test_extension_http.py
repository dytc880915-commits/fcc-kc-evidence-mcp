# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

import asyncio
import contextlib
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

import httpx
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from test_extension_data import fixture


@contextlib.contextmanager
def listening(app, sock):
    port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, access_log=False,
                                        proxy_headers=False, log_level="critical", timeout_graceful_shutdown=3))
    thread=threading.Thread(target=server.run, kwargs={"sockets":[sock]},daemon=True)
    thread.start()
    deadline=time.monotonic()+10
    try:
        while not server.started and thread.is_alive() and time.monotonic()<deadline:
            time.sleep(.02)
        if not server.started:
            raise RuntimeError("fixture_listener_not_started")
        yield port
    finally:
        server.should_exit=True
        thread.join(8)
        if thread.is_alive():
            raise RuntimeError("fixture_listener_not_stopped")


class HttpContract(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.root=root
        self.base=self.enterContext(fixture(root))

    def parts(self):
        from importlib.util import find_spec
        self.assertIsNotNone(find_spec("extension_server.http_mcp"),"HTTP adapter not implemented yet")
        from extension_server.http_mcp import build_app
        from extension_server.query import Reader
        from extension_server.snapshot import Snapshot
        return build_app, Reader(Snapshot.load(self.root,self.base.name))

    def test_actual_sdk_connection_lists_only_three_read_tools_and_queries_both_sources(self):
        build_app,reader=self.parts()
        with socket.socket() as s:
            s.bind(("127.0.0.1",0))
            host=f"127.0.0.1:{s.getsockname()[1]}"
            with listening(build_app(reader,host=host),s) as port:
                asyncio.run(self.sdk_checks(f"http://127.0.0.1:{port}/mcp"))

    async def sdk_checks(self,url):
        async with httpx.AsyncClient(trust_env=False,timeout=15) as client:
            self.assertEqual((await client.get(url,headers={"Origin":"https://example.invalid"})).status_code,403)
            self.assertEqual((await client.get(url,headers={"Host":"example.invalid"})).status_code,403)
            self.assertEqual((await client.get(url.replace("/mcp","/report"))).status_code,404)
            async with streamable_http_client(url,http_client=client) as (rx,tx,_):
                async with ClientSession(rx,tx) as session:
                    await session.initialize()
                    listed=(await session.list_tools()).tools
                    self.assertEqual({x.name for x in listed}, {"fcc_kc.get_dataset_info",
                                    "fcc_kc.lookup_certification","fcc_kc.query_records"})
                    self.assertTrue(all(t.annotations.readOnlyHint for t in listed))
                    info=await session.call_tool("fcc_kc.get_dataset_info")
                    self.assertEqual(info.structuredContent["sourceDataVersion"],"fixture-a")
                    r=await session.call_tool("fcc_kc.lookup_certification",{"source":"FCC","certification_id":"2TEST-A"})
                    self.assertEqual(r.structuredContent["linkedFccApplicationCount"],2)
                    r=await session.call_tool("fcc_kc.lookup_certification",{"source":"KC","certification_id":"R-R-TEST-2"})
                    self.assertEqual(r.structuredContent["recordCount"],1)
                    bad=await session.call_tool("fcc_kc.query_records",{"source":"KC","from_date":"today","to_date":"today"})
                    self.assertTrue(bad.isError)
                    injected=await session.call_tool("fcc_kc.lookup_certification",{"source":"KC","certification_id":"R-R-TEST-2","sql":"ignored"})
                    self.assertTrue(injected.isError)
                    hidden=await session.call_tool("fcc_kc.refresh",{})
                    self.assertTrue(hidden.isError)


if __name__=="__main__":
    unittest.main()
