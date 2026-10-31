# Autonomous AI Research Agent

## What it is

This project answers a question with web search and checked claims. The agent plans search queries, reads sources, and writes an answer in short claims. Each claim cites passages. Then a verify step checks each claim against its passages. The agent removes claims that the passages do not support. If too few claims stay, it abstains.

The project also has a benchmark harness. It compares the agent with simpler systems on public datasets. You can use the agent from a command line and from a web app.

## Architecture

![Architecture of the research agent](docs/architecture.svg)

The command line and the web API call the same agent code. The agent and the baselines use the same LLM client and the same retriever. This keeps the comparison fair. The full design is in `docs/2026-10-28-research-agent-design.md`.

## Workflow

![Workflow of the research agent: answering a question, and measuring the systems](docs/workflow.svg)

The top row shows how the agent answers one question. The Gaps and Verify steps can send the agent back to search. Each step sends a live event to the page. The bottom row shows how a benchmark run goes from a dataset to the Benchmarks page.

## Setup

You need Python 3.12 or newer. Run these commands in the `research` folder (Windows):

```
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
copy .env.example .env
```

Then open `.env` and set:

- The keys for the provider you choose (see the next section).
- `SEARCH_CONTACT`: a URL or an email. Wikipedia refuses requests that have no contact details.

Never commit `.env`.

## Providers and free-tier limits

- The agent runs on Groq (default, free tier). Other options: the Gemini API (free tier) or Ollama cloud (paid).
- The judge runs on a Gemini flash-lite model. It must be a different model from the agent.
- On Groq, the token limit per day stops a run before the request limit does. The limits change often.

Read `docs/limits.md` for the numbers and the date we checked them. Check them again before each large run.

## Use it

### Command line

```
python -m backend.interfaces.cli ask "Your question" --depth standard
```

`--depth` is `quick`, `standard` (default), or `deep`. Add `--json` to print the result as JSON.

### Web app

Build the web app once. Then start the API server, which also serves the build:

```
cd frontend
npm install
npm run build
cd ..
python -m backend.api
```

Open `http://127.0.0.1:8000`. The API server can take about 20 s to start.

For web app development, use two servers:

1. In the `research` folder: `python -m backend.api` (port 8000).
2. In the `frontend` folder: `npm run dev` (port 5173). Open `http://localhost:5173`.

Live calls (command line, MCP, and web app) share the LLM cache and the daily LLM budget with the benchmarks.

## Benchmarks

Run a dataset split, score it, and write the report. Each command takes the same `--run-id`:

```
python -m backend.eval.cli run --run-id hotpotqa-dev-low --dataset hotpotqa --split dev --n 10
python -m backend.eval.cli score --run-id hotpotqa-dev-low
python -m backend.eval.cli report --run-id hotpotqa-dev-low
```

The datasets are `hotpotqa`, `squad2`, `fever`, and `injected`. The run files and `report.md` go in `runs/<run-id>/`. If a run stops at a daily limit, run the same command again to resume. The datasets are described in `docs/datasets.md`.

### Dev results

These are dev runs (reasoning effort low, 10 questions for each dataset). The agent models are on Groq. The judge is `gemini-3.5-flash-lite`. The 95% confidence intervals are wide at n = 10. Dev results are for tuning only. They are not final results.

HotpotQA (n = 10):

| System | Exact match | F1 | Wrong abstain | Hallucination | LLM calls per question |
|---|---|---|---|---|---|
| agent | 0.60 | 0.71 | 0.0 | 0.0 | 5.2 |
| single_pass | 0.50 | 0.62 | 0.2 | 0.0 | 1.0 |
| agentic_rag | 0.50 | 0.62 | 0.2 | 0.0 | 2.3 |

SQuAD 2.0 (n = 10: 5 answerable, 5 unanswerable):

| System | Exact match | F1 | Correct abstain | Wrong abstain | Hallucination | LLM calls per question |
|---|---|---|---|---|---|---|
| agent | 1.00 | 1.00 | 0.8 | 0.0 | 0.17 | 5.3 |
| single_pass | 1.00 | 1.00 | 0.8 | 0.0 | 0.0 | 1.0 |
| agentic_rag | 1.00 | 1.00 | 0.8 | 0.0 | 0.0 | 2.2 |

The FEVER and injected dev runs are not finished. They stopped at the Groq daily token limit. More detail is in `docs/dev-results.md`.

Test results come later.

## Tests

```
python -m pytest -q
cd frontend
npm test
```

## Future work

- **Public deploy: send less run data.** The runs API sends the stored error
  text of each result and the full `run_meta.json`, which has local paths such
  as `fixture_dir`. This is safe for local use. Before a public deploy, send
  only the error type (or a fixed message) and an allow-list of meta keys.

- **Fixed contact URL for live search.** Wikipedia refuses requests that have no
  contact details in the user agent. Now each user sets `SEARCH_CONTACT` (a URL
  or an email) in `.env`. When the project has a public GitHub repository, put
  the repository URL in the code as the default contact. Then `SEARCH_CONTACT`
  becomes optional.
