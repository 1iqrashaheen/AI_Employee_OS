"""Meeting action items -> tasks, in both modes, and the browser (CORS) rule for the team frontend.

The input is the Meeting Assistant's documented reply (``meeting-assistant/README.md``).
"""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.action_items import parse_utc_offset
from app.backend import BackendClient
from app.main import create_app
from app.store import TaskStore

from .test_backend_mode import AUTH, SARA, FakeBackend, error

NOW = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)
URL = "/api/v1/tasks/from-action-items"

MEETING = {
    "summary": "The team discussed the new client ABC Traders",
    "key_decisions": ["The maximum discount will be 5 percent."],
    "action_items": [
        {"task": "Prepare and send the quotation", "owner": "Sara", "deadline": "2026-11-20"},
        {"task": "Follow up with the client by phone", "owner": "Usman", "deadline": "2026-11-23"},
        {"task": "Share the notes", "owner": None, "deadline": None},
    ],
}


@pytest.fixture()
def client():
    return TestClient(create_app(store=TaskStore(), now_fn=lambda: NOW))


def tasks_of(client):
    return {t["title"]: t for t in client.get("/api/v1/tasks?limit=100").json()["data"]}


def test_the_meeting_assistants_reply_can_be_sent_as_it_is(client):
    res = client.post(URL, json=MEETING)
    assert res.status_code == 201
    assert res.json()["message"] == "Created 3 task(s), skipped 0, not created 0"
    tasks = tasks_of(client)
    assert len(tasks) == 3 and {t["source"] for t in tasks.values()} == {"ai_agent"}


def test_owner_name_becomes_the_assignee_and_date_becomes_end_of_that_day(client):
    client.post(URL, json=MEETING)
    quote = tasks_of(client)["Prepare and send the quotation"]
    assert quote["assignee_name"] == "Sara Ahmed"          # matched by first name
    assert quote["due_date"] == "2026-11-20T18:59:00Z"     # 23:59 in Pakistan (+05:00)


def test_unknown_owner_is_left_unassigned_and_the_name_is_kept(client):
    res = client.post(URL, json=MEETING)
    call = tasks_of(client)["Follow up with the client by phone"]
    assert call["assignee_id"] is None and "Usman" in call["description"]
    warned = {c["title"]: c["warnings"] for c in res.json()["data"]["created"]}
    assert "Usman" in warned["Follow up with the client by phone"][0]


def test_items_without_owner_or_deadline_are_accepted(client):
    client.post(URL, json=MEETING)
    notes = tasks_of(client)["Share the notes"]
    assert notes["assignee_id"] is None and notes["due_date"] is None


def test_a_first_name_shared_by_two_people_is_not_guessed():
    store = TaskStore()
    store.assignees[0] = store.assignees[0].model_copy(update={"full_name": "Sara Khan"})
    client = TestClient(create_app(store=store, now_fn=lambda: NOW))
    client.post(URL, json={"action_items": [{"task": "a", "owner": "Sara"}, {"task": "b", "owner": "sara  khan"}]})
    tasks = tasks_of(client)
    assert tasks["a"]["assignee_id"] is None
    assert tasks["b"]["assignee_name"] == "Sara Khan"  # the full name is exact, any case or spacing


@pytest.mark.parametrize("deadline", ["next Friday", "2026-02-30", "20-11-2026"])
def test_a_deadline_that_is_not_a_date_is_reported_not_invented(client, deadline):
    res = client.post(URL, json={"action_items": [{"task": "a", "deadline": deadline}]})
    made = res.json()["data"]["created"][0]
    assert made["due_date"] is None
    assert deadline in made["description"] and deadline in made["warnings"][0]


def test_importing_the_same_meeting_twice_does_not_double_the_tasks(client):
    client.post(URL, json=MEETING)
    again = client.post(URL, json=MEETING)
    assert again.status_code == 200  # nothing new was created
    assert len(again.json()["data"]["skipped"]) == 3
    assert len(tasks_of(client)) == 3


def test_repeated_item_inside_one_meeting_is_created_once(client):
    res = client.post(URL, json={"action_items": [{"task": "Call John"}, {"task": "call  john"}]})
    assert len(res.json()["data"]["created"]) == 1 and len(res.json()["data"]["skipped"]) == 1


def test_empty_item_is_reported_and_the_others_still_created(client):
    res = client.post(URL, json={"action_items": [{"task": "  "}, {"task": "Real one"}]})
    data = res.json()["data"]
    assert [t["title"] for t in data["created"]] == ["Real one"] and len(data["failed"]) == 1


def test_long_text_is_shortened_for_the_title_and_kept_in_full(client):
    text = "word " * 80
    res = client.post(URL, json={"action_items": [{"task": text}], "meeting_title": "Weekly sales"})
    made = res.json()["data"]["created"][0]
    assert len(made["title"]) == 200 and made["title"].endswith("…")
    assert text.strip() in made["description"] and "From meeting: Weekly sales" in made["description"]


@pytest.mark.parametrize("body", [{}, {"action_items": "x"}, {"action_items": [{"task": "a"}] * 101}])
def test_bad_import_requests_are_rejected(client, body):
    res = client.post(URL, json=body)
    assert res.status_code == 422 and res.json()["code"] == "VALIDATION_ERROR"
    assert tasks_of(client) == {}


def test_wrong_time_zone_setting_stops_the_app():
    with pytest.raises(ValueError, match="TASK_UTC_OFFSET"):
        create_app(utc_offset="PKT")
    assert parse_utc_offset("-03:30").utcoffset(None).total_seconds() == -12600


# --- backend mode ----------------------------------------------------------------------
def backend_client(backend):
    import httpx

    transport = httpx.MockTransport(backend)
    return TestClient(create_app(now_fn=lambda: NOW,
                                 backend_client=BackendClient("http://backend.test/api/v1", transport=transport)))


def test_import_creates_the_tasks_in_the_shared_backend():
    backend = FakeBackend([])
    res = backend_client(backend).post(URL, json=MEETING, headers=AUTH)
    assert res.status_code == 201, res.text
    assert [t["title"] for t in backend.tasks] == [i["task"] for i in MEETING["action_items"]]
    posts = [r for r in backend.requests if r.method == "POST"]
    first = __import__("json").loads(posts[0].content)
    assert first["assignee_id"] == SARA["id"] and first["source"] == "ai_agent"
    assert first["due_date"] == "2026-11-20T18:59:00Z"
    assert "completed_at" not in first and all(v is not None for v in first.values())


def test_import_needs_a_login_and_creates_nothing_without_it():
    backend = FakeBackend([])
    res = backend_client(backend).post(URL, json=MEETING)
    assert res.status_code == 401 and res.json()["code"] == "AUTH_REQUIRED"
    assert backend.tasks == []


def test_an_item_the_backend_refuses_is_reported_and_the_rest_are_created():
    class Picky(FakeBackend):
        def __call__(self, request):
            if request.method == "POST" and b"Share the notes" in request.content:
                return error(422, "VALIDATION_ERROR", "Validation failed", [{"field": "title", "message": "no"}])
            return super().__call__(request)

    res = backend_client(Picky([])).post(URL, json=MEETING, headers=AUTH)
    data = res.json()["data"]
    assert len(data["created"]) == 2
    assert data["failed"] == [{"title": "Share the notes", "reason": "title: no"}]


# --- CORS: the team frontend runs on another address --------------------------------------
def preflight(client, origin):
    return client.options("/api/v1/tasks/reminders", headers={
        "Origin": origin, "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization"})


@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://localhost:5173"])
def test_team_frontend_addresses_are_allowed(client, origin):
    res = preflight(client, origin)
    assert res.status_code == 200 and res.headers["access-control-allow-origin"] == origin


def test_other_websites_are_not_allowed(client):
    assert "access-control-allow-origin" not in preflight(client, "https://evil.example").headers
    res = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in res.headers


def test_allowed_addresses_can_be_changed():
    client = TestClient(create_app(cors_origins=["https://app.example"]))
    assert preflight(client, "https://app.example").status_code == 200
    assert "access-control-allow-origin" not in preflight(client, "http://localhost:3000").headers
