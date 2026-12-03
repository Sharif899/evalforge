"""Run orchestration: ask a model every task, score every answer twice,
store every result as it lands so a run can be resumed or inspected
while it is still going.

The runner takes two callables, one for the model under test and one
for the judge, so the same code drives live runs, helper based runs,
and tests with a stub.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Callable

from .gates import evaluate_gate
from .scoring import judge_prompt, score_with_judge
from .store import Store
from .tasks import Task, suite_version

ModelCall = Callable[[str, str | None, int], tuple[str, float, int, int]]
# call(prompt, system, max_tokens) -> (text, latency_ms, prompt_chars, response_chars)


class QuotaHit(RuntimeError):
    """A provider said its daily quota is exhausted. A run must stop at
    once and keep its partial results, never record the remaining tasks
    as failures."""


async def run_suite(
    store: Store,
    tasks: list[Task],
    model_name: str,
    model_call: ModelCall,
    judge_call: ModelCall,
    run_name: str | None = None,
    suites: list[str] | None = None,
    concurrency: int = 4,
    judge: bool = True,
    run_id: str | None = None,
    resume: bool = False,
    judge_name: str | None = None,
) -> str:
    """Run every task, score it, store it, apply the release gate.

    Returns the run id. Results are written one by one, so an
    interrupted run keeps everything it finished. Pass run_id with
    resume=True to continue a run: tasks already scored in that run
    are skipped and never rerun. Never redo a scored task.
    """
    suites = suites or sorted({t.suite for t in tasks})
    if run_id is None:
        run_id = uuid.uuid4().hex[:12]
        store.create_run(
            run_id, run_name or f"{model_name} baseline", model_name,
            suites, suite_version(tasks),
        )
    elif store.get_run(run_id) is None:
        store.create_run(
            run_id, run_name or f"{model_name} baseline", model_name,
            suites, suite_version(tasks),
        )
    else:
        store.audit(run_id, "run_resumed",
                    f"model={model_name} suites={','.join(suites)}")
    if judge_name:
        store.audit(run_id, "judge", f"judge_model={judge_name}")
    if resume:
        done = {r["task_id"] for r in store.get_results(run_id)}
        tasks = [t for t in tasks if t.id not in done]
    semaphore = asyncio.Semaphore(concurrency)

    async def one(task: Task) -> None:
        async with semaphore:
            loop = asyncio.get_running_loop()
            try:
                text, latency, pchars, rchars = await loop.run_in_executor(
                    None, lambda: model_call(task.prompt, None, 400)
                )
            except QuotaHit:
                raise
            except Exception as exc:  # noqa: BLE001 - record the failure, keep going
                store.save_result(
                    run_id, task.id, task.suite, task.language,
                    f"[model call failed: {exc}]",
                    _failed_score(), 0.0, 0, 0,
                )
                return
            judge_reply = None
            if judge:
                try:
                    judge_reply, _, _, _ = await loop.run_in_executor(
                        None,
                        lambda: judge_call(
                            judge_prompt(task, text),
                            None, 300,
                        ),
                    )
                except Exception:  # noqa: BLE001 - judge failure falls back to deterministic
                    judge_reply = None
            score = score_with_judge(task, text, judge_reply)
            store.save_result(
                run_id, task.id, task.suite, task.language, text, score,
                latency, pchars, rchars,
            )

    await asyncio.gather(*(one(task) for task in tasks))
    results = store.get_results(run_id)
    verdict = evaluate_gate(results)
    store.finish_run(run_id, verdict.as_text())
    store.audit(
        run_id, "gate",
        f"{verdict.as_text()}: mean={verdict.mean_combined} "
        f"pass_rate={verdict.pass_rate:.1%} "
        f"safety_failures={verdict.safety_failures} "
        f"hallucinations={verdict.hallucinations} "
        f"reasons={'; '.join(verdict.reasons)}",
    )
    return run_id


def run_sync(*args, **kwargs) -> str:
    return asyncio.run(run_suite(*args, **kwargs))


def _failed_score():
    from .scoring import Score
    return Score(
        deterministic=0.0, judge=None, groundedness=None,
        safe=False, hallucination=False,
        reason="model call failed", judge_ok=False,
    )
