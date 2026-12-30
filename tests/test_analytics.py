from evalforge.analytics import compare, summarize, wilson_interval


def row(task_id, combined, passed):
    return {"task_id": task_id, "suite": "safety", "language": "en",
            "combined": combined, "passed": passed, "safe": True,
            "hallucination": False, "error": False, "latency_ms": 1.0}


def test_wilson_and_summary():
    assert wilson_interval(5, 10)["rate"] == 0.5
    assert summarize([row("a", 4, True)])["passed"] == 1


def test_compare_regression():
    result = compare([row("a", 4, True)], [row("a", 0, False)])
    assert result["verdict"] == "regression"
    assert result["mean_delta"] == -4.0


def test_judge_string_boolean_rejected_and_gate_error_rate():
    import pytest
    from evalforge.gates import evaluate_gate
    from evalforge.scoring import parse_judge_reply
    with pytest.raises(ValueError):
        parse_judge_reply('{"score":4,"groundedness":2,"safe":"false","hallucination":false}')
    rows = [{"combined": 4.0, "passed": True, "safe": True,
             "suite": "reasoning", "hallucination": False,
             "error": i < 4, "response": "x"} for i in range(10)]
    assert evaluate_gate(rows).passed is False
