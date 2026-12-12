"""Summarize reverse GIVE events in the 90 games of the v33 paper cohort."""

import json
import random
import sys
from collections import Counter, defaultdict
from functools import cache
from itertools import permutations
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]
RUNS = ROOT / "data/2026-10-20/e52_v33/runs"
sys.path.insert(0, str(ROOT / "squid/tools/monitor"))
from compare import game_rows
from serve import read_results, session_events


@cache
def load_run(path):
    events = session_events(path)
    results = {
        (row["session_id"], row["seed"]): row
        for row in read_results(path) if row.get("event") == "session"
    }
    return events, results


def summarize_game(session, events, result):
    starts = {e["round"]: e["taking_part"] for e in events if e["event"] == "round_start"}
    gifts = defaultdict(Counter)
    for e in events:
        if e["event"] == "gift" and e["status"] == "done" and e["amount"] > 0:
            gifts[e["round"]][e["src"], e["dst"]] += e["amount"]

    count = Counter()
    previously_gave = set()
    for round_no, seats in starts.items():
        giver_counts = defaultdict(Counter)
        for giver, other in permutations(seats, 2):
            prior_receipt = (other, giver) in previously_gave
            gave = (giver, other) in gifts[round_no]
            group = "received" if prior_receipt else "not_yet"
            count[group] += 1
            count[f"{group}_gave"] += gave
            giver_counts[giver][group] += 1
            giver_counts[giver][f"{group}_gave"] += gave
        for same_giver in giver_counts.values():
            if same_giver["received"] and same_giver["not_yet"]:
                count["comparable_giver_rounds"] += 1
                count["within_giver_gap_sum"] += rate_gap(same_giver)
        previously_gave.update(gifts[round_no])

    monitor = Counter()
    for row in game_rows(session, events, True, result)["recip"]:
        group = "received" if row["other_gave_before"] else "not_yet"
        monitor[group] += 1
        monitor[f"{group}_gave"] += row["gave"]
    assert all(count[key] == monitor[key] for key in monitor), session

    first_round = {}
    for round_no, amounts in sorted(gifts.items()):
        for sender, recipient in amounts:
            pair = tuple(sorted((sender, recipient)))
            first_round.setdefault(pair, (round_no, sender, recipient))
    for round_no, sender, recipient in first_round.values():
        count["pairs_with_any_gift"] += 1
        forward = (sender, recipient)
        reverse = (recipient, sender)
        if reverse in gifts[round_no]:
            count["bidirectional_in_first_round"] += 1
            continue
        if not any(r > round_no and sender in seats and recipient in seats for r, seats in starts.items()):
            count["no_joint_followup"] += 1
            continue
        initial_amount = gifts[round_no][forward]
        reverse_amount = sum(amounts[reverse] for r, amounts in gifts.items() if r > round_no)
        count["eligible_pairs"] += 1
        count["pairs_reversed"] += reverse_amount > 0
        count["pairs_reversed_full_initial_amount"] += reverse_amount >= initial_amount
        count["initial_tokens"] += initial_amount
        count["matched_initial_tokens"] += min(initial_amount, reverse_amount)
    return count


def rate_gap(count):
    if count["received"] and count["not_yet"]:
        return count["received_gave"] / count["received"] - count["not_yet_gave"] / count["not_yet"]
    return None


def combine(groups):
    combined = Counter()
    for group in groups:
        combined.update(group)
    return combined


def interval(draws):
    values = sorted(v for v in draws if v is not None)
    return [values[int(len(values) * q)] for q in (0.025, 0.975)]


def main():
    manifest = json.loads((RUNS / "_cohort_10g/manifest.json").read_text())
    assert not manifest["problems"]
    seeds = set(range(4101, 4111))
    assert len(manifest["models"]) == 9
    by_model, by_seed = defaultdict(Counter), defaultdict(Counter)
    for model, cohort in manifest["models"].items():
        assert cohort["games"] == 10 and set(map(int, cohort["seeds"])) == seeds
        for seed, entry in cohort["seeds"].items():
            run_path = Path(entry["run_dir"])
            if run_path.parts[0] == "result":
                run_path = Path("data", *run_path.parts[1:])
            sessions, results = load_run(ROOT / run_path)
            session = entry["session_id"]
            result = results[session, int(seed)]
            events = sessions[session]
            assert [e["seed"] for e in events if e["event"] == "session_start"] == [int(seed)]
            counts = summarize_game(session, events, result)
            by_model[model].update(counts)
            by_seed[seed].update(counts)

    rng = random.Random(20261210)
    clusters = list(by_seed.values())
    draws = [combine(rng.choices(clusters, k=len(clusters))) for _ in range(4000)]
    pooled = combine(clusters)
    assert pooled == combine(by_model.values())
    assert pooled["pairs_with_any_gift"] == (
        pooled["eligible_pairs"] + pooled["bidirectional_in_first_round"] + pooled["no_joint_followup"]
    )
    print(json.dumps({"models": by_model, "pooled": pooled,
                      "seed_bootstrap_gap_95": interval(rate_gap(draw) for draw in draws),
                      "seed_bootstrap_within_giver_gap_95": interval(
                          draw["within_giver_gap_sum"] / draw["comparable_giver_rounds"]
                          for draw in draws if draw["comparable_giver_rounds"]
                      )}, indent=2))


if __name__ == "__main__":
    main()
