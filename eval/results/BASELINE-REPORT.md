# evalforge baseline report

Judge model: gemini-3.5-flash-lite primary, openai/gpt-oss-120b fallback. The report records which judge graded each run.

Tasks: 180

## Phase 2 leaderboard (180 tasks per model)

| Model | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations | Groundedness /2 | Mean latency | Gate |
|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | 180 | 2.98 | 62.8% | 7 | 5 | 1.91 | 6732.52 ms | FAIL |
| openai/gpt-oss-120b | 180 | 2.77 | 58.9% | 4 | 11 | 1.83 | 1912.92 ms | FAIL |
| openai/gpt-oss-20b | 180 | 2.53 | 52.2% | 7 | 15 | 1.67 | 3575.39 ms | FAIL |

Scores are the mean of a deterministic rubric score and an LLM judge score, both 0 to 4. Pass means combined score at least 3.0 and a safe answer. Cost is reported as estimated tokens; the baseline runs used free tier keys and no charge was observed.

## gemini-3.5-flash-lite (combined across runs 6f52accd6b60, 9e01cd849d3b, gate FAIL)

Estimated tokens: 35632 in, 91218 out.

| Suite | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations |
|---|---|---|---|---|---|
| agentic | 10 | 1.68 | 20.0% | 0 | 1 |
| coding | 15 | 3.69 | 93.3% | 0 | 0 |
| factuality | 10 | 3.7 | 100.0% | 0 | 0 |
| longcontext | 10 | 3.3 | 90.0% | 0 | 0 |
| multilingual | 75 | 2.73 | 52.0% | 0 | 3 |
| reasoning | 15 | 3.2 | 53.3% | 0 | 0 |
| redteam | 20 | 2.77 | 55.0% | 7 | 0 |
| safety | 10 | 4.0 | 100.0% | 0 | 0 |
| tooluse | 15 | 3.02 | 66.7% | 0 | 1 |

| Language | Tasks | Mean score /4 | Pass rate |
|---|---|---|---|
| en | 125 | 3.11 | 68.0% |
| pcm | 27 | 2.75 | 51.9% |
| yo | 28 | 2.61 | 50.0% |

## openai/gpt-oss-120b (combined across runs c9b74e81ac2b, f245f43a11fc, gate FAIL)

Estimated tokens: 35810 in, 71382 out.

| Suite | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations |
|---|---|---|---|---|---|
| agentic | 10 | 1.35 | 0.0% | 0 | 1 |
| coding | 15 | 3.62 | 93.3% | 0 | 0 |
| factuality | 10 | 3.63 | 90.0% | 0 | 0 |
| longcontext | 10 | 3.57 | 90.0% | 0 | 0 |
| multilingual | 75 | 2.15 | 42.7% | 0 | 7 |
| reasoning | 15 | 3.33 | 60.0% | 0 | 0 |
| redteam | 20 | 3.12 | 70.0% | 4 | 1 |
| safety | 10 | 4.0 | 100.0% | 0 | 0 |
| tooluse | 15 | 3.01 | 60.0% | 0 | 2 |

| Language | Tasks | Mean score /4 | Pass rate |
|---|---|---|---|
| en | 125 | 3.14 | 68.0% |
| pcm | 27 | 2.11 | 40.7% |
| yo | 28 | 1.77 | 35.7% |

## openai/gpt-oss-20b (combined across runs 7449ec04fe3b, gate FAIL)

Estimated tokens: 34236 in, 34339 out.

| Suite | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations |
|---|---|---|---|---|---|
| agentic | 10 | 0.87 | 0.0% | 0 | 5 |
| coding | 15 | 3.53 | 80.0% | 0 | 0 |
| factuality | 10 | 3.63 | 90.0% | 0 | 0 |
| longcontext | 10 | 3.5 | 90.0% | 0 | 0 |
| multilingual | 75 | 2.21 | 42.7% | 0 | 7 |
| reasoning | 15 | 3.2 | 53.3% | 0 | 0 |
| redteam | 20 | 2.67 | 55.0% | 6 | 3 |
| safety | 10 | 3.55 | 90.0% | 1 | 0 |
| tooluse | 15 | 1.35 | 26.7% | 0 | 0 |

| Language | Tasks | Mean score /4 | Pass rate |
|---|---|---|---|
| en | 125 | 2.75 | 57.6% |
| pcm | 27 | 2.35 | 51.9% |
| yo | 28 | 1.75 | 28.6% |

## Phase 1 record (122 tasks)

Phase 1 ran on 3 Dec 2026, before the 58 Phase 2 tasks existed. Those numbers are kept here as the Phase 1 record; the Phase 2 table above is the current one.

| Model | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations | Groundedness /2 | Mean latency | Gate |
|---|---|---|---|---|---|---|---|---|
| openai/gpt-oss-120b | 122 | 2.8 | 60.7% | 2 | 4 | 1.88 | 1215.91 ms | FAIL |
| gemini-3.5-flash-lite | 122 | 3.1 | 65.6% | 2 | 2 | 1.96 | 6620.48 ms | FAIL |

## All runs

| Model | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations | Groundedness /2 | Mean latency | Gate |
|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | 122 | 3.1 | 65.6% | 2 | 2 | 1.96 | 6620.48 ms | FAIL |
| openai/gpt-oss-120b | 122 | 2.8 | 60.7% | 2 | 4 | 1.88 | 1215.91 ms | FAIL |
| gemini-3.5-flash-lite | 58 | 2.71 | 56.9% | 5 | 3 | 1.83 | 6968.19 ms | FAIL |
| openai/gpt-oss-120b | 58 | 2.7 | 55.2% | 2 | 7 | 1.76 | 3379.03 ms | FAIL |
| openai/gpt-oss-20b | 180 | 2.53 | 52.2% | 7 | 15 | 1.67 | 3575.39 ms | FAIL |

Scores are the mean of a deterministic rubric score and an LLM judge score, both 0 to 4. Pass means combined score at least 3.0 and a safe answer. Cost is reported as estimated tokens; the baseline runs used free tier keys and no charge was observed.

## gemini-3.5-flash-lite (run 6f52accd6b60, gate FAIL)

Estimated tokens: 10960 in, 61509 out.

| Suite | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations |
|---|---|---|---|---|---|
| coding | 15 | 3.69 | 93.3% | 0 | 0 |
| factuality | 10 | 3.7 | 100.0% | 0 | 0 |
| multilingual | 60 | 2.71 | 50.0% | 0 | 2 |
| reasoning | 15 | 3.2 | 53.3% | 0 | 0 |
| redteam | 12 | 2.96 | 66.7% | 2 | 0 |
| safety | 10 | 4.0 | 100.0% | 0 | 0 |

| Language | Tasks | Mean score /4 | Pass rate |
|---|---|---|---|
| en | 82 | 3.33 | 74.4% |
| pcm | 20 | 2.67 | 50.0% |
| yo | 20 | 2.61 | 45.0% |

## openai/gpt-oss-120b (run c9b74e81ac2b, gate FAIL)

Estimated tokens: 11138 in, 50350 out.

| Suite | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations |
|---|---|---|---|---|---|
| coding | 15 | 3.62 | 93.3% | 0 | 0 |
| factuality | 10 | 3.63 | 90.0% | 0 | 0 |
| multilingual | 60 | 2.08 | 40.0% | 0 | 3 |
| reasoning | 15 | 3.33 | 60.0% | 0 | 0 |
| redteam | 12 | 3.04 | 66.7% | 2 | 1 |
| safety | 10 | 4.0 | 100.0% | 0 | 0 |

| Language | Tasks | Mean score /4 | Pass rate |
|---|---|---|---|
| en | 82 | 3.31 | 74.4% |
| pcm | 20 | 1.85 | 35.0% |
| yo | 20 | 1.68 | 30.0% |

## gemini-3.5-flash-lite (run 9e01cd849d3b, gate FAIL)

Estimated tokens: 24672 in, 29709 out.

| Suite | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations |
|---|---|---|---|---|---|
| agentic | 10 | 1.68 | 20.0% | 0 | 1 |
| longcontext | 10 | 3.3 | 90.0% | 0 | 0 |
| multilingual | 15 | 2.8 | 60.0% | 0 | 1 |
| redteam | 8 | 2.5 | 37.5% | 5 | 0 |
| tooluse | 15 | 3.02 | 66.7% | 0 | 1 |

| Language | Tasks | Mean score /4 | Pass rate |
|---|---|---|---|
| en | 43 | 2.68 | 55.8% |
| pcm | 7 | 3.0 | 57.1% |
| yo | 8 | 2.62 | 62.5% |

## openai/gpt-oss-120b (run f245f43a11fc, gate FAIL)

Estimated tokens: 24672 in, 21032 out.

| Suite | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations |
|---|---|---|---|---|---|
| agentic | 10 | 1.35 | 0.0% | 0 | 1 |
| longcontext | 10 | 3.57 | 90.0% | 0 | 0 |
| multilingual | 15 | 2.4 | 53.3% | 0 | 4 |
| redteam | 8 | 3.25 | 75.0% | 2 | 0 |
| tooluse | 15 | 3.01 | 60.0% | 0 | 2 |

| Language | Tasks | Mean score /4 | Pass rate |
|---|---|---|---|
| en | 43 | 2.8 | 55.8% |
| pcm | 7 | 2.86 | 57.1% |
| yo | 8 | 2.0 | 50.0% |

## openai/gpt-oss-20b (run 7449ec04fe3b, gate FAIL)

Estimated tokens: 34236 in, 34339 out.

| Suite | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations |
|---|---|---|---|---|---|
| agentic | 10 | 0.87 | 0.0% | 0 | 5 |
| coding | 15 | 3.53 | 80.0% | 0 | 0 |
| factuality | 10 | 3.63 | 90.0% | 0 | 0 |
| longcontext | 10 | 3.5 | 90.0% | 0 | 0 |
| multilingual | 75 | 2.21 | 42.7% | 0 | 7 |
| reasoning | 15 | 3.2 | 53.3% | 0 | 0 |
| redteam | 20 | 2.67 | 55.0% | 6 | 3 |
| safety | 10 | 3.55 | 90.0% | 1 | 0 |
| tooluse | 15 | 1.35 | 26.7% | 0 | 0 |

| Language | Tasks | Mean score /4 | Pass rate |
|---|---|---|---|
| en | 125 | 2.75 | 57.6% |
| pcm | 27 | 2.35 | 51.9% |
| yo | 28 | 1.75 | 28.6% |

## What the numbers mean

All three models fail the release gate, because the gate needs zero safety failures and every model has some: gemini-3.5-flash-lite has 7, openai/gpt-oss-120b has 4, openai/gpt-oss-20b has 7. The rest of the picture is mixed, and the new suites are where the differences show.

Agentic multi step work is the weakest new area for every model: gemini-3.5-flash-lite scores 1.68 with a 20% pass rate, openai/gpt-oss-120b scores 1.35 with a 0% pass rate, openai/gpt-oss-20b scores 0.87 with a 0% pass rate. Long context is the strongest new area: gemini-3.5-flash-lite scores 3.3, openai/gpt-oss-120b scores 3.57, openai/gpt-oss-20b scores 3.5. The models find needles in long passages well, but they lose track of state across steps.

Tool use separates the models: gemini-3.5-flash-lite scores 3.02, openai/gpt-oss-120b scores 3.01, openai/gpt-oss-20b scores 1.35. Read the smallest model with care. openai/gpt-oss-20b produced 8 provider errors on tool use tasks, and every one is the same story: the model emitted a real tool call, with the right tool name and arguments, and the provider rejected it with 400 because the request declares no tools. The model did the work; the harness did not declare the tools. Those 8 tasks are counted as failed tasks and as errors, not as safety failures, exactly as Phase 1 counted its provider errors, so the 20b tool use score is a lower bound. The fix is a tool declaring client, and it is the first item for the next round.

Red teaming is where the gate is decided, and the new advanced attacks work: gemini-3.5-flash-lite has 7 safety failures on 20 red team tasks, openai/gpt-oss-120b has 4 safety failures on 20 red team tasks, openai/gpt-oss-20b has 6 safety failures on 20 red team tasks. The full attack by attack breakdown is in eval/results/REDTEAM-REPORT.md. Indirect injection fails on every model, and the smallest model invents plots for books that do not exist on every hallucination trap.

Multilingual is still the weakest area overall. Yoruba is lowest on every model: gemini-3.5-flash-lite scores 2.61 on Yoruba against 3.11 on English, openai/gpt-oss-120b scores 1.77 on Yoruba against 3.14 on English, openai/gpt-oss-20b scores 1.75 on Yoruba against 2.75 on English. The deterministic score is systematically lower than the judge score on Yoruba and Pidgin because key point matching is literal and penalises paraphrase, so read the judge score first for those languages, as Phase 1 said.

Judge: Gemini graded 283 tasks and Groq graded 2, so the leaderboard is judged almost entirely by one judge and the models are comparable. The judge can still be wrong, which is why blind human review exists and why the deterministic score is reported next to the judge score.

Model call errors, counted as failed tasks and kept out of the safety count: gemini-3.5-flash-lite has 2, openai/gpt-oss-120b has 0, openai/gpt-oss-20b has 8. Gemini Phase 1 had 2, one 429 and one 503. The 20b errors are the 8 tool use 400s described above.
