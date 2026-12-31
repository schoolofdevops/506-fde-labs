"""The same tools over MCP, for an AI client. Each function hands the work to the Session the REST routes use.

Run by an MCP client as a child process (see m11/mcp_try.py). Identity is synthetic: the user is LAB_USER, or tomas.
"""
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from app.actions import service
from app.errors import AppError

server = MCPServer("ticket-tools")


def run(work):
    """Open a Session, do the work, and turn the app's own refusal into the error an MCP client is shown."""
    try:
        with service.session() as s:
            return work(s)
    except AppError as e:
        raise ToolError(str(e))


@server.tool()
def get_entitlement(ticket_id: str) -> list[dict]:
    """The plan of the customer on this ticket. Read only."""
    return run(lambda s: s.call_tool("get_entitlement", {"ticket_id": ticket_id}))


@server.tool()
def search_articles(ticket_id: str) -> list[dict]:
    """The help articles that match this ticket, each with its authority and effective date. Read only."""
    return run(lambda s: s.call_tool("search_articles", {"ticket_id": ticket_id}))


@server.tool()
def find_past_resolutions(ticket_id: str) -> list[dict]:
    """How earlier tickets of the same kind were closed. Read only."""
    return run(lambda s: s.call_tool("find_past_resolutions", {"ticket_id": ticket_id}))


@server.tool()
def add_note(ticket_id: str, body: str, approval_id: str, idempotency_key: str) -> dict:
    """Add an internal note to the ticket in the ticketing sandbox. Needs an approval from a support lead."""
    return run(lambda s: s.add_note(ticket_id, body, approval_id or None, idempotency_key))


if __name__ == "__main__":
    server.run()
