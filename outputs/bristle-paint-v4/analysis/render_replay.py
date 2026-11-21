"""Stream a headless gesture study to a chaptered MP4 at the native canvas resolution."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import Engine, atomic_write, native_name, png


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def layout(actions, sections, fps):
    if not sections or sections[0]["action"] != 0:
        raise ValueError("the first chapter must begin at action zero")
    starts = [s["action"] for s in sections]
    if starts != sorted(set(starts)) or starts[-1] >= len(actions):
        raise ValueError("chapter starts must refer to increasing action indices")
    head, tail = max(1, round(.45*fps)), 3*fps
    counts = [0]*len(actions)
    clock = head
    cues = []
    for index, section in enumerate(sections):
        start = section["action"]
        stop = starts[index+1] if index+1 < len(starts) else len(actions)
        speed = section.get("speed", 10)
        minimum = section.get("minimum_frames", 1)
        if not math.isfinite(speed) or speed <= 0 or not isinstance(minimum, int) or minimum < 1:
            raise ValueError("chapter speed and minimum frame count must be positive")
        cue = dict(title=section["title"], first_action=start, start_frame=clock if index else 0)
        for i in range(start, stop):
            if actions[i]["op"] == "stroke":
                duration = actions[i]["points"][-1][0]
                counts[i] = max(minimum, min(2*fps, math.ceil(duration*fps/(1000*speed))))
                clock += counts[i]
        cues.append(dict(cue, end_frame=clock))
    cues.append(dict(title="Finished painting", start_frame=clock, end_frame=clock+tail))
    return head, tail, counts, cues


def metadata(cues, fps):
    parts = [";FFMETADATA1"]
    for cue in cues:
        title = str(cue["title"])
        for char in ["\\", "=", ";", "#", "\n"]:
            title = title.replace(char, "\\" + char)
        parts.extend(("[CHAPTER]", f"TIMEBASE=1/{fps}", f"START={cue['start_frame']}",
                      f"END={cue['end_frame']}", "title="+title))
    return "\n".join(parts)+"\n"


def stroke_box(action, engine):
    # Footprints, spring deflection, lateral fanning and the lighting neighbor
    # fit within this guard around the entire recorded ferrule path.
    pad = math.ceil(1.7*engine.config["brushes"][action.get("brush", engine.default_brush)]+16)
    xs = [r[1] for r in action["points"]]
    ys = [r[2] for r in action["points"]]
    x, y = max(0, math.floor(min(xs))-pad), max(0, math.floor(min(ys))-pad)
    right, bottom = min(engine.width, math.ceil(max(xs))+pad+1), min(engine.height, math.ceil(max(ys))+pad+1)
    return (x, y, right-x, bottom-y) if right > x and bottom > y else None


def replay(args):
    document = json.loads(args.study.read_bytes())
    sections = json.loads(args.chapters.read_bytes()) if args.chapters else [dict(action=0, title="Painting")]
    actions = document["actions"]
    fps = args.fps
    head, tail, counts, cues = layout(actions, sections, fps)
    args.movie.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.movie.parent) as temp, Engine(document) as engine:
        temp = Path(temp)
        staged = temp/"painting.mp4"
        meta = temp/"chapters.txt"
        meta.write_text(metadata(cues, fps))
        w, h, raw = engine.pixels()
        pixels = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).copy()
        del raw
        view = memoryview(pixels).cast("B")
        fmt = "yuv444p" if w % 2 or h % 2 else "yuv420p"
        command = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                   "-s", f"{w}x{h}", "-r", str(fps), "-i", "pipe:0", "-f", "ffmetadata", "-i", str(meta),
                   "-map", "0:v:0", "-map_metadata", "1", "-map_chapters", "1", "-an",
                   "-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format="+fmt,
                   "-c:v", "libx264", "-threads", str(args.threads), "-preset", "veryfast", "-crf", "16",
                   "-g", str(3*fps), "-color_range", "tv", "-colorspace", "bt709",
                   "-color_primaries", "bt709", "-color_trc", "iec61966-2-1",
                   "-movflags", "+faststart", "-metadata", "title="+args.title, str(staged)]
        chapter_starts = {c["first_action"]:c["title"] for c in cues[:-1]}
        inspected = []
        frames = stroke_count = 0
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            def emit():
                nonlocal frames
                encoder.stdin.write(view)
                frames += 1

            def verify_canvas(label):
                if engine.pixels()[2] != view:
                    raise RuntimeError(f"incomplete stroke-region update at {label}")
                inspected.append(label)

            try:
                for _ in range(head):
                    emit()
                for index, (action, frame_count) in enumerate(zip(actions, counts)):
                    if index in chapter_starts:
                        label = chapter_starts[index]
                        verify_canvas(label)
                        print(f"{frames} frames, {stroke_count} strokes. {label}", flush=True)
                    if not frame_count:
                        engine.apply(action)
                        continue
                    stroke_count += 1
                    crop = stroke_box(action, engine)
                    emitted = 0
                    duration = action["points"][-1][0]

                    def capture(target):
                        nonlocal emitted
                        if target <= emitted:
                            return
                        if crop:
                            x, y, cw, ch = crop
                            block = engine.pixels(crop)[2]
                            pixels[y:y+ch, x:x+cw] = np.frombuffer(block, dtype=np.uint8).reshape(ch, cw, 3)
                        while emitted < target:
                            emit()
                            emitted += 1

                    if frame_count == 1 or duration == 0:
                        engine.apply(action)
                    else:
                        def observe(ms):
                            capture(min(frame_count, math.floor(ms*frame_count/duration+1e-7)))

                        engine.apply(action, observe, max(.1, duration/frame_count))
                    capture(frame_count)
                verify_canvas("Finished painting")
                for _ in range(tail):
                    emit()
                assert frames == cues[-1]["end_frame"]
                encoder.stdin.close()
                if encoder.wait() != 0:
                    raise RuntimeError("FFmpeg failed to encode the replay")
            except BaseException:
                encoder.kill()
                raise
        still_sha = hashlib.sha256(png((w, h, view.tobytes()))).hexdigest()
        if args.compare_still and still_sha != digest(args.compare_still):
            raise RuntimeError("the observed replay differs from the independent still render")
        stats = engine.stats()
        receipt = dict(study_sha256=digest(args.study), kernel=native_name(), canvas=[w,h],
                       strokes=stroke_count, actions=len(actions), named_flats=len(engine.brushes),
                       fps=fps, frames=frames, seconds=round(frames/fps,3), codec="H.264",
                       simulation_seconds=stats["time_seconds"], chapters=cues, full_canvas_checks=inspected,
                       png_sha256=still_sha, independent_png_verified=bool(args.compare_still),
                       raw_rgb_sha256=hashlib.sha256(view).hexdigest(), movie_sha256=digest(staged),
                       supplied=stats["supplied"], on_canvas=stats["on_paper"], balance_error=stats["balance_error"])
        os.replace(staged, args.movie)
    if args.receipt:
        atomic_write(args.receipt, (json.dumps(receipt, indent=2)+"\n").encode())
    print(f"{frames} frames, {stroke_count} strokes. {args.movie}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("movie", type=Path)
    parser.add_argument("--chapters", type=Path)
    parser.add_argument("--compare-still", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--title", default="Bristle Paint")
    parser.add_argument("--fps", type=int, default=30, choices=range(1,121), metavar="1..120")
    parser.add_argument("--threads", type=int, default=6)
    replay(parser.parse_args())
