"""MCP server exposing the helpdesk data model.

The agent does not talk to Postgres. It talks to this server over the Model
Context Protocol (stdio transport), and this server is the only thing that holds
a database connection. That boundary is the point: the model can only do what
the tools below allow, with the arguments the tools validate.

Run it standalone:
    python -m helpdesk.mcp_server.server

It speaks MCP on stdin/stdout, so run it under an MCP client, not by hand.
"""

from __future__ import annotations

import logging
import sys

from mcp.server.mcpserver import MCPServer

from ..db import build_backend
from ..db.backend import BackendError, CATEGORIES, PRIORITIES, STATUSES

# stdout is the MCP wire. Anything logged to stdout corrupts the protocol.
logging.basicConfig(stream=sys.stderr, level=logging.INFO)

server = MCPServer(
    "helpdesk-data",
    instructions=(
        "Employee, asset and ticket data for the Northwind helpdesk. "
        "All tools are read-only except create_ticket and update_ticket_status."
    ),
)

_backend = None


def backend():
    """Lazily connect so importing this module never opens a socket."""
    global _backend
    if _backend is None:
        _backend = build_backend()
    return _backend


def _ok(**payload) -> dict:
    return {"ok": True, **payload}


def _fail(error: Exception) -> dict:
    return {"ok": False, "error": str(error)}


@server.tool()
def get_employee(email: str) -> dict:
    """Look up one employee by work email. Returns name, department, title, manager and location."""
    try:
        employee = backend().get_employee(email)
        if not employee:
            return _fail(BackendError(f"no employee record for {email}"))
        return _ok(employee=employee)
    except BackendError as exc:
        return _fail(exc)


@server.tool()
def list_assets(email: str) -> dict:
    """List the hardware assets assigned to an employee."""
    try:
        return _ok(assets=backend().list_assets(email))
    except BackendError as exc:
        return _fail(exc)


@server.tool()
def list_tickets(employee_email: str, status: str = "all") -> dict:
    """List an employee's tickets. status is one of all, open, in_progress, resolved, closed."""
    try:
        return _ok(tickets=backend().list_tickets(employee_email, status))
    except BackendError as exc:
        return _fail(exc)


@server.tool()
def create_ticket(employee_email: str, title: str, category: str,
                  description: str = "", priority: str = "normal") -> dict:
    """Create an IT or HR ticket for an employee.

    category: hardware, software, network, access, payroll, hr, facilities, other.
    priority: low, normal, high, urgent.
    """
    try:
        ticket = backend().create_ticket(employee_email, title, category, priority, description)
        return _ok(ticket=ticket)
    except BackendError as exc:
        return _fail(exc)


@server.tool()
def update_ticket_status(ticket_id: int, status: str) -> dict:
    """Change a ticket's status. status: open, in_progress, resolved, closed."""
    try:
        ticket = backend().update_ticket_status(ticket_id, status)
        if ticket is None:
            return _fail(BackendError(f"no ticket with id {ticket_id}"))
        return _ok(ticket=ticket)
    except BackendError as exc:
        return _fail(exc)


@server.tool()
def search_employees(department: str) -> dict:
    """List employees whose department contains the given text."""
    try:
        return _ok(employees=backend().search_employees(department))
    except BackendError as exc:
        return _fail(exc)


@server.tool()
def get_policy_acknowledgements(email: str) -> dict:
    """List the policy documents an employee has acknowledged, with dates."""
    try:
        return _ok(acknowledgements=backend().get_policy_acknowledgements(email))
    except BackendError as exc:
        return _fail(exc)


@server.tool()
def schema_info() -> dict:
    """Describe the enums this server accepts, so a caller does not have to guess."""
    return _ok(categories=CATEGORIES, priorities=PRIORITIES, statuses=STATUSES)


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
