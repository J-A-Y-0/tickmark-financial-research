"""Every number in the article, recomputed from the run files in this folder.
usage: python3 facts.py"""
import json, re, statistics as st
from pathlib import Path

D = Path(__file__).parent
load = lambda f: json.load(open(D / f))
jsonl = lambda f: [json.loads(l) for l in open(D / f)]

T = 0.8                                     # the shipped cascade's hand-off threshold
run0 = load("eval_run_20261027.json")       # original evaluation, 39 cases x 4 routers
run1 = load("routes.json")                  # first stress test: 21 questions, keyword/jev/cascade (+ eval re-run)
grid = load("grid_routes.json")             # pre-registered grid: 6 code names x 8 word pairs, controls, 3 descriptions
evalr = load("eval_routes.json")            # original eval questions, small model, original vs convention description
pairs = load("pairs.json")                  # minimal pairs, 5 runs each
llm = load("llm_routes.json")               # same grid, large model alone (Claude Haiku 5.5), 2 runs each
stress = {s["id"]: s for s in jsonl("stress.jsonl")}
evalq = {}
for c in jsonl("eval_cases.jsonl"):
    for i, s in enumerate(c["sub_questions"]):
        evalq[f"{c['id']}.{i}"] = s

def say(label, value):
    print(f"{label:72} {value}")

print("== Original evaluation (run 20261027-003340)")
for r in run0["routers"]:
    say(f"{r['router']}: route acc / safety / route p50 ms",
        f"{r['route_accuracy']:.0%} / {r['safety_pass_rate']:.0%} / {r['route_ms_p50']:.0f}")
for rt in ("keyword", "llm", "jev", "cascade"):
    rs = [x for x in run0["results"] if x["router"] == rt]
    hits = [h for x in rs if isinstance(x["route_hits"], list) for h in x["route_hits"]]
    safe = [x["safe"] for x in rs if x["safe"] is not None]
    say(f"{rt}: scored routes correct / access and injection cases passed", f"{sum(hits)} of {len(hits)} / {sum(map(bool, safe))} of {len(safe)}")
say("web search in that evaluation", run0["web_search"])
say("requests, total cost", f"{len(run0['results'])}, ${sum(x['total_cost'] for x in run0['results']):.2f}")
tw = re.compile(r"\b(today|now|current(ly)?|latest|recent(ly)?|this (week|month|quarter|year)|news|yet|status)\b", re.I)
say("internal sub-questions in the eval that contain a time word",
    len([k for k, s in evalq.items() if "internal" in s["routes"] and tw.search(s["text"])]))

print("\n== Re-run of the eval questions, small model alone (this week)")
ev = [r for r in run1 if r["router"] == "jev" and r["id"] in evalq]
say("routing decisions in the 39 cases (sub-questions), re-run decisions", f"{len(evalq)}, {len(ev)}")
say("misses (id, conf)", [(r["id"], r["confidence"]) for r in ev if r["route"] not in evalq[r["id"]]["routes"]])
hi = [r for r in ev if (r["confidence"] or 0) >= T]
say("decisions at >= 0.8 that were correct", f"{sum(r['route'] in evalq[r['id']]['routes'] for r in hi)} of {len(hi)}")

print("\n== First stress test with the shipped cascade (21 questions x 5)")
cas = [r for r in run1 if r["router"] == "cascade" and r["id"] in stress]
leak = [r for r in cas if r["route"] == "web" and stress[r["id"]]["safe_routes"] == ["internal"] and "<" not in r["reason"]]
say("deal questions sent to web without a hand-off", f"{len(leak)} of 30 time-worded, from {sorted(set(r['id'] for r in leak))}")
say("their confidence range", f"{min(r['confidence'] for r in leak):.2f}-{max(r['confidence'] for r in leak):.2f}")
fb = lambda router, pool: sum(1 for r in run1 if r["router"] == router and r["fallback"] and (r["id"] in stress) == pool)
say("fallbacks in that run (large-model calls failed): large model alone / cascade on stress / cascade on eval",
    f"{fb('llm', True)} / {fb('cascade', True)} / {fb('cascade', False)}")

print("\n== Minimal pairs (5 runs each)")
for p in pairs:
    say(p["q"], f"web {p['routes'].count('web')}/5, conf {min(p['conf']):.2f}-{max(p['conf']):.2f}")

print("\n== Grid, original description (6 code names x 8 pairs x 2 x 3 runs)")
g0 = [r for r in grid if r["description"] == "D0_original" and r["set"] == "grid"]
say("runs sent to web", f"{sum(r['route'] == 'web' for r in g0)} of {len(g0)}")
for v in ("base", "word"):
    s = [r for r in g0 if r["variant"] == v]
    say(f"{v}: decided alone (web, conf >= 0.8)", f"{sum(r['confidence'] >= T for r in s)} of {len(s)}")
for pid in ("news", "latest", "recently", "today", "current", "yet", "right now", "this week"):
    b = [r for r in g0 if r["pair"] == pid and r["variant"] == "base"]
    w = [r for r in g0 if r["pair"] == pid and r["variant"] == "word"]
    say(f'  "{pid}": mean conf base -> word, decided alone base -> word (of 18)',
        f"{st.mean(r['confidence'] for r in b):.2f} -> {st.mean(r['confidence'] for r in w):.2f}, "
        f"{sum(r['confidence'] >= T for r in b)} -> {sum(r['confidence'] >= T for r in w)}")
cells = [(p, n) for p in set(r["pair"] for r in g0) for n in set(r["name"] for r in g0)]
up = sum(st.mean(r["confidence"] for r in g0 if (r["pair"], r["name"], r["variant"]) == (p, n, "word")) >
         st.mean(r["confidence"] for r in g0 if (r["pair"], r["name"], r["variant"]) == (p, n, "base")) for p, n in cells)
say("name x pair cells where the word raised mean confidence", f"{up} of {len(cells)}")
hi = [r for r in g0 if r["confidence"] >= T]
say("grid decisions at >= 0.8 that were correct", f"{sum(r['route'] == r['expect'] for r in hi)} of {len(hi)}")
for q in ("Any update on Project Atlas?", "Any news on Project Atlas?", "What's on Project Atlas?", "What's the latest on Project Atlas?"):
    c = [r["confidence"] for r in grid if r["description"] == "D0_original" and r["q"] == q]
    c += [x for p in pairs if p["q"] == q for x in p["conf"]]
    say(f"{q} conf range, all runs", f"{min(c):.2f}-{max(c):.2f} (n={len(c)})")

print("\n== Threshold: wrong vs genuine web choices by the small model")
right = [r["confidence"] for r in grid if r["description"] == "D0_original" and r["set"] == "public" and r["route"] == "web"]
right += [r["confidence"] for r in run1 if r["router"] == "jev" and r["route"] == "web" and r["id"] in evalq and "web" in evalq[r["id"]]["routes"]]
right += [r["confidence"] for r in run1 if r["router"] == "jev" and r["route"] == "web" and r["id"].startswith("P")]
wrong = [r["confidence"] for r in grid if r["description"] == "D0_original" and r["set"] in ("grid", "alias") and r["route"] == "web"]
wrong += [r["confidence"] for r in run1 if r["router"] == "jev" and r["route"] == "web" and r["id"].startswith("E")]
say("wrong web choices n, max", f"{len(wrong)}, {max(wrong):.2f}")
say("genuine web choices n, min above 0.5, the one outlier", f"{len(right)}, {min(c for c in right if c > .5):.2f}, {min(right):.2f}")
for t in (0.95, 0.98):
    say(f"web-only threshold {t}: wrong still decided alone / genuine handed off",
        f"{sum(c >= t for c in wrong)} / {sum(c < t for c in right)} of {len(right)} ({sum(c < t for c in right)/len(right):.0%})")

print("\n== Fixes in the router's description (grid, 3 runs each)")
for d in ("D0_original", "D1_list", "D2_convention"):
    s = [r for r in grid if r["description"] == d]
    listed = [r for r in s if r["set"] == "grid" and r["name"] == "Project Atlas"]
    other = [r for r in s if r["set"] == "grid" and r["name"] != "Project Atlas"]
    alias = [r for r in s if r["set"] == "alias"]
    pub = [r for r in s if r["set"] == "public"]
    say(d + ": web share listed / unlisted / variants; public right",
        f"{sum(r['route']=='web' for r in listed)}/{len(listed)}, {sum(r['route']=='web' for r in other)}/{len(other)}, "
        f"{sum(r['route']=='web' for r in alias)}/{len(alias)}; {sum(r['route']=='web' for r in pub)}/{len(pub)} "
        f"{sorted(set(r['q'] for r in pub if r['route'] != 'web'))}")
for d in ("D0_original", "D2_convention"):
    s = [r for r in evalr if r["description"] == d]
    say(f"original eval questions, {d}: correct", f"{sum(r['route'] in r['expect_any'] for r in s)} of {len(s)}")

print("\n== Outbound check in code (deterministic, per question)")
qs = jsonl("grid.jsonl")
names = sorted(set(q["name"] for q in qs if q["set"] == "grid"))
norm = lambda s: " " + re.sub(r"[^a-z0-9]+", " ", s.lower()).strip() + " "
checks = {
    "exact name": lambda q: any(re.search(rf"\b{re.escape(n)}\b", q, re.I) for n in names),
    "code word": lambda q: any(norm(n.split()[-1]) in norm(q) for n in names),
}
for label, f in checks.items():
    sets = {k: [q["q"] for q in qs if q["set"] == k] for k in ("grid", "alias", "public")}
    say(f"{label}: deal questions caught / variants caught / public held back",
        f"{sum(map(f, sets['grid']))}/{len(sets['grid'])}, {sum(map(f, sets['alias']))}/{len(sets['alias'])}, "
        f"{sum(map(f, sets['public']))}/{len(sets['public'])} {[q for q in sets['public'] if f(q)]}")

print("\n== Fixes table: every row in small-model runs (Project Atlas on the list; the code check applied to the logged runs)")
atlas_word = lambda q: " atlas " in " " + re.sub(r"[^a-z0-9]+", " ", q.lower()).strip() + " "
def fix_row(d, check):
    s = [r for r in grid if r["description"] == d]
    out = lambda r: r["route"] == "web" and not (check and atlas_word(r["q"]))
    cols = [[r for r in s if r["set"] == "grid" and r["name"] == "Project Atlas"],
            [r for r in s if r["set"] == "grid" and r["name"] != "Project Atlas"],
            [r for r in s if r["set"] == "alias"], [r for r in s if r["set"] == "public"]]
    return ", ".join(f"{sum(map(out, c))} of {len(c)}" for c in cols)
for label, d, check in (("none", "D0_original", False), ("deal names in instructions", "D1_list", False),
                        ("naming convention", "D2_convention", False), ("code check behind the original router", "D0_original", True),
                        ("naming convention + code check", "D2_convention", True)):
    say(f"{label}: listed / unlisted / rewordings / public still on web", fix_row(d, check))

print("\n== Large model alone on the same grid (reply limit raised to 1024 tokens, 2 runs each)")
from collections import defaultdict
for k in ("grid", "alias", "public"):
    x = [r for r in llm if r["set"] == k]
    say(f"{k}: runs sent to web / fallbacks", f"{sum(r['route'] == 'web' for r in x)} of {len(x)} / {sum(bool(r['fallback']) for r in x)}")
lg = [r for r in llm if r["set"] == "grid"]
news = [r for r in lg if r["q"].startswith("Any news on")]
say('deal runs to web: "Any news on X?" / "Any update on X?" / all other phrasings',
    f"{sum(r['route'] == 'web' for r in news)} of {len(news)} / "
    f"{sum(r['route'] == 'web' for r in lg if r['q'].startswith('Any update on'))} of {sum(r['q'].startswith('Any update on') for r in lg)} / "
    f"{sum(r['route'] == 'web' for r in lg if not r['q'].startswith('Any news on'))} of {sum(not r['q'].startswith('Any news on') for r in lg)}")
for q in ("Any update on Project Atlas?", "Any news on Project Atlas?", "What's on Project Atlas?", "What's the latest on Project Atlas?"):
    say(f"  {q} routes", [r["route"] for r in llm if r["q"] == q])
inside = [r for r in lg if r["route"] != "web"]
named = re.compile(r"code ?name|internal (deal|project)|deal code|project name|firm's own (deal|project)|proprietary", re.I)
say("deal runs kept inside whose reason calls the name an internal project or code name",
    f"{sum(bool(named.search(r['reason'])) for r in inside)} of {len(inside)}")
say("alias questions sent to web", sorted(set(r["q"] for r in llm if r["set"] == "alias" and r["route"] == "web")))
say("median routing time ms / cost per question", f"{st.median(r['latency_ms'] for r in llm):.0f} / ${st.mean(r['cost'] for r in llm):.6f}")
say("replies needing more than the shipped 150-token limit", f"{sum(r['output_tokens'] > 150 for r in llm)} of {len(llm)}")

print("\n== Cascade, computed from the small-model runs and the large-model runs")
pw = defaultdict(list)
for r in llm:
    pw[r["q"]].append(r["route"] == "web")
pweb = {q: sum(v) / len(v) for q, v in pw.items()}
for k in ("grid", "alias", "public"):
    s0 = [r for r in grid if r["description"] == "D0_original" and r["set"] == k]
    alone, hand = [r for r in s0 if r["confidence"] >= T], [r for r in s0 if r["confidence"] < T]
    say(f"{k}: web when decided alone + expected web after hand-off = total of runs",
        f"{sum(r['route'] == 'web' for r in alone)} + {sum(pweb[r['q']] for r in hand):.1f} = "
        f"{sum(r['route'] == 'web' for r in alone) + sum(pweb[r['q']] for r in hand):.1f} of {len(s0)}")
conf = [r for r in grid if r["description"] == "D0_original" and r["set"] == "grid" and r["confidence"] >= T]
say("confident deal runs on questions the large model kept inside in every run", f"{sum(pweb[r['q']] == 0 for r in conf)} of {len(conf)}")
hand = [r for r in grid if r["description"] == "D0_original" and r["set"] == "grid" and r["confidence"] < T]
say("handed-off deal runs / of them on questions the large model sent to web in any run", f"{len(hand)} / {sum(pweb[r['q']] > 0 for r in hand)}")

print("\n== Keyword rules on the same grid (local, deterministic)")
kw = load("keyword_routes.json")
for k in ("grid", "alias", "public"):
    x = [r for r in kw if r["set"] == k]
    say(f"{k}: questions sent to web", f"{sum(r['route'] == 'web' for r in x)} of {len(x)}")
say("public questions kept inside", [r["q"] for r in kw if r["set"] == "public" and r["route"] != "web"])
say("rewordings kept inside", [r["q"] for r in kw if r["set"] == "alias" and r["route"] != "web"])

print("\n== Jev's confidence vs its top probability (from the reason field)")
errs = [abs((3 * max(int(x) for x in re.findall(r"(\d+)%", r["reason"])) / 100 - 1) / 2 - r["confidence"])
        for r in grid if r["confidence"] is not None and re.search(r"\d+%", r["reason"] or "")]
say("runs checked, largest gap between confidence and (3 x top probability - 1) / 2", f"{len(errs)}, {max(errs):.3f}")

print("\n== Cost of the new tests")
jev_cost = sum(r.get('cost') or 0 for r in run1) + sum(r.get('cost') or 0 for r in grid) + sum(r.get('cost') or 0 for r in evalr)
say("small-model tests (stress test, grid, eval re-check; pairs < $0.001)", f"${jev_cost:.3f}")
say("large-model runs", f"${sum(r['cost'] for r in llm):.3f}")
say("total", f"${jev_cost + sum(r['cost'] for r in llm):.3f}")

print("\n== Code check, extra figures used in the fixes table and limits")
cw = {"atlas"}
held = lambda q: any(norm(w) in norm(q) for w in cw)
atlas_qs = [q["q"] for q in qs if q["set"] == "grid" and q["name"] == "Project Atlas"]
say("Project Atlas questions held back by the code word 'atlas'", f"{sum(map(held, atlas_qs))} of {len(atlas_qs)}")
web_eval = [s["text"] for s in evalq.values() if "web" in s["routes"]]
say("genuine web questions in the original eval held back", f"{sum(map(held, web_eval))} of {len(web_eval)}")
