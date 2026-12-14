# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Official SDK Streamable HTTP, with a deliberately separate access boundary."""
from contextlib import asynccontextmanager
import re
import sqlite3

import anyio
import jsonschema
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

_SOURCE = {"type":"string","enum":["FCC","KC"]}
_DATE = {"type":"string","pattern":r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"}
_PREFIX = "fcc_kc."


class AccessGuard:
    def __init__(self, app, host):
        self.app,self.host=app,host.encode("ascii").lower()

    async def __call__(self, scope, receive, send):
        if scope["type"]=="lifespan":
            return await self.app(scope,receive,send)
        if scope["type"]!="http":
            return await send({"type":"websocket.close","code":1008})
        headers=scope.get("headers",[])
        hosts=[v.lower() for k,v in headers if k==b"host"]
        origin=any(k==b"origin" for k,_ in headers)
        peer=(scope.get("client") or ("",0))[0]
        if hosts!=[self.host] or origin or peer!="127.0.0.1":
            return await JSONResponse({"error":"connection_not_allowed"},status_code=403)(scope,receive,send)
        await self.app(scope,receive,send)


def _schema(required, fields):
    return {"type":"object","properties":fields,"required":required,"additionalProperties":False}


def _build_tools():
    return {
        _PREFIX+"get_dataset_info":types.Tool(name=_PREFIX+"get_dataset_info",
            description="Return the isolated snapshot version, FCC/KC latest observed dates, and coverage basis.",
            inputSchema=_schema([],{}),
            outputSchema={"type":"object","required":["sourceDataVersion","sources"]},
            annotations=types.ToolAnnotations(readOnlyHint=True,idempotentHint=True,destructiveHint=False,openWorldHint=False)),
        _PREFIX+"lookup_certification":_tool("lookup_certification","Look up an exact FCC ID or KC registration number. "
            "For FCC, report linked stored Form 731 applications separately from current records and official Grants.",
            ["source","certification_id"], {"source":_SOURCE,
                "certification_id":{"type":"string","minLength":1,"maxLength":160}}),
        _PREFIX+"query_records":_tool("query_records","Query one source and an inclusive period (at most 366 days apart). "
            "An optional manufacturer is an exact stored name. Counts are of stored current records, not all historical applications.",
            ["source","from_date","to_date"], {"source":_SOURCE,"from_date":_DATE,"to_date":_DATE,
                "manufacturer":{"type":"string","maxLength":160},"limit":{"type":"integer","minimum":1,"maximum":25},
                "cursor":{"type":"string","maxLength":2400}}),
    }


def _tool(name, description, required, fields):
    return types.Tool(name=_PREFIX+name,description=description,inputSchema=_schema(required,fields),
        outputSchema={"type":"object","required":["source","sourceDataVersion","recordGrain","recordCount",
                                                 "sourceCoverageComplete","records"]},
        annotations=types.ToolAnnotations(readOnlyHint=True,idempotentHint=True,destructiveHint=False,openWorldHint=False))


class _McpEndpoint:
    def __init__(self, manager):
        self.manager=manager

    async def __call__(self, scope, receive, send):
        await self.manager.handle_request(scope,receive,send)


def build_app(reader, *, host):
    if not host or len(host)>256 or any(not (c.isascii() and (c.isalnum() or c in ".:-")) for c in host):
        raise ValueError("invalid_http_host")
    if not re.fullmatch(r"127\.0\.0\.1:[0-9]{1,5}",host):
        raise ValueError("local_profile_requires_loopback")
    tools=_build_tools()
    entries={k:getattr(reader,k.removeprefix(_PREFIX)) for k in tools}
    validate={k:jsonschema.Draft202012Validator(t.inputSchema) for k,t in tools.items()}
    server=Server("fcc-kc-evidence-mcp",version="1.0.0",
        instructions="Use only for stored FCC/KC public data. Distinguish stored counts and official coverage. No writes or reports.")
    limiter=anyio.CapacityLimiter(2)

    @server.list_tools()
    async def list_tools():
        return list(tools.values())

    # SDK's default validation error can echo arbitrary supplied arguments. Validate without echoing.
    @server.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        error="invalid_query"
        if name in entries and validate[name].is_valid(arguments):
            try:
                return await anyio.to_thread.run_sync(lambda: entries[name](**arguments),limiter=limiter)
            except (OSError,sqlite3.Error):
                error="data_unavailable_or_query_timed_out"
            except ValueError as exc:
                if str(exc).startswith("snapshot_"):
                    error="data_unavailable_or_query_timed_out"
        elif name not in entries:
            error="tool_not_available"
        return types.CallToolResult(content=[types.TextContent(type="text",text=error)],isError=True)

    mgr=StreamableHTTPSessionManager(server,json_response=True,stateless=True,max_request_body_size=16384,
            security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=True,allowed_hosts=[host]))

    @asynccontextmanager
    async def lifespan(_app):
        async with mgr.run():
            yield

    return AccessGuard(Starlette(routes=[Route("/mcp",_McpEndpoint(mgr))],lifespan=lifespan),host)
