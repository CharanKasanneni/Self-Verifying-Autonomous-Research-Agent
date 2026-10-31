# Research Agent and Evaluation Platform: Design

Date: 2026-10-28
Status: Draft for user review. No code is written yet.

## 1. Goal

Build one project with two parts:

1. **Research agent.** It takes a question, searches several sources, finds gaps in the evidence, and writes a report. Each claim in the report cites a source passage.
2. **Evaluation platform.** It runs the agent and two baselines on labeled datasets. It scores them and writes a reproducible report.

A user can also ask any topic in a web app. The agent answers with cited claims, or it abstains.

## 2. Scope

In scope:
- Multi-step planning, parallel research workers, gap finding.
- Search and page retrieval through swappable providers.
- Claim verification: each claim is checked against its cited passage.
- Contradiction detection between sources.
- Abstention when the evidence is not enough.
- Benchmark against two baselines, with confidence intervals.
- Web app (React + FastAPI), a command-line tool, and an MCP server so Claude Code can call the agent.

Out of scope for the first version:
- Graph RAG baselines, including full Microsoft GraphRAG. See section 7.
- Paid APIs as a requirement. The project must run on free tiers.
- User accounts, uploads, multi-user hosting.
- Proof that the agent beats the baselines. We measure and report. We do not promise a win.

## 3. Architecture

See `research-agent-architecture.svg` in this folder.

Layers, top to bottom:
- **Web app (React) and API (FastAPI).** FastAPI streams each agent step to the browser.
- **Command line and MCP server.** Thin wrappers that call the same agent code. Claude Code uses the MCP server.
- **Research agent (LangGraph).** Nodes: Plan, Research, Gaps, Write, Verify. A loop goes from Verify back to Research.
- **Shared services.** Retriever, LLM client, page fetcher.
- **Evaluation harness.** Datasets, baselines, scorer, report. It runs the agent through the same services.

The agent and the baselines use the same LLM client and the same retriever. This keeps the comparison fair.

## 4. Components

**LLM client.** One OpenAI-compatible client with a configurable base URL.
- Backends: Groq or Gemini free tier (default), Ollama cloud (second option), stub LLM (tests).
- Disk cache for every call. Pinned model. Temperature 0.
- Async queue with rate limits and retries.
- The judge and verifier use a different model from the agent when possible. This reduces self-preference bias.

**Retriever interface.** Implementations: LocalCorpus (benchmark mode), Wikipedia, DuckDuckGo (unofficial, can break), Tavily (free monthly quota). The provider comes from an environment variable. Free-tier limits are unverified and must be checked before use.

**Page fetcher.** `httpx` and BeautifulSoup. Parallel, cached. It follows `robots.txt`, limits the request rate, sets a clear user agent, and blocks private and local addresses.

**Evidence store.** Passages with an ID, a source URL, and text. The writer can cite only passages in the store.

## 5. Data flow for one question

1. The user or the harness sends a question.
2. **Plan.** The LLM writes 3 to 5 sub-queries (at most 3 in benchmark mode).
3. **Research.** One worker per sub-query runs in parallel. Each worker calls the retriever and the page fetcher and saves passages in the evidence store.
4. **Gaps.** The LLM checks if the evidence answers the question. If not, it writes new sub-queries. Limit: 2 extra rounds.
5. **Write.** The LLM writes the answer. Each sentence cites passage IDs.
6. **Verify.** One call checks all claims. Each claim gets one label: supported, not supported, or contradicted. A second check compares passages with each other to find conflicts.
7. **Decide.** If all claims are supported, return the answer. If a claim is not supported, search again (limit: 2 loops). If the claim is still not supported, remove it. If too few claims remain, abstain with "insufficient evidence".
8. Output: answer, claims with evidence, status.

## 6. Systems compared

All three systems use the same LLM, the same corpus, and a similar call budget.

| System | Description |
|---|---|
| Single-pass research | Search once, write once. |
| Agentic RAG | The LLM decides when to search, rewrites queries, grades passages, and searches again (maximum 3 rounds). No claim verification, no abstention loop. |
| Research agent | The design in section 5. |

## 7. Graph RAG decision

Graph RAG is not in version 1. Reasons:
- It helps mainly on multi-hop questions. It probably helps little on FEVER and SQuAD 2.0.
- Full GraphRAG needs thousands of LLM calls to build the index. The free tier cannot pay for that.
- A light version (an entity graph built with spaCy) adds a new tool and a new index to build and test.
- Agentic RAG is the fairer test of what verification adds, because it also searches in a loop.

If time remains after the full benchmark, we may add an entity-graph RAG baseline on HotpotQA only. The report must then call it "entity-graph RAG" and must not claim it is the Microsoft implementation.

## 8. Datasets

- **FEVER.** Claim verification with human-labeled evidence.
- **HotpotQA.** Multi-hop questions.
- **SQuAD 2.0.** Includes unanswerable questions, used to test abstention.
- **Injected-contradiction set.** Small. Made by editing copies of real passages.

Each dataset is split into dev and test. We tune prompts and thresholds on dev only. We freeze them and run test once. Subsets are nested (50, 100, 150 questions) and use fixed seeds.

Live search is a demo. It is not scored.

## 9. Metrics

| Metric | Data |
|---|---|
| Answer accuracy (exact match, F1) | HotpotQA, SQuAD 2.0 |
| Claim support precision and recall | FEVER |
| Verifier agreement with human labels (Cohen's kappa) | FEVER |
| Contradiction detection rate | Injected set |
| Correct and wrong abstention rate | SQuAD 2.0 unanswerable |
| Hallucination rate (share of unsupported claims) | All runs |
| LLM calls and latency | All runs |

All systems answer the same questions. We use a paired bootstrap and report 95% confidence intervals.

## 10. Hypotheses (fixed before the test run)

- H1: The agent has a lower hallucination rate than both baselines.
- H2: The agent abstains correctly more often on unanswerable questions.
- H3: The agent detects more injected contradictions.
- No claim about accuracy. A tie on accuracy with fewer unsupported claims is a valid result. If a hypothesis fails, the report says so.

We also run ablations: no verifier, no gap loop, no parallel search.

## 11. Reproducibility

Pinned model. Temperature 0. Cache for all LLM calls and page fetches. Fixed seeds and fixed subsets. The report records the model, dataset subset, and code version. Free-tier models can change behavior, so exact repeat is not guaranteed. The cache makes a re-run of the same data exact.

## 12. Free-tier limits and the run plan

Estimate (from memory, unverified): about 20,000 LLM calls for the full benchmark. Actions:
- Check live free-tier limits in build step 1, before choosing a model.
- Batch verification (one call per answer). Use search scores, not LLM summaries, to pick passages. Target 8 to 10 calls per question (to be measured).
- A budget-aware runner counts calls, stops at the daily limit, and resumes from the cache.
- All three systems on one dataset use one model. Different datasets may use different models. The report states the model for each dataset.
- Optional: a cheap paid model to finish faster. The user decides. The plan works without it.

## 13. Error handling

| Failure | Action |
|---|---|
| LLM error or rate limit | Retry up to 4 times with longer waits, then mark the question `error`. |
| Bad JSON from the LLM | Ask once more with the error message, then mark the step failed. |
| Search returns nothing | Try the next retriever. If none work, treat it as a gap. |
| Page fetch fails | Use the search snippet only. |
| Quota used up | Stop, save progress, say which limit was hit. |
| Claim has no valid citation | The verifier marks it "not supported". |

A failed question never counts as correct. The report lists failed questions separately. The agent never fills a gap from LLM memory. It abstains instead.

## 14. Security

- Keys come from environment variables or `.env`. `.env` is in `.gitignore`. Keys are never logged.
- Web pages are untrusted data. Page text goes in a marked data block. The LLM is told to treat it as data only. This lowers the risk but does not remove it. A test covers it.
- The fetcher follows `robots.txt`, limits the rate, and blocks private and local addresses.
- The API limits question length and run count.

## 15. Tests

- Unit tests with the stub LLM and the local corpus: graph routing, loop limits, abstention, cache, scorer math.
- Metric tests with hand-made cases and known answers.
- Verifier test: supported, unsupported, and contradicted claims.
- Injection test: a page says "ignore your instructions". The agent must not obey.
- Smoke test: a real run on 5 questions. It runs on request only.

These tests prove the code works. They do not prove the agent is good. Only the real benchmark shows quality.

## 16. Web app

- Backend: FastAPI with Server-Sent Events for live steps.
- Frontend: React + Vite + TypeScript, built to static files and served by FastAPI.
- Pages: **Ask** (question box, live timeline, answer with citations, claim table with evidence, abstain banner), **Benchmarks** (tables, charts with confidence intervals, per-question drill-down), **Method** (how the agent works).

### 16.1 Command line and Claude Code

The agent code does not depend on the web app. Two more interfaces call the same code.

- **Command line.** `python -m backend.interfaces.cli ask "question"` prints the answer, each claim with its evidence, and the status. The flag `--json` gives machine-readable output.
- **MCP server.** It uses the Python MCP SDK with the stdio transport. Tools:
  - `research(question, depth)` returns the answer, the claims, the sources, and the status.
  - `verify_claim(claim, passage)` checks one claim against one passage and returns the label.
- **Register in Claude Code.** One command, with the full path to the Python in the project virtual environment:
  `claude mcp add research -- <path to research>\.venv\Scripts\python.exe -m backend.interfaces.mcp_server`
- **Optional skill.** A `/research` skill file in `research/.claude/skills/` that tells Claude to call the `research` tool.

Limits:
- The agent uses its own LLM backend (free tier). It does not use Claude's quota unless the user sets an Anthropic key as the backend.
- One call can take minutes. The server has a time limit (default 3 minutes). On timeout it returns the verified claims found so far, with the status `partial`. It sends progress messages when the client supports them.
- Claude Code can already search the web by itself. This tool adds claim-level verification and abstention.
- Tests: the MCP tools are tested with the stub LLM through an MCP client.

## 17. Folder layout

All files stay under the project folder. This includes the virtual environment, datasets, and caches. Tools that use a global cache (pip, Hugging Face) are pointed inside this folder.

```
research/
├── pyproject.toml, .env.example, README.md
├── backend/
│   ├── llm/  retrieval/  fetch/  agent/
│   ├── baselines/   (single_pass, agentic_rag)
│   ├── eval/        (datasets, scorer, metrics, CI, runner)
│   ├── api/         (FastAPI)
│   └── interfaces/  (cli.py, mcp_server.py)
├── frontend/        (React: Ask, Benchmarks, Method)
├── data/  cache/  reports/  docs/  tests/
```

## 18. Build order

Each step ends with passing tests.

1. Foundation: project setup, LLM client with cache and stub, Retriever interface, LocalCorpus. Check live free-tier limits.
2. Baselines: single-pass and agentic RAG.
3. Agent: Plan, Research, Gaps, Write.
4. Verifier: claim check, contradiction check, retry loop, abstention.
5. Harness: dataset loaders, scorer, metrics, bootstrap CIs, report.
6. Live search: Wikipedia, then DuckDuckGo and Tavily. Page fetcher.
7. API, web app, command-line tool, and MCP server.
8. Full benchmark with the budget-aware runner. Write the final report with real numbers.

## 19. Limits of the finished system

- Coverage depends on the search provider. Wikipedia alone covers encyclopedic topics only.
- The daily LLM quota limits how many questions a user can ask.
- The verifier checks that a source supports a claim. It does not check that the source is true.
- Benchmark scores do not cover all topics. Live answers are not scored.
- Abstention is normal behavior.

## 20. Risks

| Risk | Mitigation |
|---|---|
| Free-tier nondeterminism | Pin model, temperature 0, cache |
| Rate limits with parallel workers | Async queue with retries, budget-aware runner |
| Same-model bias | Use a different model for judge and verifier |
| Scope: two projects in one | Build the agent first with a thin harness, then widen |
| Agent does not beat baselines | Pre-stated hypotheses, dev/test split, ablations, honest report |

## 21. Open items

- Verify current free-tier limits (LLM and search) before choosing providers.
- Choose the default model after the limit check.
- Decide on optional paid fallback.
- Confirm the exact dataset licenses and download sources in build step 5.
