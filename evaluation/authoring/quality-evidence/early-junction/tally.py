"""Validate the two sealed ballots and apply the frozen pair rule."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from packet import visual_cases
from collect import pilot


def overall_ballot(path, expected):
    rows = pilot.read(path)["overall"]
    if len(rows) != len(expected) or {row["pair"] for row in rows} != expected:
        raise ValueError(f"incomplete overall ballot: {path}")
    for row in rows:
        if row["choice"] not in {"left", "right", "tie"} or not row["reason"].strip():
            raise ValueError(f"invalid overall choice: {row}")
        losses = row["serious_loss"]
        if (
            isinstance(losses, dict)
            and set(losses) == {"left", "right", "reason"}
            and all(isinstance(losses[side], bool) for side in ("left", "right"))
        ):
            losses = {side: losses["reason"] for side in ("left", "right") if losses[side]}
        if not isinstance(losses, dict) or any(
            side not in {"left", "right"} or not isinstance(reason, str) or not reason.strip()
            for side, reason in losses.items()
        ):
            raise ValueError(f"invalid serious-loss observations: {row}")
        row["serious_loss"] = losses
    return {row["pair"]: row for row in rows}


def tally(packet, archive, ballots, output):
    reveal = pilot.read(packet / "reveal.json")["pairs"]
    with TemporaryDirectory() as temp:
        dimensions = Path(temp) / "dimensions.json"
        visual_cases.tally(packet, ballots, dimensions)
        by_dimension = pilot.read(dimensions)
    reviews = [overall_ballot(path, set(reveal)) for path in ballots]
    pairs, serious, candidate_briefs = {}, [], set()
    for key, pair in reveal.items():
        choices = [review[key]["choice"] for review in reviews]
        candidate_side = pair["candidate_side"]
        candidate = pair["attempts"][1]
        row = pilot.read(archive / candidate / "receipt.json")
        outcome = "tie"
        if len(set(choices)) == 1 and choices[0] != "tie":
            outcome = "candidate" if choices[0] == candidate_side else "baseline"
        if outcome == "candidate":
            candidate_briefs.add(pair["case"])
        loss = {
            "reviewers_reporting_serious_loss": [
                index for index, review in enumerate(reviews, 1)
                if candidate_side in review[key]["serious_loss"]
            ],
            "author_window_closed_without_completion": not row["author_closed"],
        }
        if loss["author_window_closed_without_completion"] or len(loss["reviewers_reporting_serious_loss"]) == 2:
            serious.append(candidate)
        pairs[key] = {
            "brief": pair["case"], "repetition": pair["repetition"],
            "attempts_baseline_then_candidate": pair["attempts"], "candidate_side": candidate_side,
            "blinded_choices": choices, "outcome": outcome, "candidate_loss": loss,
        }
    counts = {key: sum(row["outcome"] == key for row in pairs.values()) for key in ("candidate", "baseline", "tie")}
    if counts["candidate"] >= 3 and len(candidate_briefs) == 2 and len(serious) < 2:
        recommendation = "Adopt provisionally"
    elif counts["baseline"] >= 3 or len(serious) >= 2:
        recommendation = "Reject"
    else:
        recommendation = "Inconclusive"
    pilot.save(output, {
        "recommendation": recommendation, "counts": counts,
        "candidate_benefit_briefs": sorted(candidate_briefs), "candidate_serious_losses": serious,
        "pairs": pairs, "dimension_tally": by_dimension, "overall": reviews,
    })


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("archive", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("ballots", type=Path, nargs=2)
    args = p.parse_args()
    tally(args.packet, args.archive, args.ballots, args.output)
