"""Hide one harmless Windows message: asyncio's "connection lost" traceback.

On Windows, Python's asyncio uses the Proactor event loop. When the other side of a connection closes it
abruptly (an MCP client ending its session, a browser tab closing), the loop's clean-up callback gets
ConnectionResetError [WinError 10054] and asyncio logs it at ERROR level as
"Exception in callback _ProactorBasePipeTransport._call_connection_lost()", with a full traceback.
Nothing failed: the connection was already finished (seen in Stage 3 C11 and in every Stage 4 run).
This filter drops exactly that record and nothing else; any other asyncio error is still shown.
"""
import logging
import sys


class _DropConnectionLost(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        exc = record.exc_info[1] if record.exc_info else None
        harmless = isinstance(exc, ConnectionResetError) and "_call_connection_lost" in record.getMessage()
        return not harmless          # False = drop the record


def quiet_connection_lost() -> None:
    """Install the filter on the 'asyncio' logger (Windows only; elsewhere the message does not occur)."""
    if sys.platform == "win32":
        logging.getLogger("asyncio").addFilter(_DropConnectionLost())
