"""Route the grid questions with the large model alone (Tickmark's LLM router), original description.
Routing only: no retrieval, no web search. Stops once the spend reaches the budget.
The shipped router caps the model's reply at 150 tokens. Claude Haiku 5.5 sometimes thinks past that, and the
router then falls back to keyword rules. To measure the model's own judgement, the reply may use up to 1024 tokens;
the prompt, parsing and everything else are unchanged.

usage: python run_llm.py <repo_dir> <grid.jsonl> <out.json> [--reps N] [--start-rep K] [--budget USD] [--match TEXT ...]
Rows are appended to <out.json> if it exists. --match keeps only questions that start with one of the given texts."""
import argparse, json, os, sys, threading
from concurrent.futures import ThreadPoolExecutor

ap = argparse.ArgumentParser()
ap.add_argument("repo"); ap.add_argument("grid"); ap.add_argument("out")
ap.add_argument("--reps", type=int, default=1)
ap.add_argument("--start-rep", type=int, default=0)
ap.add_argument("--budget", type=float, default=0.01)
ap.add_argument("--match", nargs="*", default=[])
a = ap.parse_args()
grid, out = os.path.abspath(a.grid), os.path.abspath(a.out)
os.chdir(a.repo); sys.path.insert(0, a.repo)
import tickmark.routing as R
from tickmark.config import load_settings
from tickmark.engine import Engine
from tickmark.llm.providers import make_chat_model


class Roomy:
    """Tickmark's Anthropic chat model with a larger reply limit."""
    def __init__(self, chat):
        self.chat = chat

    def complete(self, system, user, *, max_tokens=800, json_mode=False):
        return self.chat.complete(system, user, max_tokens=1024, json_mode=json_mode)


eng = Engine.from_settings(load_settings())
router = R.LLMRouter(Roomy(make_chat_model("anthropic", "claude-haiku-5-5")), eng.catalog, R.KeywordRouter(eng.companies))
questions = [json.loads(l) for l in open(grid)]
if a.match:
    questions = [q for q in questions if q["q"].startswith(tuple(a.match))]
rows = json.load(open(out)) if os.path.exists(out) else []
spent, lock, new = 0.0, threading.Lock(), []


def run(job):
    global spent
    q, k = job
    with lock:
        if spent >= a.budget:
            return None
    d = router.route(q["q"])
    cost = d.usage.cost_usd if d.usage else 0.0
    with lock:
        spent += cost or 0.0
    return {**q, "router": "llm", "description": "D0_original", "rep": k, "route": d.route.value,
            "fallback": d.fallback, "reason": (d.reason or "")[:200], "latency_ms": round(d.latency_ms),
            "input_tokens": d.usage.input_tokens if d.usage else None,
            "output_tokens": d.usage.output_tokens if d.usage else None, "cost": cost}


for k in range(a.start_rep, a.start_rep + a.reps):   # one full pass at a time, so a stop leaves whole passes
    with ThreadPoolExecutor(max_workers=4) as pool:
        got = [r for r in pool.map(run, [(q, k) for q in questions]) if r]
    new += got
    print(f"pass {k}: {len(got)} of {len(questions)} questions, spent ${spent:.4f}", flush=True)
    if spent >= a.budget or len(got) < len(questions):
        break
json.dump(rows + new, open(out, "w"), indent=1)
print("new rows", len(new), "fallbacks", sum(bool(r["fallback"]) for r in new), "cost", round(spent, 4))
