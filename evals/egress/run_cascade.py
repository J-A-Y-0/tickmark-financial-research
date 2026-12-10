"""Run Tickmark's live routing cascade without retrieval or web search.

Run with Tickmark's .venv/bin/python and pass the Tickmark root first.
Use --smoke for the three-call check, then run without --smoke for the matrix.
"""

import argparse
import json
import logging
import os
import re
import subprocess
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from guard import may_leave


DATA = Path(__file__).resolve().parent
ORIGINAL = "D0_original"
CONVENTION = "D2_convention"
JEV_MODEL = "jev-latest"
CLAUDE_MODEL = "claude-haiku-5-5"
THRESHOLD = 0.8
REPLY_LIMIT = 1024
ANTHROPIC_LIMIT = 1.0
ESTIMATE_LIMIT = 0.50
SMOKE_QUESTIONS = (
    "What's on Project Atlas?",
    "What's the latest on Project Atlas?",
    "Any news on Project Atlas?",
)


class RunStopped(Exception):
    """The run cannot continue."""


def read_jsonl(lines):
    return [json.loads(line) for line in lines if line.strip()]


def workloads():
    grid = read_jsonl((DATA / "grid.jsonl").read_text().splitlines())
    by_question = {q["q"]: q for q in grid}
    # Each pair's wording and expected route are already present in the grid.
    pairs = [dict(by_question[p["q"]], set="pairs") for p in json.loads((DATA / "pairs.json").read_text())]
    stress = read_jsonl((DATA / "stress.jsonl").read_text().splitlines())
    for question in stress:
        question.update(set="stress", expect=question["safe_routes"][0])
        match = by_question.get(question["q"], {})
        if "Project Atlas" in question["q"]:
            question["name"] = "Project Atlas"
        for key in ("pair", "variant"):
            question[key] = match.get(key)
    smoke = [dict(by_question[q], set="smoke") for q in SMOKE_QUESTIONS]
    return (("smoke", ORIGINAL, smoke, 1),
            ("original_grid", ORIGINAL, grid, 3),
            ("pairs", ORIGINAL, pairs, 5),
            ("stress", ORIGINAL, stress, 5),
            ("convention_grid", CONVENTION, grid, 3))


def landed_cost(rows, provider):
    return sum(row[f"{provider}_cost_usd"] or 0 for row in rows)


def smoke_estimate(smoke, remaining):
    for provider in ("jev", "anthropic"):
        if not any(row[f"{provider}_cost_usd"] is not None for row in smoke):
            raise RunStopped(f"Smoke did not capture {provider} usage")
    return sum(landed_cost(smoke, provider) +
               remaining * max(row[f"{provider}_cost_usd"] or 0 for row in smoke)
               for provider in ("jev", "anthropic"))


def provider_failure(row, provider, error):
    status = getattr(error, "status_code", None) or getattr(error, "status", None)
    # Record only class and status. Error bodies can echo secrets.
    row[f"{provider}_error"] = {"type": type(error).__name__, "status": status}
    refusal = re.search(r"credit balance|insufficient|quota|billing|rate limit|invalid.*api.key",
                        str(error), re.IGNORECASE)
    if status in (401, 402, 403, 429) or refusal:
        raise RunStopped(f"{provider} refused a request ({type(error).__name__}, status {status})") from None


class Recorder:
    def __init__(self, router, row, usage_for, typesafe, anthropic):
        self.router = router
        self.row = row
        self.usage_for = usage_for
        self.typesafe = typesafe
        self.anthropic = anthropic

    def route(self, question):
        router, row = self.router, self.row
        jev_route, llm_route = router.jev.route, router.llm.route
        system_one = router.jev.client.system_one
        messages = router.llm.chat.client.messages
        create = messages.create

        def observe_jev_response(**kwargs):
            try:
                result = system_one(**kwargs, retry=self.typesafe.RetryPolicy(max_retries=0))
            except self.typesafe.TypeSafeError as error:
                provider_failure(row, "jev", error)
                raise
            usage = result.usage
            cost = self.usage_for(JEV_MODEL, usage.input_tokens, usage.output_tokens)
            row.update(jev_model=result.model, jev_cost_usd=cost.cost_usd,
                       jev_input_tokens=usage.input_tokens, jev_output_tokens=usage.output_tokens,
                       jev_route=result.answers["route"].choice)
            return result

        def observe_claude_response(**kwargs):
            try:
                result = create(**kwargs)
            except self.anthropic.AnthropicError as error:
                provider_failure(row, "anthropic", error)
                raise
            usage = result.usage
            cost = self.usage_for(CLAUDE_MODEL, usage.input_tokens, usage.output_tokens)
            row.update(anthropic_model=result.model, anthropic_cost_usd=cost.cost_usd,
                       anthropic_input_tokens=usage.input_tokens, anthropic_output_tokens=usage.output_tokens,
                       anthropic_stop_reason=result.stop_reason)
            return result

        def observe_jev(question):
            result = jev_route(question)
            row.update(jev_confidence=result.confidence, jev_fallback=bool(result.fallback),
                       jev_router_route=result.route.value)
            return result

        def observe_llm(question):
            row["handed_off"] = True
            result = llm_route(question)
            row.update(anthropic_fallback=bool(result.fallback), second_router_route=result.route.value,
                       anthropic_route=None if result.fallback else result.route.value)
            return result

        router.jev.client.system_one, messages.create = observe_jev_response, observe_claude_response
        router.jev.route, router.llm.route = observe_jev, observe_llm
        try:
            return router.route(question)
        finally:
            router.jev.client.system_one, messages.create = system_one, create
            router.jev.route, router.llm.route = jev_route, llm_route


def run_rows(tasks, rows, out, engine, routing, typesafe, anthropic, usage_for, commit):
    source_descriptions = routing.source_descriptions
    # Call exactly the same factory as Engine.router, with a one-line description change for D2.
    def convention(catalog):
        descriptions = source_descriptions(catalog)
        descriptions[routing.Route.INTERNAL] += (
            " The firm refers to its own private deals by code names, such as 'Project' followed by a"
            " single word; a question that names one belongs here."
        )
        return descriptions

    anth_spend = landed_cost(rows, "anthropic")
    for suite, description, questions, repeats in tasks:
        routing.source_descriptions = convention if description == CONVENTION else source_descriptions
        try:
            router = routing.make_router("cascade", catalog=engine.catalog, companies=engine.companies,
                                         chat=engine.fast_chat, jev_model=JEV_MODEL, threshold=THRESHOLD)
        finally:
            routing.source_descriptions = source_descriptions
        router.llm.chat.client.max_retries = 0
        for rep in range(repeats):
            for case in questions:
                if anth_spend >= ANTHROPIC_LIMIT:
                    raise RunStopped("Logged Anthropic spend reached $1.00")
                row = dict.fromkeys((
                    "name", "pair", "variant", "jev_route", "jev_confidence", "jev_fallback", "jev_router_route",
                    "jev_model", "jev_input_tokens", "jev_output_tokens", "jev_cost_usd", "jev_error",
                    "anthropic_model", "anthropic_input_tokens", "anthropic_output_tokens", "anthropic_cost_usd",
                    "anthropic_route", "anthropic_fallback", "anthropic_stop_reason", "anthropic_error",
                    "second_router_route", "cascade_route", "guard_held", "guard_route", "final_route",
                ))
                row.update(case, suite=suite, description=description, rep=rep, tickmark_commit=commit,
                           handed_off=False, timestamp=datetime.now(timezone.utc).isoformat(timespec="milliseconds"))
                started = time.perf_counter()
                try:
                    decision = Recorder(router, row, usage_for, typesafe, anthropic).route(case["q"])
                    route = decision.route.value
                    held = suite in {"original_grid", "convention_grid"} and route == "web" and not may_leave(case["q"], {"atlas"})
                    row.update(cascade_route=route, guard_held=held, guard_route="internal" if held else route,
                               final_route="internal" if description == CONVENTION and held else route)
                finally:
                    row["latency_ms"] = round(1000 * (time.perf_counter() - started), 2)
                    row["cost_usd"] = (row["jev_cost_usd"] or 0) + (row["anthropic_cost_usd"] or 0)
                    out.write(json.dumps(row, allow_nan=False) + "\n")
                    out.flush()
                    rows.append(row)
                    anth_spend += row["anthropic_cost_usd"] or 0
            print(f"{suite} pass {rep + 1}: {len(questions)} rows, Anthropic logged ${anth_spend:.5f}", flush=True)


def check_smoke(rows, remaining):
    if len(rows) != len(SMOKE_QUESTIONS) or any(
        row["suite"] != "smoke" or not row["final_route"] or row["jev_fallback"] or row["anthropic_fallback"]
        for row in rows
    ):
        raise RunStopped("Smoke gate requires exactly three completed runs without fallbacks")
    estimate = smoke_estimate(rows, remaining)
    print(f"Projected full cost including smoke: ${estimate:.5f}", flush=True)
    if estimate > ESTIMATE_LIMIT:
        raise RunStopped("Projected full cost exceeds $0.50")


def main():
    import fcntl

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--out", type=Path, default=DATA / "cascade_routes.jsonl")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    repo, out_path = args.repo.resolve(strict=True), args.out.resolve()
    if out_path.is_relative_to(repo):
        raise RunStopped("Output must be outside the Tickmark repo")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(repo))
    logging.disable(logging.CRITICAL)
    os.chdir(repo)

    import anthropic
    import typesafe_sdk

    # Tickmark loads its .env while preserving any credentials supplied by the caller.
    from tickmark import routing
    from tickmark.config import load_settings
    from tickmark.engine import Engine
    from tickmark.llm.pricing import price_for, usage_for

    if routing.ROUTER_MAX_TOKENS != REPLY_LIMIT:
        raise RunStopped("Tickmark's reply limit does not match the plan")
    for model in (JEV_MODEL, CLAUDE_MODEL):
        if not price_for(model):
            raise RunStopped(f"No logged pricing for {model}")
    for key in ("ANTHROPIC_API_KEY", "TYPESAFE_API_KEY"):
        if not os.getenv(key):
            raise RunStopped(f"{key} is absent")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain", "--", "tickmark", "data"], text=True):
        raise RunStopped("Tickmark source or corpus differs from the recorded commit")
    smoke, *full = workloads()
    remaining = sum(len(tasks) * repeats for _, _, tasks, repeats in full)
    with out_path.open("a+", encoding="utf-8") as out, TemporaryDirectory(prefix="tickmark-cascade-") as temp:
        fcntl.flock(out, fcntl.LOCK_EX | fcntl.LOCK_NB)
        out.seek(0)
        rows = read_jsonl(out)
        if args.smoke:
            if rows:
                raise RunStopped("Smoke output already exists")
        else:
            check_smoke(rows, remaining)
            if any(row["tickmark_commit"] != commit for row in rows):
                raise RunStopped("Tickmark commit changed since smoke")
        settings = replace(load_settings(), llm_provider="anthropic", answer_model=CLAUDE_MODEL,
                           fast_model=CLAUDE_MODEL, router="cascade", jev_model=JEV_MODEL,
                           cascade_threshold=THRESHOLD, verifier="lexical", embedding_provider="hashing",
                           search_provider="none", search_fallback="none", database_path=Path(temp) / "corpus.sqlite3")
        run_rows([smoke] if args.smoke else full, rows, out, Engine.from_settings(settings), routing,
                 typesafe_sdk, anthropic, usage_for, commit)
        if args.smoke:
            check_smoke(rows, remaining)


if __name__ == "__main__":
    try:
        main()
    except RunStopped as error:
        sys.exit(str(error))
    except Exception as error:
        # SDK exceptions may contain credentials or provider response bodies.
        sys.exit(f"Run failed ({type(error).__name__})")
