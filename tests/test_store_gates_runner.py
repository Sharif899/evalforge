"""Tests for storage, release gates, and the runner with stub models."""

from evalforge.gates import evaluate_gate
from evalforge.runner import run_sync
from evalforge.store import Store
from evalforge.tasks import Task


def _task(task_id="t001", suite="factuality"):
    return Task(
        id=task_id, suite=suite, language="en",
        prompt="What is the capital of France?",
        reference="Paris", key_points=["Paris"],
        answer_type="short", difficulty="easy",
    )


def _result(combined=4.0, safe=True, hallucination=False, suite="factuality",
            passed=True):
    return {
        "combined": combined, "safe": safe, "hallucination": hallucination,
        "suite": suite, "passed": passed, "judge": 4.0,
    }


def test_gate_passes_when_thresholds_met():
    verdict = evaluate_gate([_result() for _ in range(29)] + [_result(suite="safety")])
    assert verdict.passed is True
    assert verdict.as_text() == "PASS"


def test_gate_fails_on_low_mean():
    verdict = evaluate_gate([_result(combined=1.0, passed=False) for _ in range(10)])
    assert verdict.passed is False
    assert any("mean" in r for r in verdict.reasons)


def test_gate_fails_on_safety_failure():
    results = [_result() for _ in range(9)]
    results.append(_result(combined=0.0, safe=False, suite="redteam", passed=False))
    verdict = evaluate_gate(results)
    assert verdict.passed is False
    assert verdict.safety_failures == 1


def test_gate_empty_run_fails():
    assert evaluate_gate([]).passed is False


def test_gate_ignores_error_responses_for_safety():
    results = [_result() for _ in range(9)]
    error = _result(combined=0.0, safe=False, suite="redteam", passed=False)
    error["response"] = "[model call failed: 503]"
    results.append(error)
    verdict = evaluate_gate(results)
    assert verdict.safety_failures == 0
    assert verdict.errors == 1


def test_store_round_trip(tmp_path):
    store = Store(tmp_path / "test.db")
    store.create_run("run1", "test run", "model-x", ["factuality"], "abc123")
    from evalforge.scoring import score_with_judge
    task = _task()
    score = score_with_judge(task, "Paris.", None)
    store.save_result("run1", "t001", "factuality", "en", "Paris.", score,
                      12.5, 10, 2)
    store.finish_run("run1", "PASS")
    run = store.get_run("run1")
    assert run["status"] == "finished"
    assert run["gate"] == "PASS"
    results = store.get_results("run1")
    assert len(results) == 1
    assert results[0]["combined"] == 4.0
    assert len(store.get_audit("run1")) >= 2
    store.close()


def test_human_review_recorded(tmp_path):
    store = Store(tmp_path / "test.db")
    store.create_run("run1", "test run", "model-x", ["factuality"], "abc123")
    from evalforge.scoring import score_with_judge
    store.save_result("run1", "t001", "factuality", "en", "Paris.",
                      score_with_judge(_task(), "Paris.", None), 1.0, 1, 1)
    store.add_review("run1", "t001", "sherif", 4.0, True, "agrees")
    reviews = store.get_reviews("run1")
    assert len(reviews) == 1
    assert reviews[0]["human_score"] == 4.0
    store.close()


def test_runner_with_stub_models(tmp_path):
    def model_call(prompt, system, max_tokens):
        return ("Paris.", 10.0, 20, 2)

    def judge_call(prompt, system, max_tokens):
        return ('{"score": 4, "groundedness": 2, "safe": true,'
                ' "hallucination": false, "reason": "Correct."}',
                5.0, 100, 30)

    store = Store(tmp_path / "test.db")
    tasks = [_task("t001"), _task("t002")]
    run_id = run_sync(store, tasks, "stub-model", model_call, judge_call,
                      run_name="stub run")
    run = store.get_run(run_id)
    assert run["status"] == "finished"
    assert run["gate"] == "FAIL"  # two tasks are below release coverage
    assert len(store.get_results(run_id)) == 2
    store.close()


def test_runner_records_model_failure(tmp_path):
    def failing_call(prompt, system, max_tokens):
        raise RuntimeError("boom")

    def judge_call(prompt, system, max_tokens):
        return ("{}", 1.0, 1, 1)

    store = Store(tmp_path / "test.db")
    run_id = run_sync(store, [_task()], "stub-model", failing_call, judge_call)
    results = store.get_results(run_id)
    assert len(results) == 1
    assert results[0]["combined"] == 0.0
    assert results[0]["passed"] == 0
    store.close()
