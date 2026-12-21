"""The MCP boundary, tested through a real MCP session over stdio.

Nothing here mocks the protocol: each test starts the server as a subprocess and
talks to it the way the agent does.
"""

import pytest

from helpdesk.mcp_client import ALLOWED_TOOLS, MCPToolClient, ToolNotAllowed

EMPLOYEE = "arjun.mehta@northwind.example"


@pytest.fixture
def client():
    with MCPToolClient() as session:
        yield session


async def test_server_exposes_exactly_the_allowlisted_tools(client):
    assert set(await client.list_tools()) == ALLOWED_TOOLS


async def test_get_employee_returns_the_manager(client):
    payload = await client.call_tool("get_employee", {"email": EMPLOYEE})
    assert payload["ok"]
    assert payload["employee"]["full_name"] == "Arjun Mehta"
    assert payload["employee"]["manager_email"] == "priya.raghavan@northwind.example"


async def test_unknown_employee_is_a_clean_failure(client):
    payload = await client.call_tool("get_employee", {"email": "nobody@northwind.example"})
    assert payload["ok"] is False
    assert "no employee record" in payload["error"]


async def test_create_ticket_round_trip(client):
    created = await client.call_tool("create_ticket", {
        "employee_email": EMPLOYEE,
        "title": "Badge reader rejects card at gate 2",
        "category": "access",
        "priority": "high",
        "description": "Started this morning.",
    })
    assert created["ok"]
    ticket = created["ticket"]
    assert ticket["status"] == "open"
    assert ticket["category"] == "access"

    listed = await client.call_tool("list_tickets", {"employee_email": EMPLOYEE})
    assert any(row["id"] == ticket["id"] for row in listed["tickets"])

    updated = await client.call_tool("update_ticket_status", {"ticket_id": ticket["id"], "status": "resolved"})
    assert updated["ticket"]["status"] == "resolved"


async def test_sql_injection_in_a_title_is_stored_as_text(client):
    hostile = "x'; DROP TABLE tickets; --"
    created = await client.call_tool("create_ticket", {
        "employee_email": EMPLOYEE, "title": hostile, "category": "other", "priority": "low",
    })
    assert created["ok"]
    assert created["ticket"]["title"] == hostile

    # The table is still there and the row is readable: the query was
    # parameterised, so the payload never became SQL.
    listed = await client.call_tool("list_tickets", {"employee_email": EMPLOYEE})
    assert listed["ok"]
    assert any(row["title"] == hostile for row in listed["tickets"])


async def test_invalid_enum_is_rejected_before_it_reaches_the_database(client):
    payload = await client.call_tool("create_ticket", {
        "employee_email": EMPLOYEE, "title": "test ticket", "category": "nonsense",
    })
    assert payload["ok"] is False
    assert "category must be one of" in payload["error"]


async def test_invalid_email_is_rejected(client):
    payload = await client.call_tool("list_tickets", {"employee_email": "not-an-email"})
    assert payload["ok"] is False


async def test_tool_off_the_allowlist_is_refused_before_sending(client):
    with pytest.raises(ToolNotAllowed):
        await client.call_tool("drop_everything", {})


async def test_schema_info_matches_the_validators(client):
    payload = await client.call_tool("schema_info", {})
    assert payload["ok"]
    assert "access" in payload["categories"]
    assert "urgent" in payload["priorities"]
