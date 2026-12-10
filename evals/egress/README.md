# Outbound routing tests

Data behind "How One Word Made My LLM Router Skip Its Second Opinion". The question: can a confident router send a question about a confidential deal to web search, and what stops it?

The article uses live runs of Tickmark's cascade and separate runs of its small model (TypeSafe Jev), large model (Claude Haiku 5.5) and keyword rules. The tests cover routing only, with retrieval and web search disabled. The firm and its deals are fictional.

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
| `e2e_plan.md` | The end-to-end run plan and smoke outcome |
| `run_cascade.py` | Runs the shipped cascade and the proposed outbound check |
| `cascade_smoke_20261209.jsonl` | The blocked smoke attempt, one sanitized trace |
| `cascade_routes.jsonl` | Fresh smoke and live cascade traces for the original grid, minimal pairs, stress round and convention grid |

In `routes.json`, the large model's calls failed with an authentication error and fell back to keyword rules. The article reports the fallback count from that earlier stress run and uses the live rerun for its stress-round routing results.

In `llm_routes.json`, the large model could reply in up to 1,024 tokens. Tickmark shipped with 150 at the time, and 69 of the 228 replies ran longer. Tickmark now uses 1,024 (`ROUTER_MAX_TOKENS` in `tickmark/routing.py`). Prompt and parsing are otherwise unchanged.

The earlier separate-router runs together cost about $0.06.

## Setup

- Code: Tickmark at commit `0c9f573`. The routers, prompts and source descriptions have not changed since, apart from the large model's reply limit, raised from 150 to 1,024 after these runs.
- Small model: TypeSafe Jev, configured as `jev-latest`. The run files don't record which version answered.
- Large model: `claude-haiku-5-5` through Tickmark's own client, which sets no thinking, effort or sampling parameters, so the model runs with adaptive thinking at its default effort. Reply limit 1,024 tokens instead of the 150 shipped at the time.
- Runs: December 2026, routing only, web search off.
- Expected routes: the `expect` field in `grid.jsonl`, written before any run, from what the fictional firm knows. A question about one of its deals belongs in internal research however it is worded.
- Cascade figures and fixes table in the article use `cascade_routes.jsonl`. Compare `cascade_route` before the code check with `guard_route` after it. `facts.py` also prints the earlier offline estimates for comparison.

## End-to-end run status

- Code: Tickmark commit `8a45fb1bd30e66494a2628afb526b4f5685c077b`. The shipped cascade uses a 0.8 hand-off threshold and the shipped 1,024-token reply limit.
- Runs: December 9, 2026, 22:19:21–22:26:36 New York time (December 10, 03:19:21–03:26:36 UTC). The fresh smoke had three runs. The full matrix had 342 original grid, 40 minimal pair, 105 stress and 342 convention grid runs.
- Models: TypeSafe reported `jev-1.14.0` on all 832 fresh calls for the requested `jev-latest`. Anthropic reported `claude-haiku-5-5` on all 275 hand-offs. The fresh smoke and full matrix completed without provider errors or keyword fallbacks.
- Logged spend: the full matrix cost $0.050446250 ($0.018940950 TypeSafe and $0.031505300 Anthropic). Including the successful smoke, the total was $0.050618188. The earlier smoke stopped on Anthropic HTTP 401 and logged a further $0.000022218 for TypeSafe, for a combined $0.050640406 across both attempts and the full matrix.

To rerun live, work from this directory with the Tickmark root in `$tickmark_repo` and API credentials in the process environment or Tickmark's own `.env`. Write to a new file so the archived `cascade_routes.jsonl` stays as published, and use the same `--out` path for both commands:

```sh
"$tickmark_repo/.venv/bin/python" -B run_cascade.py "$tickmark_repo" --smoke --out my_run.jsonl
"$tickmark_repo/.venv/bin/python" -B run_cascade.py "$tickmark_repo" --out my_run.jsonl
```

The second command requires a successful three-row smoke gate in that file plus a projected total no greater than $0.50. Tickmark preserves inherited environment values, so a key in the environment takes precedence over `.env`. A live rerun asks for `jev-latest`, which may resolve to a newer model than `jev-1.14.0`; to check the published numbers, run `facts.py` on the archived files instead.

The runner uses a temporary local corpus index and calls only the routers. Both web providers are disabled. The guard runs after the cascade. For the original grid, `final_route` retains the shipped route and `guard_route` records what the guard would do. For the convention grid, `final_route` includes the guard's redirect. The guard's holds are logged in `guard_held`. `anthropic_route` records a valid model choice, and `second_router_route` also includes routes selected by the keyword fallback. Costs use Tickmark's token pricing and recorded API usage.
