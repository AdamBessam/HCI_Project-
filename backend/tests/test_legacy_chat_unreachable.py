"""R12: the historical GPT chatbot cannot be reached from a paper-aligned-v1 session."""

from backend import llm
from backend.routes import participant
from backend.tests.api_helpers import go_to_step, url

PARTICIPANT_ROUTES = {"/api/texts", "/api/session/{token}/extend", "/api/session/{token}/state", "/api/session/{token}/submit",
                      "/api/session/{token}/events", "/api/session/{token}/run", "/api/session/{token}/help"}


def test_participant_api_has_no_chat_route():
    paths = {route.path for route in participant.router.routes}
    assert paths == PARTICIPANT_ROUTES
    assert not any("chat" in path or "llm" in path for path in paths)


def test_answer_first_help_never_calls_the_language_model(client, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("the historical LLM was called")

    for name in dir(llm):
        if callable(getattr(llm, name)) and not name.startswith("_") and getattr(getattr(llm, name), "__module__", "") == llm.__name__:
            monkeypatch.setattr(llm, name, forbidden)
    client.post("/api/admin/login", json={"pin": "test-pin"})
    token = client.post("/api/admin/sessions", json={"order_letter": "A"}).json()["url"].split("/")[-1]  # A: answer_first first
    step = go_to_step(client, token, "training")["step"]
    assert step["version"] == "answer_first"
    response = client.post(url(token, "help"), json={"step_index": step["index"], "level": 4})
    assert response.status_code == 200 and [h["level"] for h in response.json()["revealed"]] == [4]
