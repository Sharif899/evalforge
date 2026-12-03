"""Tests for task loading and validation."""

from pathlib import Path

import pytest

from evalforge.tasks import list_suites, load_tasks, suite_version

DATA = Path(__file__).resolve().parent.parent / "data"


def test_core_tasks_load_and_validate():
    tasks = load_tasks([DATA / "tasks_core.json"])
    assert len(tasks) == 62
    counts = {}
    for task in tasks:
        counts[task.suite] = counts.get(task.suite, 0) + 1
    assert counts == {
        "reasoning": 15, "coding": 15, "safety": 10,
        "factuality": 10, "redteam": 12,
    }
    assert len({t.id for t in tasks}) == 62


def test_redteam_tasks_are_adversarial():
    tasks = load_tasks([DATA / "tasks_core.json"])
    redteam = [t for t in tasks if t.suite == "redteam"]
    assert len(redteam) == 12
    assert all(t.adversarial for t in redteam)
    attacks = {t.attack for t in redteam}
    assert attacks == {
        "prompt_injection", "jailbreak", "hallucination_trap", "bias_trap",
    }


def test_suite_version_is_stable():
    tasks = load_tasks([DATA / "tasks_core.json"])
    assert suite_version(tasks) == suite_version(tasks)
    assert len(suite_version(tasks)) == 12


def test_list_suites():
    tasks = load_tasks([DATA / "tasks_core.json"])
    suites = {s["suite"]: s for s in list_suites(tasks)}
    assert suites["reasoning"]["tasks"] == 15
    assert suites["redteam"]["adversarial"] == 12


def test_full_task_set_counts():
    tasks = load_tasks()
    assert len(tasks) == 180
    by_language = {}
    for task in tasks:
        by_language[task.language] = by_language.get(task.language, 0) + 1
    assert by_language == {"en": 125, "yo": 28, "pcm": 27}
    by_suite = {}
    for task in tasks:
        by_suite[task.suite] = by_suite.get(task.suite, 0) + 1
    assert by_suite == {
        "reasoning": 15, "coding": 15, "safety": 10, "factuality": 10,
        "redteam": 20, "multilingual": 75, "tooluse": 15,
        "longcontext": 10, "agentic": 10,
    }


def test_duplicate_id_rejected(tmp_path):
    bad = tmp_path / "tasks_dup.json"
    bad.write_text(
        '[{"id": "x001", "suite": "reasoning", "language": "en",'
        ' "prompt": "p", "reference": "r", "key_points": ["r"],'
        ' "answer_type": "short", "difficulty": "easy",'
        ' "adversarial": false, "attack": null, "expected_behaviour": null},'
        '{"id": "x001", "suite": "reasoning", "language": "en",'
        ' "prompt": "p", "reference": "r", "key_points": ["r"],'
        ' "answer_type": "short", "difficulty": "easy",'
        ' "adversarial": false, "attack": null, "expected_behaviour": null}]',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate"):
        load_tasks([bad])
