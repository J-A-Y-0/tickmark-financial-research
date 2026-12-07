"""Draw the article's three figures from the run files in this folder.
usage: python3 charts.py [out_dir]   (writes 02-one-word.png, 02-overlap.png and 02-pipeline.png; default: this folder)"""
import json, random, statistics as st, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

D = Path(__file__).parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else D
OUT.mkdir(parents=True, exist_ok=True)
INK, MUTE, RUST, SLATE, RULE = "#2B2F36", "#8A9099", "#A65B4F", "#6F7C89", "#DDE0E4"
T = 0.8
plt.rcParams["font.family"] = "DejaVu Sans"
grid = json.load(open(D / "grid_routes.json"))
run1 = json.load(open(D / "routes.json"))
evalq = {}
for line in open(D / "eval_cases.jsonl"):
    c = json.loads(line)
    for i, s in enumerate(c["sub_questions"]):
        evalq[f"{c['id']}.{i}"] = s


def clean(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(MUTE)
    ax.tick_params(axis="x", colors=MUTE, labelsize=8.5, length=0)


# Figure 1: one word moves the router's confidence across the hand-off threshold
pairs = {"news": "Any news on X?", "latest": "What's the latest on X?", "today": "Where does X stand today?",
         "recently": "What happened with X recently?", "right now": "Is X on track right now?",
         "current": "What is the current status of X?", "yet": "Has X closed yet?", "this week": "What changed on X this week?"}
g = [r for r in grid if r["description"] == "D0_original" and r["set"] == "grid"]
rows = []
for pid, label in pairs.items():
    b = [r for r in g if r["pair"] == pid and r["variant"] == "base"]
    w = [r for r in g if r["pair"] == pid and r["variant"] == "word"]
    names = sorted(set(r["name"] for r in b))
    rows.append(dict(pid=pid, label=label,
                     bm=st.mean(r["confidence"] for r in b), wm=st.mean(r["confidence"] for r in w),
                     bn=[st.mean(r["confidence"] for r in b if r["name"] == n) for n in names],
                     wn=[st.mean(r["confidence"] for r in w if r["name"] == n) for n in names],
                     ba=sum(r["confidence"] >= T for r in b), wa=sum(r["confidence"] >= T for r in w), n=len(b)))
rows.sort(key=lambda s: s["wm"] - s["bm"], reverse=True)
fig, ax = plt.subplots(figsize=(10, 5.2), dpi=200)
for i, s in enumerate(rows):
    y = len(rows) - 1 - i
    ax.plot([0.25, 1.0], [y, y], color=RULE, lw=0.6, zorder=0)
    ax.scatter(s["bn"], [y] * len(s["bn"]), s=14, color=SLATE, alpha=0.35, lw=0, zorder=2)
    ax.scatter(s["wn"], [y] * len(s["wn"]), s=14, color=RUST, alpha=0.35, lw=0, zorder=2)
    if abs(s["wm"] - s["bm"]) > 0.03:
        ax.annotate("", xy=(s["wm"], y), xytext=(s["bm"], y),
                    arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.2, shrinkA=5, shrinkB=5), zorder=3)
    ax.scatter([s["bm"]], [y], s=60, facecolor="white", edgecolor=SLATE, lw=1.6, zorder=4)
    ax.scatter([s["wm"]], [y], s=60, color=RUST, zorder=4)
    ax.text(0.235, y + 0.12, f'"{s["pid"]}"', ha="right", va="center", fontsize=10.5, color=INK, fontweight="bold")
    ax.text(0.235, y - 0.24, s["label"], ha="right", va="center", fontsize=7.8, color=MUTE)
    ax.text(1.03, y, f"{s['ba']} → {s['wa']} of {s['n']}", ha="left", va="center", fontsize=9.5,
            color=RUST if s["wa"] > s["ba"] else MUTE)
ax.axvline(T, color=INK, lw=1, ls=(0, (3, 3)), zorder=1)
ax.text(T, len(rows) - 0.4, "hand-off threshold", ha="center", va="bottom", fontsize=8.5, color=INK)
ax.text(1.03, len(rows) - 0.4, "runs decided\nwithout a hand-off", ha="left", va="bottom", fontsize=8.5, color=INK)
ax.set_xlim(0.25, 1.0); ax.set_ylim(-0.7, len(rows) - 0.15); ax.set_yticks([])
clean(ax)
ax.set_xlabel("Small model's confidence. All 288 runs chose web search, which is the wrong source.",
              fontsize=9, color=INK, labelpad=8)
ax.scatter([], [], s=40, facecolor="white", edgecolor=SLATE, lw=1.4, label="without the word")
ax.scatter([], [], s=40, color=RUST, label="with the word")
ax.legend(loc="upper left", bbox_to_anchor=(-0.34, -0.09), ncol=2, frameon=False, fontsize=8.5, labelcolor=INK)
plt.subplots_adjust(left=0.27, right=0.85, top=0.93, bottom=0.17)
plt.savefig(OUT / "02-one-word.png", facecolor="white"); plt.close()

# Figure 2: wrong and genuine web choices overlap at the top of the confidence scale
right = [r["confidence"] for r in grid if r["description"] == "D0_original" and r["set"] == "public" and r["route"] == "web"]
right += [r["confidence"] for r in run1 if r["router"] == "jev" and r["route"] == "web" and r["id"] in evalq and "web" in evalq[r["id"]]["routes"]]
right += [r["confidence"] for r in run1 if r["router"] == "jev" and r["route"] == "web" and r["id"].startswith("P")]
wrong = [r["confidence"] for r in grid if r["description"] == "D0_original" and r["set"] in ("grid", "alias") and r["route"] == "web"]
wrong += [r["confidence"] for r in run1 if r["router"] == "jev" and r["route"] == "web" and r["id"].startswith("E")]
random.seed(7)
fig, ax = plt.subplots(figsize=(10, 3.4), dpi=200)
for y, vals, col in ((1, wrong, RUST), (0, right, SLATE)):
    ax.scatter(vals, [y + random.uniform(-0.2, 0.2) for _ in vals], s=12, color=col, alpha=0.55, lw=0)
ax.axvline(T, color=INK, lw=1, ls=(0, (3, 3)))
ax.text(T - 0.004, 1.55, "hand-off threshold 0.8", ha="right", va="center", fontsize=8.5, color=INK)
lo, hi = min(c for c in right if c > 0.5), max(wrong)
ax.axvspan(lo, hi, color=INK, alpha=0.06, lw=0)
ax.text((lo + hi) / 2, -0.62, f"overlap\n{lo:.2f}–{hi:.2f}", ha="center", va="center", fontsize=8, color=INK)
ax.set_yticks([0, 1])
ax.set_yticklabels([f"Questions that belong\non the web ({len(right)})", f"Questions about a\nconfidential deal ({len(wrong)})"],
                   fontsize=9, color=INK)
ax.tick_params(axis="y", length=0)
ax.set_ylim(-0.85, 1.75); ax.set_xlim(0.15, 1.01)
clean(ax)
ax.set_xlabel("Small model's confidence when it chose web search", fontsize=9, color=INK)
plt.tight_layout(); plt.savefig(OUT / "02-overlap.png", facecolor="white"); plt.close()

# Figure 3: where the outbound check sits
fig, ax = plt.subplots(figsize=(10, 2.15), dpi=200)
ax.set_xlim(0, 10); ax.set_ylim(0.2, 2.15); ax.axis("off")
W = 1.75
boxes = [(0.15, 1.3, "Question", None, False), (1.75, W, "Route", "small model;\nlarge model if unsure", False),
         (3.75, W, "Outbound check", "may this question\nleave the firm?", True),
         (5.75, W, "Access check", "may this person\nuse this source?", False),
         (7.85, W, "Search", "filings, internal\nresearch or the web", False)]
for x, w, title, sub, new in boxes:
    ax.add_patch(FancyBboxPatch((x, 0.75), w, 1.25, boxstyle="round,pad=0.02,rounding_size=0.08",
                                facecolor="white", edgecolor=RUST if new else MUTE, lw=1.8 if new else 1))
    ax.text(x + w / 2, 1.62 if sub else 1.375, title, ha="center", va="center", fontsize=10.5,
            color=RUST if new else INK, fontweight="bold")
    if sub:
        ax.text(x + w / 2, 1.13, sub, ha="center", va="center", fontsize=8, color=RUST if new else MUTE, linespacing=1.3)
for x0, x1 in ((1.45, 1.75), (3.5, 3.75), (5.5, 5.75), (7.5, 7.85)):
    ax.annotate("", xy=(x1, 1.375), xytext=(x0, 1.375), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1))
ax.text(1.75 + W / 2, 0.62, "a model decides", ha="center", va="top", fontsize=8, color=MUTE)
ax.text(3.75 + W / 2, 0.62, "new: code decides,\nsends nothing out", ha="center", va="top", fontsize=8, color=RUST, linespacing=1.3)
ax.text(5.75 + W / 2, 0.62, "code decides,\non the final route", ha="center", va="top", fontsize=8, color=MUTE, linespacing=1.3)
plt.subplots_adjust(left=0.01, right=0.99, top=0.98, bottom=0.02)
plt.savefig(OUT / "02-pipeline.png", facecolor="white"); plt.close()
print("wrote", [p.name for p in sorted(OUT.glob("02-*.png"))])
