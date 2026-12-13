import json

from starlette.requests import Request

from app.errors import problem


def fake_request(request_id: str) -> Request:
    request = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
    request.state.request_id = request_id
    return request


def test_problem_has_five_fields_and_extras_on_top() -> None:
    r = problem(fake_request("probe-1"), 409, title="Колода в архіві", detail="d", deck_id=7)
    body = json.loads(bytes(r.body))
    # власне поле поруч зі стандартними, а не вкладене: без extra="allow" його не буде
    assert body == {
        "type": "about:blank",
        "title": "Колода в архіві",
        "status": 409,
        "detail": "d",
        "instance": "urn:flashcards:case:probe-1",
        "deck_id": 7,
    }


def test_problem_media_type_and_case_header() -> None:
    r = problem(fake_request("probe-2"), 404, title="Ресурс не знайдено")
    assert r.status_code == 404
    assert r.headers["content-type"] == "application/problem+json"
    assert r.headers["x-request-id"] == "probe-2"
