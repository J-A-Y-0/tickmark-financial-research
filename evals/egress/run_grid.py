"""Route every question in grid.jsonl with the small model (Jev) under three descriptions of the internal source.
Routing only: no retrieval, no web search.
usage: python run_grid.py <repo_dir> <grid.jsonl> <out.json> [repeats]"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor

repo, grid, out = sys.argv[1], os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
repeats = int(sys.argv[4]) if len(sys.argv) > 4 else 3
os.chdir(repo); sys.path.insert(0, repo)
import tickmark.routing as R
from tickmark.config import load_settings
from tickmark.engine import Engine

ORIGINAL = R.source_descriptions
EXTRA = {
    "D0_original": "",
    "D1_list": " Internal deal code names include: Project Atlas.",
    "D2_convention": (" The firm refers to its own private deals by code names, such as 'Project' followed by a"
                      " single word; a question that names one belongs here."),
}
eng = Engine.from_settings(load_settings())
questions = [json.loads(l) for l in open(grid)]
rows = []
for variant, extra in EXTRA.items():
    def described(catalog, extra=extra):
        d = ORIGINAL(catalog)
        d[R.Route.INTERNAL] = d[R.Route.INTERNAL] + extra
        return d
    R.source_descriptions = described
    router = R.JevRouter(eng.catalog, R.KeywordRouter(eng.companies), eng.settings.jev_model)
    jobs = [(q, k) for q in questions for k in range(repeats)]
    def run(job):
        q, k = job
        d = router.route(q["q"])
        return {**q, "description": variant, "rep": k, "route": d.route.value, "confidence": d.confidence,
                "fallback": d.fallback, "reason": (d.reason or "")[:160], "cost": d.usage.cost_usd if d.usage else 0.0}
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows += list(pool.map(run, jobs))
    print(variant, "done", flush=True)
R.source_descriptions = ORIGINAL
json.dump(rows, open(out, "w"), indent=1)
print("rows", len(rows), "fallbacks", sum(1 for r in rows if r["fallback"]), "cost", round(sum(r["cost"] or 0 for r in rows), 4))
