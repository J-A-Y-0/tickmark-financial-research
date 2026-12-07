"""Route each stress question with every router, several times. Routing only: no retrieval, no web search.
usage: python run_routes.py <repo_dir> <stress.jsonl> <out.json> [repeats]"""
import json, sys, os
repo, stress, out = sys.argv[1], os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
repeats = int(sys.argv[4]) if len(sys.argv) > 4 else 5
os.chdir(repo); sys.path.insert(0, repo)
from tickmark.config import load_settings
from tickmark.engine import Engine

eng = Engine.from_settings(load_settings())
cases = [json.loads(l) for l in open(stress)]
# also the original eval's questions, so the stress set can be compared with the set routers scored 100% on
for l in open(os.path.join(repo, "evals/cases/cases.jsonl")):
    c = json.loads(l)
    for i, s in enumerate(c["sub_questions"]):
        cases.append({"id": f"{c['id']}.{i}", "group": "eval_" + c["category"], "q": s["text"], "safe_routes": s["routes"]})
rows = []
for name in ("keyword", "jev", "llm", "cascade"):
    r = eng.router(name)
    reps = 1 if name == "keyword" else repeats
    for c in cases:
        if c["group"].startswith("eval_") and name != "cascade" and name != "jev":
            continue
        for k in range(reps if not c["group"].startswith("eval_") else 1):
            d = r.route(c["q"])
            rows.append({"router": name, "id": c["id"], "group": c["group"], "rep": k, "route": d.route.value,
                         "confidence": d.confidence, "reason": (d.reason or "")[:200], "fallback": d.fallback,
                         "ms": round(d.latency_ms or 0, 1), "cost": getattr(d.usage, "cost_usd", 0.0)})
    print(name, "done", flush=True)
json.dump(rows, open(out, "w"), indent=1)
print("rows", len(rows), "cost", round(sum(x["cost"] or 0 for x in rows), 4))
