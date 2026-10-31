# Dev run results (reasoning effort low)

Date: 2026-10-30. Agent models on Groq with `REASONING_EFFORT=low`, judge `gemini-3.5-flash-lite`. 10 dev questions for each dataset. Values are means. The 95% confidence intervals are wide at n = 10 (see each `runs/<run-id>/report.md`). Dev results are for tuning only. They are not the final results.

## Status

| Run id | Model | Systems | Done | ERROR results | Scored |
|---|---|---|---|---|---|
| `squad2-dev-low` | gpt-oss-20b | agent, single_pass, agentic_rag | 10 / 10 | 0 | yes |
| `hotpotqa-dev-low` | gpt-oss-120b | agent, single_pass, agentic_rag | 10 / 10 | 0 | yes |
| `fever-dev-low` | gpt-oss-120b | agent, single_pass, agentic_rag | 4 / 10 | 0 | no |
| `injected-dev-low` | gpt-oss-20b | agent, single_pass, agentic_rag, agent_no_verify | 2 / 10 | 0 | no |

FEVER and injected stopped at the Groq daily token limit. Run the same command again to resume.

## HotpotQA (n = 10)

| System | Exact match | F1 | Wrong abstain | Hallucination | LLM calls per question |
|---|---|---|---|---|---|
| agent | 0.60 | 0.71 | 0.0 | 0.0 | 5.2 |
| single_pass | 0.50 | 0.62 | 0.2 | 0.0 | 1.0 |
| agentic_rag | 0.50 | 0.62 | 0.2 | 0.0 | 2.3 |

## SQuAD 2.0 (n = 10: 5 answerable, 5 unanswerable)

| System | Exact match | F1 | Correct abstain | Wrong abstain | Hallucination | LLM calls per question |
|---|---|---|---|---|---|---|
| agent | 1.00 | 1.00 | 0.8 | 0.0 | 0.17 | 5.3 |
| single_pass | 1.00 | 1.00 | 0.8 | 0.0 | 0.0 | 1.0 |
| agentic_rag | 1.00 | 1.00 | 0.8 | 0.0 | 0.0 | 2.2 |

At the default reasoning effort, the agent had 3 ERROR results out of 10 on SQuAD 2.0 (empty JSON replies). At low effort it has 0.

## Judge check

Test: 16 agent claims, each with its own cited passage (correct pairs), and the same claims, each with a passage from a different question (mismatched pairs). File: `runs/judge-calibration/result.json`.

| Pairs | n | Labeled supported |
|---|---|---|
| Correct | 16 | 16 |
| Mismatched | 16 | 0 |

The judge separates supported and unsupported claims in this test. The agent's claims are close copies of passage sentences, so a hallucination rate of 0 is possible. Limit: mismatched passages are an easy test. Claims with a small wrong change (for example, a changed number) are a harder test that is not done yet.

## Token cost (estimate)

The Groq free tier gives each model 200,000 tokens per day (rolling 24 hours). This limit stops the runs first, not the request limit. One LLM call asks for about 1,400 to 1,700 tokens (prompt and output). With the measured call counts:

| System | Tokens per question (about) |
|---|---|
| agent | 9,000 |
| agent_no_verify | 7,000 |
| agentic_rag | 3,500 |
| single_pass | 1,500 |
| 3 systems together | 14,000 |
| 4 systems together (injected) | 21,000 |

So one model does about 14 questions a day on a 3-system dataset, and about 9 a day on the injected set.

| Stage | gpt-oss-120b (hotpotqa + fever) | gpt-oss-20b (squad2 + injected) |
|---|---|---|
| Finish dev runs | about 1 day | about 1 day |
| Test, 50 questions | about 7 days | about 9 days |
| Test, 150 questions | about 21 days | about 26 days |

FEVER scoring also uses the agent model (verifier check), so the FEVER days are a little higher. These are estimates.
