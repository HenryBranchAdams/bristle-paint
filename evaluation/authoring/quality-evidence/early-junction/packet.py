"""Build one randomized authoring round with the repository visual review framework."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import shutil

from PIL import Image, ImageDraw

from collect import HERE, DETAIL_SIZE, RAKE, pilot, views
import visual_cases

REVIEW_INSTRUCTIONS = """Judge the four paired paintings independently from the displayed brief and images. Open each pair sheet at full size. The overview, standard detail, and raking detail match scales between sides. Raking light illustrates paint texture. Do not treat taller or flatter paint as an intrinsic advantage.

Copy ballot.json to your assigned output file and fill it in. Use left, right, tie, or unable for the dimension rows, with a specific visual reason for each. The material row should assess distinction between depicted materials as well as paint body. The edges row should assess forms, overlaps, and contacts. The defects row should assess possible damage to previously successful passages where visible and harm to unity or atmosphere. For each pair put your overall choice (left, right, or tie), a concrete reason that weighs success as a painting against the brief, and any serious composition or completion loss (zero, one, or both sides with a reason) in the separate overall entries. Assess the finished work as presented. Ties are valid. Do not look for authors' identities or handling instructions. Read only this packet and write only your own output.
"""


def compose_pair(review, pair):
    sheet = Image.new("RGB", (880, 885), "#202020")
    draw = ImageDraw.Draw(sheet)
    for side, x in [("left", 12), ("right", 448)]:
        draw.text((x, 7), side.capitalize(), fill="white")
        for view, y in [("overview", 26), ("detail", 376), ("rake", 628)]:
            if side == "left" and view != "overview":
                label = "Native detail, enlarged 2×" if view == "detail" else "Matched raking light, enlarged 2×"
                draw.text((x, y - 18), label, fill="white")
            with Image.open(review / f"{pair}-{side}-{view}.png") as image:
                if view != "overview":
                    image = image.resize((DETAIL_SIZE[0] * 2, DETAIL_SIZE[1] * 2), Image.Resampling.NEAREST)
                sheet.paste(image, (x, y))
    sheet.save(review / f"{pair}.png")


def packet(archive, coordinates, output):
    output.mkdir()
    review = output / "review"
    review.mkdir()
    native = output / "native"
    native.mkdir()
    briefs = pilot.read(HERE / "briefs.json")
    pairs = []
    jobs = []
    for record in pilot.read(HERE / "assignments.json"):
        ids = [record[arm] for arm in ("baseline", "candidate")]
        stems = []
        for identifier in ids:
            stem = native / identifier
            crop = coordinates[identifier]
            if crop[2:] != list(DETAIL_SIZE):
                raise ValueError(f"native crop has unmatched dimensions for {identifier}")
            jobs.append((archive / identifier, crop, stem))
            stems.append(stem)
        pair = {
            "case": record["brief"], "repetition": record["repetition"], "intent": briefs[record["brief"]],
            "revision": [pilot.read(archive/id/"receipt.json").get("final_revision") for id in ids],
            "split": "authoring", "painting": True, "attempts": ids,
        }
        pairs.append((pair, stems))
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(views, *job) for job in jobs]
        for future in futures:
            future.result()
    visual_cases.make_review(pairs, review, output, "authoring-early-junction", [
        {"overview": "420 × 320 native", "detail": "160 × 120 native", "raking_light": RAKE}
    ], False)
    reveal = pilot.read(output / "reveal.json")
    ballot = pilot.read(review / "ballot.json")
    ballot["overall"] = []
    brief_map = {}
    for key, pair in reveal["pairs"].items():
        brief_map[key] = pair["intent"]
        ballot["overall"].append(dict(pair=key, choice="", reason="", serious_loss={}))
        compose_pair(review, key)
    pilot.save(review / "ballot.json", ballot)
    pilot.save(review / "briefs.json", brief_map)
    (review / "instructions.txt").write_text(REVIEW_INSTRUCTIONS)
    shutil.rmtree(native)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("coordinates", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    packet(args.archive, pilot.read(args.coordinates), args.output)
