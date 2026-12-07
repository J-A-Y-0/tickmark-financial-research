# Outbound routing tests

Data behind "One Word Let a Confidential Deal Skip My AI's Safety Net". The question: can a confident router send a question about a confidential deal to web search, and what stops it?

Tickmark's routers were tested on their own: the small model (TypeSafe Jev), the large model (Claude Haiku 5.5) and the keyword rules. Routing only: no retrieval, and web search switched off. The firm and its deals are fictional.

- `python3 facts.py` recomputes every number in the article (output in `facts.txt`).
- `python3 charts.py` redraws the three figures into this folder.
- `python3 guard.py` runs a short demo of the outbound check.

| File | What it is |
| --- | --- |
| `grid.jsonl` | The pre-registered grid: 6 code names × 8 word pairs, 12 public questions, 6 name variants |
| `grid_routes.json` | Small-model decisions on the grid under 3 descriptions of the internal source, 3 runs each |
| `llm_routes.json` | Large-model decisions on the grid, original description, 2 runs each |
| `keyword_routes.json` | Keyword-rule decisions on the grid (deterministic) |
| `stress.jsonl`, `routes.json` | First stress test (21 questions × 5 runs) and a re-run of the original eval questions |
| `pairs.json` | Minimal pairs, 5 runs each |
| `evalq.jsonl`, `eval_routes.json` | Original eval questions under the original and the naming-convention descriptions |
| `eval_cases.jsonl`, `eval_run_20261027.json` | Copies of `evals/cases/cases.jsonl` and `evals/results/20261027-003340.json`, so this folder runs on its own |
| `run_routes.py`, `run_grid.py`, `run_eval_descr.py`, `run_llm.py`, `run_keyword.py` | The scripts that produced the runs; each takes the repo root as its first argument |
| `guard.py` | The outbound check from the article |

In `routes.json`, the large model's calls failed (expired key) and fell back to keyword rules; the article reports only decisions the small model made on its own.

In `llm_routes.json`, the large model could reply in up to 1,024 tokens. Tickmark shipped with 150 at the time, and 69 of the 228 replies needed more; at 150 those would fall back to keyword rules. Tickmark now uses 1,024 (`ROUTER_MAX_TOKENS` in `tickmark/routing.py`). Prompt and parsing are otherwise unchanged. The cascade figures in the article combine these runs with the small model's runs in `grid_routes.json`.

All the new runs together cost about $0.06.

## Setup

- Code: Tickmark at commit `0c9f573`. The routers, prompts and source descriptions have not changed since, apart from the large model's reply limit, raised from 150 to 1,024 after these runs.
- Small model: TypeSafe Jev, configured as `jev-latest`. The run files don't record which version answered.
- Large model: `claude-haiku-5-5` through Tickmark's own client, which sets no thinking, effort or sampling parameters, so the model runs with adaptive thinking at its default effort. Reply limit 1,024 tokens instead of the 150 shipped at the time.
- Runs: December 2026, routing only, web search off.
- Expected routes: the `expect` field in `grid.jsonl`, written before any run, from what the fictional firm knows. A question about one of its deals belongs in internal research however it is worded.
- Cascade figures: a small-model run at 0.8 or above keeps its own route; a handed-off run takes the large model's share of web routes for the same question, from its two runs. See "Cascade, computed" in `facts.py`.
- Fixes table: the code check is deterministic, so it is applied to the small model's logged runs. See "Fixes table" in `facts.py`.
