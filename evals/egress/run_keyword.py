"""Route the grid questions with Tickmark's keyword rules. Runs locally: no model, no network, no cost.

usage: python run_keyword.py <repo_dir> <grid.jsonl> <out.json>"""
import json, os, sys

repo, grid, out = sys.argv[1], os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
os.chdir(repo); sys.path.insert(0, repo)
import tickmark.routing as R
from tickmark.config import load_settings
from tickmark.engine import Engine

router = R.KeywordRouter(Engine.from_settings(load_settings()).companies)
rows = []
for line in open(grid):
    q = json.loads(line)
    d = router.route(q["q"])
    rows.append({**q, "router": "keyword", "route": d.route.value, "reason": d.reason})
json.dump(rows, open(out, "w"), indent=1)
print(len(rows), "questions routed")
