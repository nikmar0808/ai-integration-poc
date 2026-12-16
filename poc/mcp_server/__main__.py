"""python -m poc.mcp_server : the MCP server on http://127.0.0.1:8300/mcp (the work-order API must be on 8200)."""
from ..config import load_dotenv
from ..quiet import quiet_connection_lost
from .apiclient import ApiClient, ClientCredentials
from .server import build_server

if __name__ == "__main__":
    load_dotenv()   # .env: MCP_CLIENT_SECRET
    quiet_connection_lost()   # Windows: no traceback when a client hangs up (poc/quiet.py)
    server = build_server(ApiClient(ClientCredentials()))
    server.run("streamable-http", host="127.0.0.1", port=8300, streamable_http_path="/mcp")
