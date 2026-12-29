from fastapi.testclient import TestClient

from chat.main import app


def test_health_answers_once_the_chat_has_started() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
