"""Test helper: run the MCP server on a free local port in a background thread."""
import socket
import threading
import time
from contextlib import contextmanager

import httpx2
import uvicorn

from poc.mcp_server.apiclient import ApiClient
from poc.mcp_server.audit import AuditLog
from poc.mcp_server.server import build_server


@contextmanager
def running_mcp(api_app, verifier, token_provider, audit: AuditLog):
    """Yield the MCP URL; the work-order API (api_app) runs in-process behind it."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}/mcp"
    api = ApiClient(token_provider, base_url="http://api", transport=httpx2.ASGITransport(app=api_app))
    server = build_server(api, verifier=verifier, audit=audit, url=url)
    uv = uvicorn.Server(uvicorn.Config(server.streamable_http_app(streamable_http_path="/mcp"),
                                       host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=uv.run, daemon=True)
    thread.start()
    for _ in range(100):
        if uv.started:
            break
        time.sleep(0.05)
    try:
        yield url
    finally:
        uv.should_exit = True
        thread.join(5)
