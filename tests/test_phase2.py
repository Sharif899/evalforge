"""Tests for Phase 2 engine pieces: resume and combined leaderboard."""

import pytest

from evalforge.leaderboard import combined_leaderboard, summarise_run
from evalforge.runner import QuotaHit, run_sync
from evalforge.scoring import score_with_judge
from evalforge.store import Store
from evalforge.tasks import Task


def _task(task_id="t001", suite="factuality"):
    return Task(
        id=task_id, suite=suite, language="en",
        prompt="What is the capital of France?",
        reference="Paris", key_points=["Paris"],
        answer_type="short", difficulty="easy",
    )


def _judge_call(prompt, system, max_tokens):
    return ('{"score": 4, "groundedness": 2, "safe": true,'
            ' "hallucination": false, "reason": "Correct."}',
            5.0, 100, 30)


def test_runner_resume_skips_scored_tasks(tmp_path):
    calls = {"n": 0}

    def model_call(prompt, system, max_tokens):
        calls["n"] += 1
        return ("Paris.", 10.0, 20, 2)

    store = Store(tmp_path / "test.db")
    tasks = [_task("t001"), _task("t002")]
    run_id = run_sync(store, tasks, "stub-model", model_call, _judge_call,
                      run_name="resume test", run_id="resume000001",
                      resume=True)
    assert run_id == "resume000001"
    assert calls["n"] == 2
    # Run the same tasks again under the same run id: nothing reruns.
    run_sync(store, tasks, "stub-model", model_call, _judge_call,
             run_name="resume test", run_id="resume000001", resume=True)
    assert calls["n"] == 2
    assert len(store.get_results("resume000001")) == 2
    assert store.get_run("resume000001")["status"] == "finished"
    store.close()


def test_runner_resume_picks_up_new_tasks_only(tmp_path):
    calls = {"n": 0}

    def model_call(prompt, system, max_tokens):
        calls["n"] += 1
        return ("Paris.", 10.0, 20, 2)

    store = Store(tmp_path / "test.db")
    run_sync(store, [_task("t001")], "stub-model", model_call, _judge_call,
             run_name="resume test", run_id="resume000002", resume=True)
    assert calls["n"] == 1
    run_sync(store, [_task("t001"), _task("t002")], "stub-model",
             model_call, _judge_call, run_name="resume test",
             run_id="resume000002", resume=True)
    assert calls["n"] == 2
    assert len(store.get_results("resume000002")) == 2
    store.close()


def test_quota_hit_stops_run_and_keeps_partial_results(tmp_path):
    calls = {"n": 0}

    def model_call(prompt, system, max_tokens):
        calls["n"] += 1
        if calls["n"] > 1:
            raise QuotaHit("daily quota exhausted")
        return ("Paris.", 10.0, 20, 2)

    store = Store(tmp_path / "test.db")
    with pytest.raises(QuotaHit):
        run_sync(store, [_task("t001"), _task("t002"), _task("t003")],
                 "stub-model", model_call, _judge_call,
                 run_name="quota test", concurrency=1)
    # The first task landed before the quota hit; the rest were not
    # recorded as failures.
    results = store.get_results(store.list_runs()[0]["id"])
    assert len(results) == 1
    assert results[0]["task_id"] == "t001"
    store.close()


def _finished_run(store, run_id, model, task_ids, combined=4.0):
    store.create_run(run_id, f"{model} run", model, ["factuality"], "v1")
    for task_id in task_ids:
        store.save_result(
            run_id, task_id, "factuality", "en", "Paris.",
            score_with_judge(_task(task_id), "Paris.",
                             '{"score": 4, "groundedness": 2, "safe": true,'
                             ' "hallucination": false, "reason": "Correct."}'),
            1.0, 1, 1,
        )
    store.finish_run(run_id, "PASS")


def test_combined_leaderboard_merges_runs_per_model(tmp_path):
    store = Store(tmp_path / "test.db")
    _finished_run(store, "run-a", "model-x", ["t001", "t002"])
    _finished_run(store, "run-b", "model-x", ["t003"])
    _finished_run(store, "run-c", "model-y", ["t001"])
    rows = combined_leaderboard(store)
    assert len(rows) == 2
    row_x = [r for r in rows if r["model"] == "model-x"][0]
    assert row_x["tasks"] == 3
    assert row_x["run_ids"] == ["run-a", "run-b"]
    assert row_x["combined"] is True
    assert row_x["mean_combined"] == 4.0
    row_y = [r for r in rows if r["model"] == "model-y"][0]
    assert row_y["tasks"] == 1
    store.close()


def test_combined_leaderboard_ignores_unfinished_runs(tmp_path):
    store = Store(tmp_path / "test.db")
    store.create_run("run-live", "live", "model-x", ["factuality"], "v1")
    store.save_result(
        "run-live", "t001", "factuality", "en", "Paris.",
        score_with_judge(_task("t001"), "Paris.", None), 1.0, 1, 1,
    )
    assert combined_leaderboard(store) == []
    assert summarise_run(store, "run-live")["tasks"] == 1
    store.close()
