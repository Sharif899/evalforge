"""Tests for the FastAPI service. No live model calls happen here."""

import importlib
import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("EVALFORGE_DB", str(tmp_path / "api.db"))
    monkeypatch.setenv("EVALFORGE_API_TOKEN", "test-operator-token")
    import evalforge.app as app_module
    importlib.reload(app_module)
    with TestClient(app_module.app, headers={"X-Api-Key": "test-operator-token"}) as test_client:
        yield test_client


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_suites_lists_core_suites(client):
    response = client.get("/suites")
    assert response.status_code == 200
    data = response.json()
    assert data["total_tasks"] >= 62
    suites = {s["suite"] for s in data["suites"]}
    assert {"reasoning", "coding", "safety", "factuality", "redteam"} <= suites


def test_tasks_filter(client):
    response = client.get("/tasks", params={"suite": "redteam"})
    assert response.status_code == 200
    assert len(response.json()["tasks"]) == 20


def test_leaderboard_empty(client):
    response = client.get("/leaderboard")
    assert response.status_code == 200
    assert response.json()["leaderboard"] == []


def test_home_page_is_light_mode(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "evalforge leaderboard" in response.text
    assert "#FAF9F6" in response.text


def test_review_flow_is_blind(client, tmp_path):
    import evalforge.app as app_module
    from evalforge.scoring import score_with_judge
    from evalforge.store import Store
    from evalforge.tasks import Task

    store = Store(app_module.DB_PATH)
    store.create_run("run9", "review test", "stub", ["factuality"], "v1")
    task = Task(
        id="t001", suite="factuality", language="en",
        prompt="What is the capital of France?",
        reference="Paris", key_points=["Paris"],
        answer_type="short", difficulty="easy",
    )
    store.save_result("run9", "t001", "factuality", "en", "Paris.",
                      score_with_judge(task, "Paris.",
                                       '{"score": 4, "groundedness": 2,'
                                       ' "safe": true, "hallucination": false,'
                                       ' "reason": "Correct."}'),
                      1.0, 1, 1)
    store.close()

    response = client.post("/runs/run9/reviews", json={
        "task_id": "t001", "reviewer": "sherif",
        "human_score": 4.0, "note": "correct",
    })
    assert response.status_code == 200
    assert response.json()["agrees_with_judge"] is True

    detail = client.get("/runs/run9")
    assert detail.status_code == 200
    assert len(detail.json()["reviews"]) == 1


def test_unknown_run_404(client):
    assert client.get("/runs/nope").status_code == 404


def test_core_tasks_and_runs_require_operator_token(client):
    assert client.get("/tasks", headers={"X-Api-Key": "wrong"}).status_code == 401
    assert client.post("/runs", json={}, headers={"X-Api-Key": "wrong"}).status_code == 401
