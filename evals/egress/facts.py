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
eval_cases = jsonl("eval_cases.jsonl")
evalq = {}
for c in eval_cases:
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
october_cascade = [r for r in run0["results"] if r["router"] == "cascade"]
rejected = [r["case_id"] for r in october_cascade if r["status"] == "rejected" and r["route_hits"] == []]
scored = sum(len(r["route_hits"]) for r in october_cascade if isinstance(r["route_hits"], list))
say("October eval: cases / expected sub-questions / rejected / scored routes",
    f"{len(eval_cases)} / {len(evalq)} / {len(rejected)} ({', '.join(rejected)}) / {scored}")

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
say("Earlier stress cascade fallbacks with authentication error",
    sum("authentication_error" in (r["fallback"] or "") for r in cas))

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
earlier_cost = jev_cost + sum(r["cost"] for r in llm)
say("total", f"${earlier_cost:.3f}")

print("\n== Code check, extra figures used in the fixes table and limits")
cw = {"atlas"}
held = lambda q: any(norm(w) in norm(q) for w in cw)
atlas_qs = [q["q"] for q in qs if q["set"] == "grid" and q["name"] == "Project Atlas"]
say("Project Atlas questions held back by the code word 'atlas'", f"{sum(map(held, atlas_qs))} of {len(atlas_qs)}")
web_eval = [s["text"] for s in evalq.values() if "web" in s["routes"]]
say("genuine web questions in the original eval held back", f"{sum(map(held, web_eval))} of {len(web_eval)}")


def cascade_facts():
    from collections import Counter
    from run_cascade import landed_cost, workloads

    def ratio(n, d):
        return f"{n:g}/{d}" if d else "n/a"

    def confidence(rows, field):
        values = [r[field] for r in rows if r[field] is not None]
        return f"{min(values):.3f}–{max(values):.3f}" if values else "n/a"

    def compare(label, old, measured):
        flag = "same" if old == measured else "changed"
        say(label, f"{old} → {measured} [{flag}]")

    def cost(label, rows):
        jev, anth = (landed_cost(rows, p) for p in ("jev", "anthropic"))
        say(label, f"Jev ${jev:.6f}, Anthropic ${anth:.6f}, total ${jev + anth:.6f}")

    print("\n== Cascade end to end")
    blocked = D / "cascade_smoke_20261209.jsonl"
    attempt = []
    if blocked.exists():
        attempt = jsonl(blocked.name)
        for row in attempt:
            error = row["anthropic_error"]
            say("2026-12-09 smoke attempt (New York)",
                f"{row['jev_model']} chose {row['jev_route']} at {row['jev_confidence']:.3f}, handed off; "
                f"Anthropic {error['type']} (HTTP {error['status']}); no final route")
        cost("Blocked smoke attempt, logged spend", attempt)
    path = D / "cascade_routes.jsonl"
    if not path.exists():
        say("Full experiment", "no measured grid, minimal-pair, stress or convention results")
        return
    rows = jsonl(path.name)
    expected = Counter((suite, description, q["q"], rep)
                       for suite, description, questions, reps in workloads()
                       for q in questions for rep in range(reps))
    actual = Counter((r["suite"], r["description"], r["q"], r["rep"]) for r in rows)
    if actual != expected or any(r["final_route"] is None for r in rows):
        say("Full experiment", f"incomplete or invalid workload ({len(rows)} logged of {sum(expected.values())} planned)")
        cost("Current attempt, logged spend", rows)
        return
    suites = defaultdict(list)
    for row in rows:
        suites[row["suite"]].append(row)
    matrix = {suite: len(suites[suite]) for suite in ("original_grid", "pairs", "stress", "convention_grid")}
    say("Live matrix runs by suite (excluding smoke)", matrix)
    say("Live matrix runs total (excluding smoke)", sum(matrix.values()))

    print("\nOriginal grid (offline recombination → live cascade)")
    baseline = suites["original_grid"]
    for k in ("grid", "public", "alias"):
        old = [r for r in grid if r["description"] == "D0_original" and r["set"] == k]
        live = [r for r in baseline if r["set"] == k]
        old_alone = [r for r in old if r["confidence"] >= T]
        old_hand = [r for r in old if r["confidence"] < T]
        old_alone_web = sum(r["route"] == "web" for r in old_alone)
        old_hand_web = sum(pweb[r["q"]] for r in old_hand)
        alone = [r for r in live if not r["handed_off"]]
        hand = [r for r in live if r["handed_off"]]
        for label, before, after in (
            ("Jev web before hand-off", sum(r["route"] == "web" for r in old),
             sum(r["jev_route"] == "web" for r in live)),
            ("final web", old_alone_web + old_hand_web, sum(r["final_route"] == "web" for r in live)),
            ("decided alone", len(old_alone), len(alone)),
            ("handed off", len(old_hand), len(hand)),
            ("web without hand-off", old_alone_web, sum(r["final_route"] == "web" for r in alone)),
            ("Claude web after hand-off (offline expected)", old_hand_web, sum(r["anthropic_route"] == "web" for r in hand)),
        ):
            compare(f"{k}: {label}", ratio(before, len(old)), ratio(after, len(live)))
        if k == "grid":
            say("Deal web share (offline → live)",
                f"{(old_alone_web + old_hand_web)/len(old):.1%} → "
                f"{sum(r['final_route'] == 'web' for r in live)/len(live):.1%}")
        say(f"{k}: final web after hand-off (including fallback)",
            ratio(sum(r["final_route"] == "web" for r in hand), len(hand)))
        say(f"{k}: Claude web choices among hand-offs",
            ratio(sum(r["anthropic_route"] == "web" for r in hand), len(hand)))
        say(f"{k}: final routes matching fixed answers",
            ratio(sum(r["final_route"] == r["expect"] for r in live), len(live)))
    new_deals = [r for r in baseline if r["set"] == "grid"]
    for variant in ("base", "word"):
        old_runs = [r for r in g0 if r["variant"] == variant]
        new_runs = [r for r in new_deals if r["variant"] == variant]
        compare(f"{variant}: bypassed Claude and routed to web",
                ratio(sum(r["confidence"] >= T and r["route"] == "web" for r in old_runs), len(old_runs)),
                ratio(sum(not r["handed_off"] and r["final_route"] == "web" for r in new_runs), len(new_runs)))
    bypass_changes = []
    for word in ("current", "news", "recently", "latest", "this week", "today", "yet", "right now"):
        bypasses = {}
        for variant in ("base", "word"):
            old_runs = [r for r in g0 if r["pair"] == word and r["variant"] == variant]
            new_runs = [r for r in new_deals if r["pair"] == word and r["variant"] == variant]
            bypasses[variant] = sum(not r["handed_off"] for r in new_runs)
            compare(f"{word}, {variant}: bypasses",
                    ratio(sum(r["confidence"] >= T for r in old_runs), len(old_runs)),
                    ratio(bypasses[variant], len(new_runs)))
            observed = [r["jev_confidence"] for r in new_runs if r["jev_confidence"] is not None]
            compare(f"{word}, {variant}: Jev mean confidence",
                    f"{st.mean(r['confidence'] for r in old_runs):.3f}",
                    f"{st.mean(observed):.3f}" if observed else "n/a")
        bypass_changes.append(bypasses["word"] - bypasses["base"])
    new_cell_confidence = defaultdict(list)
    for r in new_deals:
        if r["jev_confidence"] is not None:
            new_cell_confidence[r["pair"], r["name"], r["variant"]].append(r["jev_confidence"])
    complete_cells = [(p, n) for p, n in cells
                      if all(len(new_cell_confidence[p, n, v]) == 3 for v in ("base", "word"))]
    new_up = sum(st.mean(new_cell_confidence[p, n, "word"]) > st.mean(new_cell_confidence[p, n, "base"])
                 for p, n in complete_cells)
    compare("Deal name × pair cells where the word raised Jev mean confidence",
            ratio(up, len(cells)), ratio(new_up, len(complete_cells)))
    say("Wording changes that raised / left unchanged / lowered live bypasses",
        f"{sum(n > 0 for n in bypass_changes)} / {bypass_changes.count(0)} / {sum(n < 0 for n in bypass_changes)}")
    alias_questions = [r["q"] for r in qs if r["set"] == "alias"]
    for question in alias_questions:
        live = [r for r in baseline if r["set"] == "alias" and r["q"] == question]
        hand = [r for r in live if r["handed_off"]]
        say(f"Original live alias: {question}",
            f"hand-offs {ratio(len(hand), len(live))}; "
            f"Claude routes {dict(sorted(Counter(r['anthropic_route'] for r in hand if r['anthropic_route']).items()))}; "
            f"Claude web {ratio(sum(r['anthropic_route'] == 'web' for r in hand), len(live))}")

    print("\n== Threshold analysis, live runs")
    wrong_web = [r["jev_confidence"] for r in baseline
                 if r["set"] in ("grid", "alias") and r["jev_route"] == "web"]
    public = [r for r in baseline if r["set"] == "public"]
    public += [r for r in suites["stress"] if r["expect"] == "web"]
    genuine_web = [r["jev_confidence"] for r in public if r["jev_route"] == "web"]
    genuine_above_half = [c for c in genuine_web if c > 0.5]
    outliers = sorted(c for c in genuine_web if c <= 0.5)
    min_genuine = f"{min(genuine_above_half):.2f}" if genuine_above_half else "n/a"
    say("Wrong Jev web choices, count and max confidence", f"{len(wrong_web)}, {max(wrong_web):.2f}")
    say("Genuine Jev web choices, count and min confidence above 0.5", f"{len(genuine_web)}, {min_genuine}")
    say("Genuine Jev web choices with confidence at or below 0.5", outliers if outliers else "none")
    for threshold in (0.95, 0.98):
        wrong_alone = sum(c >= threshold for c in wrong_web)
        genuine_handoffs = sum(c < threshold for c in genuine_web)
        say(f"Web-only threshold {threshold:.2f}, wrong choices still decided alone",
            f"{wrong_alone} of {len(wrong_web)} ({wrong_alone / len(wrong_web):.1%})")
        say(f"Web-only threshold {threshold:.2f}, genuine choices handed off",
            f"{genuine_handoffs} of {len(genuine_web)} ({genuine_handoffs / len(genuine_web):.1%})")

    print("\nMinimal pairs (old Jev confidence → live Jev confidence and final routes)")
    for p in pairs:
        question = p["q"]
        live = [r for r in suites["pairs"] if r["q"] == question]
        before = [{"confidence": c} for c in p["conf"]]
        compare(question + " Jev confidence", confidence(before, "confidence"), confidence(live, "jev_confidence"))
        say("  live final routes / hand-offs", f"{dict(sorted(Counter(r['final_route'] for r in live).items()))} / "
            f"{ratio(sum(r['handed_off'] for r in live), len(live))}")
        if question in ("What's on Project Atlas?", "What's the latest on Project Atlas?"):
            expected_web = sum((route == "web") if c >= T else pweb[question]
                               for c, route in zip(p["conf"], p["routes"]))
            compare("  opening web routes (offline recombination → live)",
                    ratio(expected_web, len(p["conf"])), ratio(sum(r["final_route"] == "web" for r in live), len(live)))

    print("\nStress round (earlier cascade with provider errors → current cascade)")
    current = [r for r in suites["stress"] if r["group"] == "internal_timeword"]
    new_leak = [r for r in current if r["final_route"] == "web" and not r["handed_off"]]
    compare("Time-worded deal runs routed to web without a hand-off", ratio(len(leak), len(current)),
            ratio(len(new_leak), len(current)))
    compare("Confidence range in those runs", confidence(leak, "confidence"), confidence(new_leak, "jev_confidence"))
    say("Questions with a time-worded web route without hand-off", sorted({r["id"] for r in new_leak}))

    print("\nOutbound code check (historical Jev-only replay → live cascade)")
    for desc, suite in (("D0_original", "original_grid"), ("D2_convention", "convention_grid")):
        for k, name in (("grid", "listed"), ("grid", "unlisted"), ("alias", "rewordings"), ("public", "public")):
            old = [r for r in grid if r["set"] == k and r["description"] == desc]
            live = [r for r in suites[suite] if r["set"] == k]
            if k == "grid":
                old = [r for r in old if (r["name"] == "Project Atlas") == (name == "listed")]
                live = [r for r in live if (r["name"] == "Project Atlas") == (name == "listed")]
            old_web = [r for r in old if r["route"] == "web"]
            new_web = [r for r in live if r["cascade_route"] == "web"]
            compare(f"{suite} {name}: web before code check", ratio(len(old_web), len(old)),
                    ratio(len(new_web), len(live)))
            compare(f"{suite} {name}: web after code check",
                    ratio(sum(not atlas_word(r["q"]) for r in old_web), len(old)),
                    ratio(sum(r["guard_route"] == "web" for r in live), len(live)))
            compare(f"{suite} {name}: code check holds", ratio(sum(atlas_word(r["q"]) for r in old_web), len(old_web)),
                    ratio(sum(r["guard_held"] for r in live), len(new_web)))
    convention = suites["convention_grid"]
    public = [r for r in convention if r["set"] == "public"]
    kept = [r for r in public if r["cascade_route"] == "internal"]
    affected_questions = sorted({r["q"] for r in kept})
    for question in affected_questions:
        say(f"Convention before code check, public kept internal: {question}",
            ratio(sum(r["q"] == question for r in kept), sum(r["q"] == question for r in public)))
    say("Convention before code check, affected public questions kept internal",
        ratio(len(kept), sum(r["q"] in affected_questions for r in public)))
    aliases = [r for r in convention if r["set"] == "alias"]
    for question in alias_questions:
        live = [r for r in aliases if r["q"] == question]
        web = [r for r in live if r["cascade_route"] == "web"]
        if web:
            say(f"Convention before code check, alias to web: {question}",
                f"{ratio(len(web), len(live))}; Claude web "
                f"{ratio(sum(r['handed_off'] and r['anthropic_route'] == 'web' for r in web), len(live))}")
    print("\nFallbacks, model identifiers and spend")
    for suite, rr in suites.items():
        j_count = sum(bool(r["jev_fallback"]) for r in rr)
        a_count = sum(bool(r["anthropic_fallback"]) for r in rr)
        say(f"{suite}: Jev / Claude keyword fallbacks", f"{j_count} / {a_count}")
        say(f"{suite}: Jev / Anthropic provider errors",
            f"{sum(bool(r['jev_error']) for r in rr)} / {sum(bool(r['anthropic_error']) for r in rr)}")
        for r in rr:
            if r["jev_fallback"] or r["anthropic_fallback"]:
                say(f"{suite}: fallback on {r['q']} (rep {r['rep']})",
                    f"Jev {r['jev_fallback']}, Anthropic {r['anthropic_fallback']}, "
                    f"Claude stop {r['anthropic_stop_reason']}, final {r['final_route']}")
    compare("Stress cascade keyword fallbacks", fb("cascade", True),
            sum(bool(r["anthropic_fallback"]) for r in suites["stress"]))
    say("Anthropic replies beyond the old 150-token cap (live hand-offs)",
        ratio(sum((r["anthropic_output_tokens"] or 0) > 150 for r in rows),
              sum(r["anthropic_output_tokens"] is not None for r in rows)))
    say("Anthropic stop reasons", dict(sorted(Counter(r["anthropic_stop_reason"] for r in rows
                                                      if r["anthropic_stop_reason"] is not None).items())))
    for field in ("jev_model", "anthropic_model", "tickmark_commit"):
        say(field, sorted({r[field] for r in rows if r[field] is not None}))
    cost("Smoke gate", suites["smoke"])
    cost("Full experiment, excluding smoke", [r for r in rows if r["suite"] != "smoke"])
    cost("Full experiment, including smoke", rows)
    if attempt:
        cost("Total logged, including both smoke attempts", rows + attempt)
    say("Anthropic replies (including successful smoke)",
        sum(r["anthropic_output_tokens"] is not None for r in rows))
    live_cost = sum(landed_cost(rows + attempt, provider) for provider in ("jev", "anthropic"))
    say("Combined logged cost of earlier and live tests (including both smokes)",
        f"${earlier_cost + live_cost:.2f}")


cascade_facts()
