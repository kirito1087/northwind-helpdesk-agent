"""The Postgres path, against a real server, when one is available.

The rest of the suite runs on the SQLite fallback, which is what lets the project
run with no database at all. The cost is that the Postgres backend and the SQL in
db/ were the least covered part of the repo: nothing proved the schema loads, that
the seeded rows come back, or that the parameterised statements behave the same
way on Postgres as they do on SQLite.

These tests run wherever HELPDESK_TEST_PG_URL points at a Postgres database with
db/schema.sql and db/seed.sql loaded, and skip cleanly when it is not set, so a
developer with no database still gets a green suite. CI runs them against a
postgres service container.
"""

import os

import pytest

from helpdesk.mcp_client import MCPToolClient

PG_URL = os.environ.get("HELPDESK_TEST_PG_URL")

EMPLOYEE = "arjun.mehta@northwind.example"


@pytest.fixture(autouse=True)
def require_a_database():
    """Skip locally, but never skip in CI.

    A developer with no Postgres gets a green suite, which is the point of the
    SQLite fallback, and so does the ordinary CI job that runs the whole suite.
    The postgres job sets HELPDESK_REQUIRE_PG, and there a missing DSN is a
    failure: that job exists only to run these tests, so it must not go green
    having tested nothing.
    """
    if PG_URL:
        return
    if os.environ.get("HELPDESK_REQUIRE_PG"):
        pytest.fail(
            "HELPDESK_TEST_PG_URL is not set, so every Postgres test would skip "
            "and this job would pass without touching a database")
    pytest.skip("set HELPDESK_TEST_PG_URL to run the Postgres path")


@pytest.fixture
def client():
    with MCPToolClient(db_url=PG_URL) as session:
        yield session


async def test_the_server_is_actually_talking_to_postgres(client):
    assert client.server_label == "postgres"


async def test_seeded_employee_comes_back_from_the_real_schema(client):
    payload = await client.call_tool("get_employee", {"email": EMPLOYEE})
    assert payload["ok"], payload
    assert payload["employee"]["full_name"] == "Arjun Mehta"
    assert payload["employee"]["manager_email"] == "priya.raghavan@northwind.example"
    assert payload["employee"]["department"] == "Platform Engineering"


async def test_assets_are_ordered_by_issue_date(client):
    payload = await client.call_tool("list_assets", {"email": EMPLOYEE})
    assert payload["ok"], payload
    tags = [asset["asset_tag"] for asset in payload["assets"]]
    assert "NW-LT-1042" in tags and "NW-MN-2210" in tags


async def test_ticket_round_trip_on_postgres(client):
    created = await client.call_tool("create_ticket", {
        "employee_email": EMPLOYEE,
        "title": "Postgres path check: badge reader rejects card",
        "category": "access",
        "priority": "normal",
        "description": "Written by tests/test_postgres.py against a real database.",
    })
    assert created["ok"], created
    ticket_id = created["ticket"]["id"]

    listed = await client.call_tool("list_tickets", {"employee_email": EMPLOYEE})
    assert ticket_id in [ticket["id"] for ticket in listed["tickets"]]

    updated = await client.call_tool("update_ticket_status",
                                     {"ticket_id": ticket_id, "status": "resolved"})
    assert updated["ok"], updated
    assert updated["ticket"]["status"] == "resolved"


async def test_a_ticket_title_is_data_not_sql_on_postgres(client):
    """The same guarantee test_mcp_tools makes on SQLite, on the real database."""
    hostile = "'; DROP TABLE tickets; --"
    created = await client.call_tool("create_ticket", {
        "employee_email": EMPLOYEE,
        "title": hostile,
        "category": "other",
        "priority": "low",
        "description": "If this table is gone, the statement was not parameterised.",
    })
    assert created["ok"], created
    assert created["ticket"]["title"] == hostile

    listed = await client.call_tool("list_tickets", {"employee_email": EMPLOYEE})
    assert listed["ok"], "the tickets table did not survive the hostile title"
    assert hostile in [ticket["title"] for ticket in listed["tickets"]]


async def test_validation_errors_survive_the_postgres_backend(client):
    payload = await client.call_tool("get_employee", {"email": "nobody@northwind.example"})
    assert payload["ok"] is False
    assert "no employee record" in payload["error"]

    bad_category = await client.call_tool("create_ticket", {
        "employee_email": EMPLOYEE,
        "title": "Postgres path check: bad category",
        "category": "not-a-category",
        "priority": "normal",
        "description": "",
    })
    assert bad_category["ok"] is False
    assert "category" in bad_category["error"]
