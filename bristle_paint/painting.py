"""Render a timed bristle painting or let an agent use the brush one stroke at a time."""
import argparse
import base64
import fcntl
import gzip
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import struct
import sys
import tempfile
import uuid
import zlib
from contextlib import ExitStack, closing, contextmanager, suppress
from time import monotonic
from typing import Iterable, Iterator, TypeVar

from . import engine as runtime
from .engine import checkpoint_binary_identity, local_observation_key
from .engine import Engine, ENGINE_ID, NATIVE_ID, atomic_write, compile_native, config_of, encode, fields, light_config, native_name, number, png, reduce_view, ROOT
from .material_grid import regrid
from .measurement import paint_summary, brush_inventory, trace_csv, weigh, write_measurement
from .oil_mixture import calibration, named_pair
from .stroke_trace import select_stroke, write_trace
from .pose_clock import prepare_study
from . import finite_film
from . import journal_discovery as discovery
from .journal import (Painting, connect, export_study, head, new_database, read_history, verified_prefix,
                     revision_id, setup, setup_config, verified_events)
from . import charge_discovery
from . import gesture_discovery
from . import preview_discovery
from . import passage_help
from . import backings
from .film_view import FilmView, turned_light
from .movie import write_movie
from .texture_replay import write_replay
from . import relief_replay
from .replay_ground import MATERIALS, legacy_scan, studio_scan
from .stroke_edit import (BRUSH_STROKE_EDITORS, STROKE_EDITS, STROKE_EDIT_EXAMPLES,
                         calculate_stroke_edit, expand_stroke_path)
from .studio_setup import apply_setup
from .configuration_help import ConfigurationError, configuration_request, setup_description
from .study_help import study_description
from .study_recovery import action_rejection, study_rejection
from .setup_recovery import setup_rejection
from .restart import MIB, capture_paint_state, restore_checkpoint, restore_paint_state, save_checkpoint


def read(path):
    with Path(path).open("rb") as stream:
        # Older exports can contain plain JSON under a .gz name.
        if stream.peek(2)[:2] == b"\x1f\x8b":
            try:
                with gzip.GzipFile(fileobj=stream, mode="rb") as compressed:
                    return json.load(compressed)
            except (gzip.BadGzipFile, EOFError, zlib.error) as error:
                raise ValueError(f"invalid gzip document: {error}") from error
        return json.load(stream)


def write_study(path, text):
    data = (text + "\n").encode()
    if path.name.endswith(".gz"):
        data = gzip.compress(data, mtime=0)
    atomic_write(path, data)


Step = TypeVar("Step")


def replay_steps(steps: Iterable[Step], subject: str, end: int | None, start: int = 0) -> Iterator[Step]:
    """Report completed edits. A caller can skip counting the history by passing no total."""
    if end is None or start >= end:
        yield from steps
        return
    separator = "\r" if sys.stderr.isatty() else "\n"

    def report(done: int) -> None:
        print(f"Replaying {subject} {done}/{end}", file=sys.stderr, flush=True,
              end="\n" if done == end else separator)

    report(start)
    next_notice = monotonic() + 2
    for done, step in enumerate(steps, start + 1):
        yield step
        if done == end or (done < end and monotonic() >= next_notice):
            report(done)
            next_notice = monotonic() + 2


@contextmanager
def _render_state(document, through, *, still, progress):
    """Only a plain still can start partway through a verified journal."""
    if isinstance(document, Path):
        if still and document.is_file() and runtime.is_sqlite(document):
            with closing(Session(document, read_only=True, checkpoint_budget=AUTO_CHECKPOINT_MIB * MIB,
                                 progress=progress)) as panel:
                painting = read_history(panel.db, through)
                panel._restore(painting.ids[1:])
                yield panel.engine, painting.actions, panel.revision
            return
        document = open_painting(document, through).document
        through = None
    actions = document.get("actions", [])
    if not isinstance(actions, list):
        raise ValueError("study actions must be an array")
    stop = len(actions) if through is None else number(through, "revision", 0, len(actions), True)
    with Engine(document) as engine:
        yield engine, actions[:stop], 0


def render(document, destination, frames=None, through=None, motion=None, fps=None, film_palette=None, view_divisor=1,
           *, progress=False, speed=None, light_turn=0., window_light=False):
    movie = Path(destination).suffix.lower() == ".mp4"
    still = not (frames or motion or movie) and film_palette is None
    with _render_state(document, through, still=still, progress=progress) as (engine, actions, start):
        stop = len(actions)
        view = FilmView(engine, film_palette, actions) if film_palette is not None else None
        number(view_divisor, "view divisor", 1, 4096, True)
        native_pixels = view.pixels if view is not None else engine.pixels
        override = runtime.window_light() if window_light else None
        lamp = turned_light(override or engine.current_light(), light_turn)
        steps = replay_steps(actions[start:], "painting", stop if progress else None, start)
        if movie:
            if frames or motion:
                raise ValueError("use a PNG destination for --frames or --motion")
            if light_turn and lamp is None:
                raise ValueError("light_turn requires a painting with surface lighting")
            result = write_movie(Path(destination), engine, steps, native_pixels, fps, speed,
                                 view_divisor=view_divisor, light_turn=light_turn, light=override)
            return dict(result, revision=stop, **engine.stats())
        if speed is not None:
            raise ValueError("--speed needs an MP4 destination")

        def pixels():
            return reduce_view(native_pixels(light=lamp), view_divisor)

        fps = 24 if fps is None else fps
        timeline = []
        clock_ms = 0.0
        if motion:
            number(fps, "capture fps", 1, 240)
            motion.mkdir(parents=True, exist_ok=True)
            def record(revision, time_ms):
                name = f"{len(timeline):05d}.png"
                atomic_write(motion / name, png(pixels()))
                timeline.append(dict(file=name, revision=revision, time_ms=round(time_ms, 3)))
            record(0, 0.)
        frame = None
        if frames:
            frames.mkdir(parents=True, exist_ok=True)
            frame = png(pixels())
            atomic_write(frames/"00000.png", frame)
        for i, action in enumerate(steps, start + 1):
            # A wait or glaze after a stroke can alter its appearance.
            frame = None
            if motion and (action.get("op")=="stroke" or action.get("op")=="wait" and "leveling" in engine.config):
                def capture(ms, i=i, clock_ms=clock_ms):
                    record(i, clock_ms+ms)
                engine.apply(action,observer=capture,interval_ms=1000.0/fps)
            else:
                engine.apply(action)
            if action["op"] == "stroke":
                clock_ms += action["points"][-1][0]
                if frames:
                    frame = png(pixels())
                    atomic_write(frames/f"{i:05d}.png", frame)
            elif action["op"]=="wait":
                clock_ms += action["seconds"]*1000
                if motion and "leveling" not in engine.config and (
                        action.get("set_glaze") or engine.config.get("wet_rework", {}).get("drying_clock") == "oil"):
                    record(i, clock_ms)
            elif motion and action["op"] == "glaze":
                record(i, clock_ms)
        data = frame if frame is not None else png(pixels())
        atomic_write(destination, data)
        if motion:
            atomic_write(motion/"timeline.json",(json.dumps(timeline,indent=2)+"\n").encode())
        result = dict(image=str(Path(destination).resolve()), revision=stop,
                      strokes=sum(action["op"] == "stroke" for action in actions),
                      image_sha256=hashlib.sha256(data).hexdigest(), **engine.stats())
        if view_divisor != 1:
            result["view"] = dict(divisor=view_divisor, width=(engine.width+view_divisor-1)//view_divisor,
                                  height=(engine.height+view_divisor-1)//view_divisor)
        if view is not None:
            result["film_palette_sha256"] = view.palette_sha256
            if view.paint_unit_um is not None:
                result.update(paint_unit_um=view.paint_unit_um, film_model_sha256=finite_film.FILM_ID)
        return result


def tool_inventory(engine, name, bins, tip_profile):
    if bins is not None or tip_profile is not False:
        raise ValueError("bins and tip profiles require a brush")
    return engine.wet_tool_inventory(name)


def weigh_study(painting: Painting, inventory_brush=None, bins=None, crop=None, tip_profile=False, *, tool=None):
    with Engine(painting.document) as engine:
        for action in painting.actions:
            engine.apply(action)
        reading = (tool_inventory(engine,tool,bins,tip_profile) if tool is not None else
                   weigh(engine,crop) if inventory_brush is None else brush_inventory(engine,inventory_brush,bins,tip_profile))
        return dict(revision=painting.revision, revision_id=painting.ids[-1], **reading)


def carry_study(painting: Painting, after, at=None, source=None, receiver=None, *, routes=False, brush_store=None):
    from .carry import follow
    result = follow(painting.document, after, at, source, receiver, routes=routes, brush_store=brush_store)
    return dict(result, revision_id=painting.ids[result["revision"]], history_engine=painting.engine)


def trace_study(painting: Painting, path, at=None, crop=None, sample_ms=20):
    actions = painting.actions
    stop = select_stroke(actions, at)
    with Engine(painting.document) as engine:
        engine.rectangle(crop)
        number(sample_ms, "bristle sample interval in ms", .1, 3600000)
        for action in actions[:stop-1]:
            engine.apply(action)
        return write_trace(path, engine, actions[stop-1], stop, painting.ids[stop], crop, sample_ms)


def backing_study(painting: Painting, path, at=None, crop=None, dark=0.053, light=0.75, film_palette=None):
    pair = backings.observe(painting.document, at, crop, dark, light, film_palette)
    return backings.write(path, pair, painting.ids[pair["revision"]], dark, light)


def measure(source: Painting | dict, path, through=None, crop=None, trace_ms=None, opaque_pair=None, layers=False):
    painting = source if isinstance(source, Painting) else Painting.from_study(source)
    document = painting.document
    actions = painting.actions
    stop = painting.revision if through is None else number(through, "revision", 0, painting.revision, True)
    if trace_ms is not None:
        number(trace_ms, "contact sample interval in ms", .1, 3600000)
    pair = named_pair(opaque_pair)
    with Engine(document) as engine:
        if layers:
            engine.record_layers(crop)
        if trace_ms is not None:
            stream, rows = trace_csv("ground_map" in engine.config["canvas"])
        engine.rectangle(crop)
        for revision, action in enumerate(actions[:stop], 1):
            if (trace_ms is not None and isinstance(action, dict)
                    and action.get("op") == "stroke" and "tool" not in action):
                brush = action.get("brush", engine.default_brush)
                def record(ms, revision=revision, brush=brush):
                    rows.writerow((revision, brush, ms, *engine.contact(brush)))
                engine.apply(action, observer=record, interval_ms=trace_ms)
            else:
                engine.apply(action)
        return write_measurement(path, engine, stop, painting.ids[stop], crop,
                                 stream.getvalue() if trace_ms is not None else None, pair, layers)


# Journal roots include the writer's exact build. Group builds by the newest
# settings they could save. A new build belongs here before release, even if
# the only change was to a checkpoint or a comment in the bindings.
PRE_CURING_PLANE_ENGINE = "0d79e02d6a45e01e00e5f464d26926dcbf7b2c7f36219d1b2a04d3c47f670acb"
PRE_MOP_ENGINE = "61255441a3142f3b058df302423e90a5ffc69c98af65ed7b3e1c6cd9b651028d"
PRE_GLAZE_LIGHT_ENGINE = "a8c09a80de929b9d7199e9f61b337d6ddb12dee94af780ae83b85d3458ae60ff"
PRE_METERED_ROUND_ENGINE = "5a80d09642754e1bc44e591416c37fc858d3c33035004fc1f234313473bc504d"
PRE_RENDER_ROWS_ENGINE = "7e8ede5e2d099d811aabc3964a46967293ceee1ef35309c6cd891b1df0f3cb8b"
PRE_OPTICAL_MODULE_ENGINE = "35f46c57bb2b67df0a77d0f31114bf838d8c75468087eaf0652587428fffca12"
PRE_DEFAULT_FINISH_ENGINE = "05efbcd8cb5d4337fc7b3fbcd672d44138f340f59e1ca94c17d2a3345af86d4d"
PRE_CAST_SHADOW_ENGINE = "8c0a5eaea96566a9ff67cf5eb124c9750797faa19960d6da82a7efb93659afd9"
PRE_SETTLING_FLAT_ENGINE = "5496cc52b92a39d6fa999e3890e80df81bc3f516c220909109d3d85c4a3b7ed6"
PRE_PAD_ALLOCATION_ENGINE = "5eab7e9542fcae8c8134b83ac4b8156fcc1b7213a0be96ffe249c1fe614bafd2"
BLADE_PROFILE_ENGINE = "e9a6e830bfeb968b991b04809c7631c6c1e77ff7fd029abce8ee8b327b88ef2d"
PRE_TOOL_PROFILE_ENGINE = "f97fa41deef850459615d1ddc81b4a05c9edde37d1d62b2243bc941e71b90f1e"
OIL_HEAD_ENGINE = "eccea26129979e3cc881d3b767b6670d299483ad65d2a3c6a31b836782f2a32b"
COAT_EXTINCTION_ENGINE = "28e24c0514c7b84721c2e193e9bc240f9c57836ce03640a61ee80c90f40d5062"

(_EARLY, _COAT, _BRAYER, _HEADS, _TINT, _FILM, _SHADOW, _FINISH,
 _ROUND, _MOP, _PALETTE, _DETAIL, _SURFACE, _OIL, _SLIDE, _FINITE, _SHEEN, _BEVEL, _WINDOW) = range(19)
_SAVED_SETUP = {
    "62741078cfa0b77d6054c9342dc834542f5816202675cf5a438b38687299e98a": _WINDOW,
    "1071cff784fd157aed836c6ad1c343d4b9372419cb28a6eb5e1c3a31e26ffee0": _BEVEL,
    "1e8b567af08a9a8b43373364063753534683e63f8545290520370e23dd5d8c6e": _BEVEL,
    "ed50a258f3a2ff6e579aa3fed56813df1214a9e1aa5e61ff6376f6f8c0031b65": _BEVEL,
    "f91c7cd5c54b207fe8d35921777e2e76d7ecf8450eb1d7a730eab7b7ff05bcf7": _BEVEL,
    "542ab75f99cb24eac164a60f34fdfbf7efec7e6fb87864afb9e5158464d5bc6a": _BEVEL,
    "b7dbe5632e854e2ee41641fd230baf596bd0384be886a2e4130241c4f2e9c3dc": _BEVEL,
    "e09575008f7b84d3d7b41075d29c2bada86b9c602f9bf7ae41132d426213918d": _BEVEL,
    "33e4729bf7d0545fd1c92cd50ece5eb57345f7976e1e4116c4d571067e8a5d77": _BEVEL,
    "7ef287d6787f9686f6ed8dd4ee0a9698e2906d2eef3f5e38aa436bf10105d53f": _BEVEL,
    "29d4eaa88eb1d2a69d9878c7203e543ee495014e1718a52064d77df1e36f5aa7": _BEVEL,
    "d73ec8a5c8431408509571e4be0c41881821a51fc8b238e58ce5d23ac9186fd4": _BEVEL,
    "6b9061d460b64f406b8f652b296027b8b996c31c559b5a32ebb63c8a1cc6814f": _BEVEL,
    "20e39197f0f2208e6397c741f90f145822aeb4c464f4dfdcab1e099ffa04b83e": _BEVEL,
    "8449bf0247319a3fb356f04f0d0b9e329b5a9c9d6591c10705a646adf3857268": _BEVEL,
    "aa41738f34e4971b88cce1753cdb1a3740fd409d8d08df314b4707c0f31c0409": _BEVEL,
    "7c85a4a2e3d5524b930f0977a45454987c6396c7e9685eed3d978236fc97aab1": _BEVEL,
    "a65adf0649ad9d3622e682d3a1bb08a88997299e8c06df39c853bf851c8d5d7a": _BEVEL,
    "64c37aaf578afd7a78c19aed4fef449daed754cee64a3f8ed9d91d17b9f1f840": _BEVEL,
    "1b5197cafe72a501bca70e6fca77063fe0abe8c536d194b227d617b2805e07c3": _BEVEL,
    "36a0323c42883732f5229685a28d41fc5dc5380f9f3db21a901b8ad685851d27": _BEVEL,
    "1e27c1b1e65bef0d6ea9a7245f12a3284dbb730b27d18c6165a9c69afaf01793": _BEVEL,
    "0fdc1dd9823ca8fb82f031386d222e0735cbf6b8f1a1dd69139495c7e59f64bd": _BEVEL,
    "04d66bea209959b0668086b1382db133c7358b23a2bac4896e02d14ef1292691": _BEVEL,
    "2d03d857ba65d92d0eea384a44398ce0d2e73e923a16aaacc93535de9e4b9804": _BEVEL,
    "5034b8d5e628aed185beea8abc6cd722d1470699e6cb505a943c7c54ee53c909": _BEVEL,
    "ae3d339a6524514182ef8669ab87d2b30d42c7cbe00430e39a74b3b3f2b9a5b8": _BEVEL,
    "734b4efcb138e73d204dd65eb83dfc1472c2c1d25714171db24842c2961d6f63": _BEVEL,
    "6a563232f16b4778ff37139e4908623672b745a4a38bff85950fc695eea825dc": _SHEEN,
    "105d301322d71af2d8ce6ea41bf50b733caa3d3cbd98b33091c1f3736a186e45": _SHEEN,
    "44005f6435c9e67ff890f3aea8109981afab1885163af7f0d49f09218fb47093": _FINITE,
    "8f3a163e224a4fcba0d745d73858aa38776b56248b0d8623f2dcb8535c2fe440": _SLIDE,
    "fb51ee61a86a7680285427e19ce7e584de248cc36e198a3a9829aebe2ce5f277": _OIL,
    "7aa13e0db8daf859a2da350fab0e5085c5bf081cbd4741a5b1f6b263990ffb4b": _SURFACE,
    "2ed1a4311f3c875059ec46c0dce6ae610369cf9537a93f7843bef8b8f51910ca": _DETAIL,
    "b5bf27b64d7c9d7a005c2573463507769682f58ebbe5f2cdb65d079042cbbfbc": _DETAIL,
    "8b731a52940cbb7fecd205d0c3338fab1fb55a9c44325e51486705984da83316": _DETAIL,
    "30fe42f28db719807ad942d6e2db412ff6bd9c5240d2a89feb9db7d312087562": _DETAIL,
    "ece3fe10fa6b54f8beff3187c2c960ca561573fdd949685a6acde28cb77b934c": _DETAIL,
    "a6721a16e3f568f51aa28ed1fde0956d33b508df7d5698f71d39ac66e229c378": _DETAIL,
    "f0a127a34f419227b190cddeed2a4da79a16bf037e22a1d1ead991bef3a2798c": _PALETTE,
    "044daa7c383285bea61d0bd58929e3a4ccf7184e9079d790f8e290d9b977c13b": _PALETTE,
    "903586f7d85859bf34df931a80928fb5e722d79d25f7711afabb4621569c7ff3": _PALETTE,
    "f2799ea38b36929fba61d4823d1a342efb07a7b30393d38bf09dba5d1e59e320": _MOP,  # subpixel sponge contact
    "75275516f22d4c6afe914c98f4a271a2227b70fc8a14a546b51114bdeae74eae": _MOP,  # curing plane
    PRE_CURING_PLANE_ENGINE: _MOP,
    PRE_MOP_ENGINE: _ROUND,
    "49ceef2bdc069a4fac05aef031750789b9c8f3b2c181bc8fedcb35f28cd77612": _ROUND,
    "737dd915b50b9303a1d3dd1d1c2d249059d532d649c9ade812ab4105c3042bc8": _ROUND,
    PRE_GLAZE_LIGHT_ENGINE: _ROUND,
    PRE_METERED_ROUND_ENGINE: _FINISH,
    "1f66f29152447878404f74abad4d123985a649de5d82746dd061ef216fe1ef80": _FINISH,
    PRE_RENDER_ROWS_ENGINE: _FINISH,
    PRE_OPTICAL_MODULE_ENGINE: _FINISH,
    "5765f3d55e27c7d2b18ec168d848f58c949c44718f0ec606ae767b9b640e267c": _FINISH,
    "26aaf3b3b56bdf1c9c96a7e6ea18b1ade39bebcf74d4ec2b5f528dc1743d88e8": _FINISH,
    PRE_DEFAULT_FINISH_ENGINE: _SHADOW,
    PRE_CAST_SHADOW_ENGINE: _FILM,
    PRE_SETTLING_FLAT_ENGINE: _TINT,
    OIL_HEAD_ENGINE: _HEADS,
    "8933e63873ab6f704a03e5cc532c87c9fce988d81910a19689d6ab0d2cbe1244": _BRAYER,  # before named brush heads
    COAT_EXTINCTION_ENGINE: _COAT,  # d752085
    "416a3691c63cc09bcf44b62d17f5706b75581cab9567143d780436a662c173c0": _EARLY,
    PRE_TOOL_PROFILE_ENGINE: _EARLY,
    BLADE_PROFILE_ENGINE: _EARLY,
    PRE_PAD_ALLOCATION_ENGINE: _EARLY,
    "569ec3b5203ae2dd263751262db931f622b614a3489910b20fa2a4619242115e": _EARLY,  # RGB density coating
    "e5d8f13cbde7e627be93761e67b9f3cbdafab1c4dea420177f75c0ec11455bf9": _EARLY,  # metered studio flat
    "1a2ce3e5f8300e70a024e3d6fac79b462ac06076c858a4fc35c4f505fb866585": _EARLY,  # independent receding tips
    "277fc1f111aaf09ee2b00f0b84df6ace2f51cc75f8f5f897fc28232a16e8ad70": _EARLY,  # last coated-contact starter
    "f22973417e349783244c2291c12b7d24a641df8af094d07c540ce8068a6abf34": _EARLY,  # a716e4d
    "77ee2b14f25f3006222b2a987f095f9aad46e097e5a3807d2699b495a9c622e8": _EARLY,  # 67da6e8
    "e15c1e728805ec99a3a602ffa0a4b44265eb33f04931dc4fbb0694a82fc99528": _EARLY,  # 42904b1
    "7d68293892a5c7a34cc6c2536d430daa0fd143a008854dda4edc3afad925809c": _EARLY,  # 299662a
    "b77d07d3aa46cb07aedd70d0e763716d041e8271aac16678497e6f5a949a9b6f": _EARLY,  # 1e09027
    "3058905bd79dcc69ed615b85c2adf7b6f0e9d6afad143fea80663baacdd5b652": _EARLY,  # 6629e56
    "ae6b50389f911ab36bfbb6eaa42ebb049951adef75f9a181f74716643df627d8": _EARLY,  # b665839
    "84444ff2ca73624488446a6a87d5295e389d2ddbb11545acfefb898925d6af5b": _EARLY,  # 153ca3c
    "9c1dc08383febbb4ba0734b92c0992c8185b52dbeaa980a820c7f1bdcc32143f": _EARLY,  # 7a98f47
    "d05228992f613f51ce4d263acd50613cede5545989abcf4d97e9fc25f2a1ce8d": _EARLY,  # d8686f4
    "9ca044e8cdfdf3f754a8e46acd8a8c555088b66ec51fac6d49135e03ef9cc609": _EARLY,  # 3401af7
    "850d769bde39d1023cfeb049c1af25600da453d3ce0d5b083a9b2fe6d723149d": _EARLY,  # e0a9c84
    "47d5efc6ddee7ef6199e00aa06c5977064dd72b290462141e8c716aa5c48c823": _EARLY,  # 9932012
    "ebb770753126c4781eb0466c121ba50197bccb0c4741b1a3f7f94b326418bcf9": _EARLY,  # 103c61a
    "aa898018d563815bc4d084e8f1cf8d1ebec9da2d745bfc65a61ba46fda8e2a90": _EARLY,  # 1bc74b1
    "6d4998e97d662fba1465990e799c4cdf04100a06f23f2dda455f0c7bd0a3c35b": _EARLY,  # 4eb9aa2
    "e716097bddd286c9898748f0ab8ab9c142ca5d63f6f526c72836179b688315f2": _EARLY,  # 22cf148
    "26c9da4eeb3eef0eacfe4acc500aa06ddf8557027df26dcef1066bc7263cf4b0": _EARLY,
    "4f7fbfa07b3878cdf9b75fc39ea3f086ebe59e13ac472c37f71f33e22ff3581c": _EARLY,
    "82235d80319d1cc2fb0195d1e92822943a7719b451bc0facc5431e944d2fad43": _EARLY,
    "50f2b07a4390223e18b943ae2d218f85b60ddeba5a4bdb5c26c44265405ba8ba": _EARLY,
    "7ebf31bd6a5979c96b56ee9cf5910ffd61cd4403c4e3417fa00bfb2dfbb7c404": _EARLY,
    "f752a30345603654c770d976c4ce64a389759133e619c646fb049484808920b0": _EARLY,
    "88497655b211c1844165377788a836762eed52d9e6b0610994a35071584485da": _EARLY,
    "b1882faa7b4ef1836ed1efba20215fb7c6b5a602d607ce9124846ceaaf4b5cdf": _EARLY,
    "2a443b3898c66ec06e3ffa9eb14df8649973469c7c8c23ac20c09e1c30569605": _EARLY,
    "adc4bbab99f04b9dbe838863cf1905c3b49cb6984f004f7112052625de9e17fc": _EARLY,
    "c5053d9d6ca79fdf0f70e089341a3fda9564191216f51085ce868fa43b32fc98": _EARLY,
    "4cf77835f7ee1946325ceba50afe1ef7940871d3f989b52102709cb4932100c5": _EARLY,
    "c5e253ae158a617c301fffcf9f42c46bc9dd878cacfc758e1541de0f13753456": _EARLY,
    "d48d45593b847027d4b908e5a0cdef890a3fe6cfe3dd53a5331cf519e837b09a": _EARLY,
    "23e7053bfd004f519d9b3eb5c40e20be17afc347d60df05540980b59dc6e1d4a": _EARLY,
    "87b3403abd3c13e978d85586b44257493666743fc7c915cec07acb38700c18a4": _EARLY,
    "dddb859b82f05b68d5b52a4a89374c18164ca15c169c3222815a4c21c68d617c": _EARLY,
    "808fd3b3707d54b5f0387a3b63dd466ba057ef182765104675986eb02f49e12b": _EARLY,
    "d2c9f70ccd18779984be4953562d641d912da51ab502ef81e8bafacbe9818d0b": _EARLY,
    "cbf4f0416b3b62ec4861642fefa240aa0931f1bb589edf91b16e7a5757195376": _EARLY,
    "f7b8392b64c0f24ff9634c7e0a0f6830b537c164ced146d57a111d067c585cfd": _EARLY,
    "4d09d94b3c6cff0bb8c190d91672605f5f42cd03cf111e192dbd8ffb556af3c1": _EARLY,
    "20421a1f7cb2bec18b037b530feb8c25e5a7c22a3ed70f3ceabe827ea8d3c255": _EARLY,
    "7a6fab0f130c432b5d22c5bc45e3d64af7c9f33c21d98faf7d825ee594286d9e": _EARLY,
    "c7766b97e636a0ff52c819fb6be9dead3a4d00362c084ad38708831cd20860d9": _EARLY,
    "43c9cfbf1dfe64cd2458729905e241ebbeddb9d61730ccfb7e2a63b94fadbeb9": _EARLY,
    "d1d8e232ea6c89663e91e109769de397239f677e17d0368d211609e60d4cdc7e": _EARLY,
    "50106ccacf9cf44341e1c976d797bc230a423aba7ce3c5e83fd908e84fce97c4": _EARLY,
    "863fe67f479550d69f127a0ebdd24e2f4195a5c2b11661118bde7d1ba05b119a": _EARLY,
    "cd76f95b5cfc3786bb02108cc7810ade3b1f9194e75a69943d07f3033fe047d2": _EARLY,
    "e0d6bfc09b4c6127d1dac9f46e9b97b67d55b242dc34a26c972c1c600df22a1d": _EARLY,
    "11eaad93bb9859da313e52a64b09996735eec612cfc062ecfe9071b140293256": _EARLY,
    "6fcfc30be082e9dbe85e3b6612dfbf50eae4fe5161e24b2bff38e0403099db4a": _EARLY,
    "45a924c47c7b1f8040745742ebd5623b06ff5ebdac39e1163f6dfa5e9e69a5a6": _EARLY,
    "4d148523de1227b19ad12348389ea8f1fa08069834b97ab2e736dde68e267586": _EARLY,
}


def validate_saved_setup(config: dict, saved_engine: str) -> None:
    if saved_engine == ENGINE_ID:
        return
    version = _SAVED_SETUP.get(saved_engine)
    if version is None:
        raise ValueError(f"session belongs to another kernel build {saved_engine!r}. "
                         "Use that build for exact replay. Export preserves the gestures. "
                         "This build may lack some tools and the image may change.")

    def require(first: int, setting: str, used: bool) -> None:
        if used and version < first:
            raise ValueError(f"session configuration uses {setting} unavailable in its saved kernel")

    heads = config.get("brush_heads", {}).values()
    canvas = config["canvas"]
    light = canvas.get("light", {})
    tools = config.get("tools", {}).values()
    require(_SURFACE, "surface pickup", config.get("wet_rework", {}).get("pickup_layers") == "surface")
    require(_OIL, "oil drying", config.get("wet_rework", {}).get("drying_clock") == "oil")
    require(_SLIDE, "sliding_film", config.get("wet_exchange") == "sliding_film")
    require(_FINITE, "finite-oil-v1", config.get("coat_extinction") == "finite-oil-v1")
    require(_SHEEN, "oil-relief-v2", light.get("model") == runtime.OIL_SHEEN_MODEL)
    require(_WINDOW, "oil-relief-v3", light.get("model") == runtime.OIL_WINDOW_MODEL)
    require(_BEVEL, "oil-flat-v4", "oil-flat-v4" in heads)
    require(_DETAIL, "round-v3", "round-v3" in heads)
    require(_PALETTE, "palette", "palette" in config)
    require(_MOP, "mop-v1", "mop-v1" in heads)
    require(_ROUND, "round-v2", "round-v2" in heads)
    require(_FINISH, "unmapped lighting", "light" in canvas and "ground_map" not in canvas)
    require(_FINISH, "ground_gain", "ground_gain" in light)
    require(_SHADOW, "cast_shadow", "cast_shadow" in light)
    require(_FILM, "oil_film_response", "oil_film_response" in config)
    require(_FILM, "oil-flat-v3", "oil-flat-v3" in heads)
    require(_TINT, "brush_tint", "brush_tint" in config)
    require(_HEADS, "brush_heads", "brush_heads" in config)
    require(_HEADS, "brush_blend", "brush_blend" in config)
    require(_HEADS, "a surface light model", bool(light.get("model")))
    require(_BRAYER, "a brayer", any(spec["kind"] == "brayer" for spec in tools))
    require(_COAT, "coat_extinction", "coat_extinction" in config)

    # Three early builds had narrower tool sets.
    if saved_engine == PRE_PAD_ALLOCATION_ENGINE:
        if any("pickup_allocation" in spec for spec in tools):
            raise ValueError("session configuration uses pad pickup unavailable in its saved kernel")
    if saved_engine in (PRE_TOOL_PROFILE_ENGINE, BLADE_PROFILE_ENGINE):
        later = {"pattern_seed", "pickup_allocation"}
        if saved_engine == PRE_TOOL_PROFILE_ENGINE:
            later.update(("profile", "profile_version", "profile_flex_um"))
        if "brush_profiles" in config or any(
            spec["kind"] not in ("knife", "pad") or not later.isdisjoint(spec) for spec in tools
        ):
            raise ValueError("session configuration uses tools unavailable in its saved kernel")


def load_meta(db):
    row = db.execute("SELECT * FROM meta").fetchone()
    config = json.loads(row["config"])
    validate_saved_setup(config, row["engine"])
    return config, row["engine"]


TOOL_MAP_GUIDE = Path(discovery.PROGRAM[-1]).name
MAX_PREVIEW_VARIANTS = 4
MAX_PREVIEW_COMPARISON_PIXELS = 4096 ** 2
PREVIEW_DIVIDER_WIDTH = 2
PREVIEW_DIVIDER = b"\x40\x40\x40" * PREVIEW_DIVIDER_WIDTH


def painting_operations(config):
    # Retain the original ordered, setup-dependent list for existing clients.
    names = ["context", *discovery.EDIT_OPS, "inventory", "observe", "measure", "preview-stroke", "keep-preview"]
    if "charge_calibration" in config:
        names.append("weigh")
    if passage_help.supports_relief(config["canvas"]):
        names.append("capture-relief")
    return names + list(STROKE_EDIT_EXAMPLES)


def example_stroke(canvas):
    w, h = canvas["width"], canvas["height"]
    return dict(op="stroke", points=[[0, w*.25, h*.5, .6, 80], [200, w*.5, h*.5, .6, 90],
                                     [280, w*.75, h*.5, 0, 105]])


def example_brush_path(canvas):
    w, h = canvas["width"], canvas["height"]
    return dict(op="stroke", path=dict(smooth=[[w*.2, h*.63], [w*.36, h*.46], [w*.6, h*.38], [w*.8, h*.46]],
                                       duration_ms=350, timing=[[0, 0], [.2, .3], [.75, .72], [1, 1]],
                                       pressure=[[0, 0], [.18, .6], [.7, .48], [1, 0]]))


def brayer_example(operation, name, config):
    spec, canvas = config["tools"][name], config["canvas"]
    if operation == "load":
        return dict(example=dict(op="load", color=charge_discovery.example_color(config), amount=.8, tool=name, id="brayer-load-1",
                                 sectors=[0, spec["rolling"]["sectors"]]),
                    controls="A sector span includes the first index and excludes the end. Omit sectors for the "
                             "whole cylinder. Amount is a fraction of each selected bin's capacity. Replace clears "
                             "those bins before loading. Topup keeps their existing paint.")
    if operation == "stroke":
        w, h = canvas["width"], canvas["height"]
        row = h // 2
        return dict(example=dict(op="stroke", tool=name, id="brayer-stroke-1",
                                 points=[[0, w*.2, row, .65, 90], [300, w*.8, row, .65, 90]]),
                    path_example=dict(op="stroke", tool=name, id="brayer-path-1",
                                      path=dict(polyline=[[w*.2, row], [w*.8, row]], duration_ms=300,
                                                pressure=.65, ferrule_deg=90)),
                    controls=gesture_discovery.BRAYER_MOTION)
    if operation == "wipe":
        return dict(example=dict(op="wipe", tool=name, id="brayer-wipe-1", fraction=.5),
                    controls="Wipe that fraction from every sector. The cylinder keeps its phase.")
    return dict(example=dict(op="inventory", tool=name),
                returns="Total retained paint, tagged paint, capacity and phase in native pixels along the circumference.")


def proposed_stroke(config, selector):
    """A bare gesture in this journal's coordinates, suitable for an editor or trial."""
    if "tool" in selector:
        name = selector["tool"]
        spec = config["tools"][name]
        if spec["kind"] == "brayer":
            stroke = brayer_example("stroke", name, config)["example"]
            del stroke["id"]
            return stroke
    return dict(example_stroke(config["canvas"]), **selector)


def painting_request(operation, config):
    """The original example fields, generated only for the requested operation."""
    canvas = config["canvas"]
    if operation == "context":
        return dict(example=dict(op="context"),
                    returns="Canvas, brush sizes and recent edits. Set action_revision for one exact action.")
    if operation == "load":
        tone = "parts by weight" if "palette" in config else "a #rrggbb color"
        card = dict(example=dict(op="load", color=charge_discovery.example_color(config), amount=.8, id="load-1"),
                    controls=f"Use {tone} and an amount from 0 to 1. The default replaces paint in the "
                             "selected ferrule range (0 to 1). Use mode topup to add to the retained color, "
                             "or stroke again with the same brush to carry its remaining paint.",
                    optional_brush_fields=dict(range=[.7, 1], feather=.1, tip_fraction=1, coat_fraction=.2))
        if "ground_map" in canvas or "charge_calibration" in config:
            card["volume_dose"] = "Set volume_mm3 for a single brush dose in cubic millimetres. Read inventory.total.volume_mm3 after a pull."
        if "charge_calibration" in config:
            card["calibrated_dose"] = "A brush can take mass_mg in place of amount."
        return card
    if operation == "stroke":
        return dict(path_example=dict(example_brush_path(canvas), id="curve-1"),
                    example=dict(example_stroke(canvas), id="stroke-1"),
                    pose=["time_ms", "x_px", "y_px", "pressure", "ferrule_degrees", "optional_lean"],
                    pressure_range=[0, 1], lean_range=[-1, 1],
                    path_controls="Start with path_example for a moving brush. Put smooth waypoints along the form "
                                  "from landing to lift. Use cubic for four Bézier "
                                  "controls or polyline for intentional corners. Give the path duration_ms and constant "
                                  "pressure or [travel fraction, pressure] knots. Use timing to slow a turn or quicken a pull. "
                                  "The ferrule follows broadside. Set ferrule_deg for a fixed angle, or ferrule_offset_deg "
                                  "and lean to change the contact. The journal saves timed points.",
                    controls="Time starts at 0 and increases. Pixels run right and down. Zero pressure lifts "
                             "the brush. At 0 degrees the ferrule spans left to right. Positive lean bears "
                             "on the edge at ferrule range 1.")
    if operation == "wipe":
        return dict(example=dict(op="wipe", id="wipe-1", fraction=.5),
                    controls="Remove a fraction from 0 to 1 of the paint held on the implement.")
    if operation == "wait":
        return dict(controls="Advance the painting's drying clock in seconds.")
    if operation == "inventory":
        return dict(example=dict(op="inventory"), returns="Retained paint. Pass brush or tool to inspect another implement.")
    if operation in STROKE_EDIT_EXAMPLES:
        return dict(example=dict(op=operation, stroke=example_stroke(canvas), **STROKE_EDIT_EXAMPLES[operation]),
                    returns="The edited stroke, ready to preview or paint.")
    return {}


def operation_detail(operation, config, selector):
    if not isinstance(operation, str) or operation not in discovery.OPERATIONS:
        raise discovery.DiscoveryError(f"choose a painting operation from {', '.join(discovery.OPERATIONS)}",
                                       "unknown_operation", "operation")
    card = dict(operation=operation, **discovery.operation_summary(operation), **painting_request(operation, config))
    if selector:
        family = (config["tools"][selector["tool"]]["kind"] if "tool" in selector
                  else discovery.brush_family(config, selector["brush"]))
        if operation not in discovery.implement_operations(family, BRUSH_STROKE_EDITORS):
            if family == "pad" and operation == "load":
                raise discovery.DiscoveryError("a wiping pad acquires its load from the canvas", "unsupported_implement", "tool",
                                               discovery.lookup(operation="stroke", **selector))
            raise discovery.DiscoveryError(f"{operation} does not select a {family}", "unsupported_implement", "operation",
                                           discovery.lookup(**selector))
        card.update(selector, family=family)
        if "brush" in selector and selector["brush"] in config.get("brush_heads", {}):
            card["head"] = config["brush_heads"][selector["brush"]]
            if operation == "stroke":
                card["controls"] = discovery.MARKS[family]
        if operation in ("load", "stroke", "wipe", "inventory"):
            if family == "brayer":
                name = selector["tool"]
                card.update(brayer_example(operation, name, config))
            card["example"].update(selector)
            if "path_example" in card:
                card["path_example"].update(selector)
            if operation == "stroke" and "tool" in selector:
                card["controls"] = discovery.MARKS[family] + " " + (
                    gesture_discovery.BRAYER_MOTION if family == "brayer" else gesture_discovery.TOOL_LEAN[family])
                if family == "brayer":
                    card["lean_range"] = [0, 0]
                    card["path_controls"] = "Use a path that expands to valid axle poses. " + card["controls"]
            if "tool" in selector and operation == "load" and family != "brayer":
                card["controls"] = "Choose a color, a fractional amount, optional tracer and replace or topup mode."
            if "tool" in selector:
                for key in ("optional_brush_fields", "volume_dose", "calibrated_dose"):
                    card.pop(key, None)
        elif operation in STROKE_EDITS:
            card["example"]["stroke"] = proposed_stroke(config, selector)
    elif operation in ("load", "stroke", "wipe", "inventory"):
        for name, spec in config.get("tools", {}).items():
            if spec["kind"] == "brayer":
                card.setdefault("brayers", {})[name] = brayer_example(operation, name, config)
    if operation == "stroke":
        card.update(gesture_discovery.stroke_detail(config, selector))
        if "tool" not in selector:
            brush = selector.get("brush", discovery.default_brush(config))
            blend = config.get("brush_blend", {}).get(brush)
            if blend is not None:
                card["blend"] = blend
                card["controls"] = charge_discovery.BLEND_MARK + " " + charge_discovery.BLEND_CHARGE
            tint = config.get("brush_tint", {}).get(brush)
            if tint is not None:
                card["tint"] = tint
                card["controls"] = " ".join((card["controls"], charge_discovery.TINT_MARK, charge_discovery.TINT_CHARGE))
    elif operation in STROKE_EDITS:
        required, optional = BRUSH_STROKE_EDITORS[operation][1:] if operation != "resample" else ((), ("hz",))
        card.update(gesture_discovery.edit_detail(operation, config, selector, required, optional))
        if operation == "move-stroke":
            brush = selector.get("brush", discovery.default_brush(config))
            card["example"]["by_widths"] = [0, min(.5, .25 * config["canvas"]["height"] / config["brushes"][brush])]
    elif operation == "inventory":
        card.update(discovery.inventory_detail(config, selector))
    elif operation in ("load", "wipe"):
        card.update(charge_discovery.charge_detail(operation, config, selector))
    elif operation == "preview-stroke":
        stroke = (proposed_stroke(config, selector) if "tool" in selector
                  else dict(example_brush_path(config["canvas"]), **selector))
        card.update(preview_discovery.preview_detail(config, selector, stroke,
                                                     MAX_PREVIEW_VARIANTS, MAX_PREVIEW_COMPARISON_PIXELS,
                                                     PREVIEW_DIVIDER_WIDTH))
    elif operation == "keep-preview":
        card.update(preview_discovery.keep_detail())
    else:
        card.update(discovery.session_detail(operation, config))
    card.update(passage_help.reading_detail(operation, config, selector))
    return card


def physical_panel(canvas):
    mm = canvas["ground_map"]["mm_per_unit"] / canvas.get("pixels_per_unit", 1)
    return dict(cell_pitch_um=1000 * mm, canvas_mm=[canvas["width"] * mm, canvas["height"] * mm])


def capabilities(config=None, history_engine=None, *, operation=None, brush=None, tool=None, configuration=None, field=None):
    """Describe released choices and, optionally, a journal's fixed setup."""
    if configuration is not None:
        if any(value is not None for value in (operation, brush, tool)):
            raise ConfigurationError("Choose a configuration separately from a painting operation", "configuration",
                                     configuration_request("setup"), "incompatible_selectors")
        if configuration == "study":
            return study_description(config, history_engine, field)
        if configuration != "setup":
            raise ConfigurationError("Choose configuration setup for a blank kit or study for a portable painting", "configuration",
                                     configuration_request("setup"), "unknown_configuration")
        return setup_description(studio_document(None), field)
    if field is not None:
        raise ConfigurationError("Choose a configuration to describe a field", "field",
                                 configuration_request("setup"), "missing_configuration")
    setup = config
    if setup is None:
        setup = studio_document(None)
    if brush is not None and tool is not None:
        raise discovery.DiscoveryError("choose either a brush or a tool", "conflicting_selectors", "tool")
    selector = {}
    if brush is not None:
        if not isinstance(brush, str) or brush not in setup["brushes"]:
            raise discovery.DiscoveryError("unknown brush", "unknown_brush", "brush")
        selector = dict(brush=brush)
    if tool is not None:
        if not isinstance(tool, str) or tool not in setup.get("tools", {}):
            raise discovery.DiscoveryError("unknown wet tool", "unknown_tool", "tool")
        selector = dict(tool=tool)
    if operation is not None:
        return operation_detail(operation, setup, selector)
    if selector:
        return charge_discovery.implement_card(setup, selector, BRUSH_STROKE_EDITORS)
    saved = None
    if config is not None:
        canvas = config["canvas"]
        profiles = config.get("brush_profiles", {})
        brushes = {name: dict(width=width, profile=profiles.get(name))
                   for name, width in config["brushes"].items()}
        for attr, key in (("head", "brush_heads"), ("blend", "brush_blend"), ("tint", "brush_tint")):
            for name, value in config.get(key, {}).items():
                brushes[name][attr] = value
        saved = dict(
            engine=history_engine,
            format=config["format"],
            default_brush=discovery.default_brush(config),
            canvas_px=[canvas["width"], canvas["height"]],
            brushes=brushes,
            tools=config.get("tools", {}),
            calibrated_charge="charge_calibration" in config,
        )
        for key in ("palette", "oil_film_response", "coat_extinction"):
            if key in config:
                saved[key] = config[key]
        if "ground_map" in canvas:
            saved.update(physical_panel(canvas))
    return dict(
        guide=TOOL_MAP_GUIDE,
        saved_journal=saved,
        painting_operations=painting_operations(setup),
        directory=discovery.directory(),
        implements=charge_discovery.implements(setup),
        command_help=discovery.COMMAND_HELP,
        describe=dict(op="capabilities", operation="stroke"),
        edits="Give each direct edit its own id. Use brush or tool to name an implement, or omit both for the journal's default brush.",
        revision_commands={"single_stroke": "revise-stroke", "stroke_group": "revise-strokes"},
        fresh_study=dict(
            format=runtime.FORMAT,
            implement_families=charge_discovery.fresh_implement_families(),
            studio_setup=dict(command="serve work/painting.sqlite --setup FILE", units="native canvas pixels",
                              describe=configuration_request("setup"),
                              describe_command=discovery.lookup_command(configuration_request("setup")),
                              example_purpose="Illustrates setup fields. Choose the canvas, ground and implements for the intended painting.",
                              native_scale="20 px per millimetre on the starter cotton. A 420 × 300 panel is 21 × 15 mm.",
                              brush_width_px=[4 * runtime.MIN_BRUSH_WIDTH_UNITS, 1024],
                              wet_tool_width_and_depth_px=[4, 1024],
                              wet_tool_width_and_depth_kinds=["knife", "pad", "sponge"],
                              example={"canvas":{"width":420, "height":300, "paper":"#384542"},
                                       "brushes":{"flat":60, "detail":2.5}},
                              optional=["brush_profiles", "brush_heads", "brush_blend", "brush_tint", "tools", "oil_film_response"]),
            brush_profiles=sorted(runtime.BRUSH_PROFILES),
            brush_heads=list(runtime.BRUSH_HEADS),
            oil_film_response=configuration_request("setup", "oil_film_response"),
            brush_blend=configuration_request("setup", "brush_blend"),
            brush_tint=configuration_request("setup", "brush_tint"),
            tool_kinds=list(runtime.WET_TOOL_KINDS),
            brayer=dict(condition="Configure explicitly on a mapped ground without resting leveling.",
                        example={"kind":"brayer", "width":40, "capacity":240,
                                 "rolling":{"version":1, "radius_px":10.185916357881302,
                                            "sectors":64, "compliance_um":100}}),
            knife_profiles=sorted(runtime.KNIFE_PROFILES),
            describe=configuration_request("study"),
            study_schema="bristle_paint/engine.py#config_of",
            action_schema="bristle_paint/engine.py#Engine.apply",
            wet_tool_action_schema="bristle_paint/engine.py#Engine.apply_wet_tool",
            session_request_schema="bristle_paint/painting.py#Session.handle",
            stroke_preview="preview-stroke",
            stroke_preview_options=dict(max_variants=MAX_PREVIEW_VARIANTS, overlay=True),
            brush_pressure_displacement="pressure_displacement",
        ),
    )


def open_painting(source: Path, through: int | None = None, *, require_journal: bool = False) -> Painting:
    """A portable study and its journal are two ways to open the same painting."""
    if not source.is_file():
        raise ValueError("replay source does not exist")
    if not require_journal and not runtime.is_sqlite(source):
        return Painting.from_study(read(source), through)
    with closing(connect(source, read_only=True)) as db:
        painting = read_history(db, through)
    validate_saved_setup(painting.document, painting.engine)
    return painting


def replay_texture(source, output, from_journal, after, at, crop, interval, light):
    if output.exists():
        raise FileExistsError(f"destination already exists: {output}")
    painting = open_painting(source, at, require_journal=from_journal)
    return write_replay(painting.document, output, crop, interval, light, after, painting.passage(after))


AUTO_CHECKPOINT_MIB = 512
AUTO_CHECKPOINT_SECONDS = 10.


def capture_relief(source, output, after, through, crop, interval, *, require_journal=False, **options):
    """Only restore the prefix before the first pose that needs to be observed."""
    with ExitStack() as stack:
        panel = None
        if after != 0 and source.is_file() and runtime.is_sqlite(source):
            panel = stack.enter_context(closing(Session(source, read_only=True,
                                                        checkpoint_budget=AUTO_CHECKPOINT_MIB * MIB)))
            painting = read_history(panel.db, through)
        else:
            painting = open_painting(source, through, require_journal=require_journal)
        if after is None:
            # A one-off artist still needs the last brush contact, even if
            # the checkpoint already contains the finished painting.
            after = next((i for i in reversed(range(painting.revision))
                          if painting.actions[i]["op"] == "stroke" and "tool" not in painting.actions[i]), 0)
        history = painting.passage(after)
        if panel is not None and after:
            panel._restore(painting.ids[1:after + 1])
            if panel.revision:
                print(f"Restored paint through revision {panel.revision}.", file=sys.stderr, flush=True)
                options["resume"] = (panel.engine, panel.revision)
        return relief_replay.capture(painting.document, history, output, crop, interval, **options)


def new_session(path, document):
    with ExitStack() as stack:
        _write_session(path, document, stack)


def _write_session(path, document, stack):
    """Publish the journal only after its native setup and all actions succeed."""
    actions = document.get("actions", [])
    if not isinstance(actions, list):
        raise ValueError("study actions must be an array")
    with new_database(path) as db:
        engine = stack.enter_context(Engine(document))
        digest = revision_id(ENGINE_ID, setup_config(db, engine.config, ENGINE_ID))
        for rev, action in enumerate(actions, 1):
            try:
                engine.apply(action)
            except (KeyError, TypeError, ValueError) as error:
                raise action_rejection(action, rev - 1, error, engine.config) from error
            body = encode(action)
            digest = revision_id(digest, body)
            db.execute("INSERT INTO events VALUES (?,?,?,?,?)",
                       (rev, f"initial/{rev}", body, encode(engine.stats()), digest))
    return engine, digest


def fork(source, revision, destination):
    if not source.is_file():
        raise ValueError("source session does not exist")
    with closing(connect(source, read_only=True)) as src:
        src.execute("BEGIN")
        config,history_engine = load_meta(src)
        end = number(revision, "revision", 0, head(src), True)
        with new_database(destination) as dst:
            setup(dst, config,history_engine)
            root = revision_id(history_engine, encode(config))
            rows = (row for row, _ in verified_prefix(src, end, root))
            dst.executemany("INSERT INTO events VALUES (?,?,?,?,?)", rows)
    return dict(session=str(destination.resolve()), revision=end)


def preview_rgb_change(before, after, crop, overlay=None):
    """Count changed RGB sites and optionally tint those sites in a copy of after."""
    if before == after:
        return dict(changed_sites=0, bounds_xyxy_exclusive=None)
    left, top, width, height = crop
    xmin, ymin, xmax, ymax = width, height, 0, 0
    sites = 0
    stride = 3 * width
    for y in range(height):
        start = y * stride
        old, new = before[start:start + stride], after[start:start + stride]
        if old == new:
            continue
        # Fold channel differences into each pixel's first byte in parallel.
        # Only those bytes are sampled, so adjacent pixels never overlap.
        delta = int.from_bytes(old, "little") ^ int.from_bytes(new, "little")
        changed = (delta | delta >> 8 | delta >> 16).to_bytes(stride, "little")[::3]
        sites += width - changed.count(0)
        first = width - len(changed.lstrip(b"\0"))
        end = len(changed.rstrip(b"\0"))
        xmin, ymin = min(xmin, first), min(ymin, y)
        xmax, ymax = max(xmax, end), y + 1
        if overlay is not None:
            for x in range(first, end):
                if not changed[x]:
                    continue
                pos = start + 3 * x
                # Keep the tint visible even on paint close to the highlight color.
                green, blue = (54, 184) if after[pos + 1] >= 128 else (224, 58)
                overlay[pos] = (after[pos] + 3 * 255) // 4
                overlay[pos + 1] = (after[pos + 1] + 3 * green) // 4
                overlay[pos + 2] = (after[pos + 2] + 3 * blue) // 4
    bounds = [left + xmin, top + ymin, left + xmax, top + ymax] if sites else None
    return dict(changed_sites=sites, bounds_xyxy_exclusive=bounds)


def preview_comparison(width, height, panels):
    """Join already registered RGB crops at native scale."""
    stride = width * 3
    rows = (PREVIEW_DIVIDER.join(panel[start:start + stride] for panel in panels)
            for start in range(0, height * stride, stride))
    width = width * len(panels) + (len(panels) - 1) * PREVIEW_DIVIDER_WIDTH
    return png((width, height, b"".join(rows)))


def prepare_preview_variants(message, config):
    batch = "variants" in message
    if batch:
        if "actions" in message:
            raise preview_discovery.trial_error("preview-stroke accepts either actions or variants",
                                                "variants", "conflicting_fields")
        variants = message["variants"]
        if not isinstance(variants, list) or not 1 <= len(variants) <= MAX_PREVIEW_VARIANTS:
            raise preview_discovery.trial_error(f"preview variants must be an array of 1 to {MAX_PREVIEW_VARIANTS} entries",
                                                "variants")
        labels = set()
        for index, variant in enumerate(variants):
            path = f"variants[{index}]"
            try:
                fields(variant, ("label", "actions"), "preview variant")
            except ValueError as exc:
                if str(exc).startswith("unknown preview variant fields: "):
                    field = discovery.unknown_field(exc, variant, path)
                    raise preview_discovery.trial_error(exc, field, "unknown_field") from exc
                raise preview_discovery.trial_error(exc, path) from exc
            label = variant.get("label")
            if not isinstance(label, str) or not label.strip() or label in labels:
                raise preview_discovery.trial_error("preview variant labels must be nonempty and unique", path + ".label",
                                                    "invalid_value" if "label" in variant else "missing_field")
            labels.add(label)
    else:
        variants = [message]
    prepared = []
    sequence_rule = "preview actions must end in one stroke, optionally preceded by loads or wipes"
    for index, variant in enumerate(variants):
        path = f"variants[{index}].actions" if batch else "actions"
        actions = variant.get("actions")
        if not isinstance(actions, list) or not actions:
            raise preview_discovery.trial_error(sequence_rule, path, "invalid_value" if "actions" in variant else "missing_field")
        for i, action in enumerate(actions):
            if not isinstance(action, dict):
                raise preview_discovery.trial_error(sequence_rule, f"{path}[{i}]")
            allowed = ("stroke",) if i == len(actions) - 1 else ("load", "wipe")
            if action.get("op") not in allowed:
                raise preview_discovery.trial_error(sequence_rule, f"{path}[{i}].op",
                                                    "invalid_value" if "op" in action else "missing_field")
        prepared.append(dict(label=variant.get("label"), authored=actions, path=path))
    for entry in prepared:
        actions = entry["authored"]
        try:
            stroke = expand_stroke_path(actions[-1])
        except (ValueError, TypeError, KeyError) as exc:
            raise preview_discovery.nested_error(exc, actions[-1], f"{entry['path']}[{len(actions) - 1}]", config) from exc
        entry["actions"] = [*actions[:-1], stroke]
    return prepared


class Session:
    @classmethod
    def create_blank(cls, path, document, **options):
        """Keep the validated blank canvas for the first gesture."""
        if document.get("actions"):
            raise ValueError("a blank journal cannot contain saved actions")
        with ExitStack() as stack:
            engine, root = _write_session(path, document, stack)
            session = cls(path, **options)
            # The new file is visible to other writers. Use the prepared ground
            # only for its own setup, then sync any actions committed since.
            if session.root_digest == root and not session.checkpoint_path.exists():
                session._engine = engine
                stack.pop_all()
            return session

    def __init__(self, path, *, read_only=False, checkpoint_budget=None, auto_checkpoint=False, progress=False):
        self.path = path.resolve()
        self.db = connect(self.path, read_only=read_only)
        try:
            self.config, self.history_engine = load_meta(self.db)
            self.identity = self.db.execute("SELECT identity FROM meta").fetchone()[0]
        except BaseException:
            self.db.close()
            raise
        self.previews = self.path.with_name(self.path.name+".images")/self.identity/NATIVE_ID
        self.checkpoint_path = self.path.with_name(self.path.name + ".checkpoint")
        self.checkpoint_budget = checkpoint_budget
        self.checkpoint_status = None
        self.auto_checkpoint = auto_checkpoint
        self.uncached_paint_seconds = 0.
        self.borrowed_revision = 0
        self.progress = progress
        self.on_commit = None
        self.set_live_appearance = None
        self._live_writer = False
        self._closed = False
        self._engine = None
        self.revision = 0
        self.root_digest = revision_id(self.history_engine, encode(self.config))
        self.digest = self.root_digest

    @property
    def engine(self):
        if self._closed:
            raise ValueError("painting session is closed")
        if self._engine is None:
            self._engine = Engine(self.config)
        return self._engine

    @contextmanager
    def writer_access(self, *, live=False):
        if self._live_writer and not live:
            yield
            return
        if self._live_writer:
            raise ValueError("this session already owns the live viewer")
        # Leave the lock file in place so all participants lock the same inode,
        # including when the live owner exits or crashes.
        lock = self.path.with_name(self.path.name + ".writer-lock")
        with lock.open("a") as lease:
            try:
                fcntl.flock(lease, (fcntl.LOCK_EX if live else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("journal has an active live writer or write in progress") from exc
            self._live_writer = live
            try:
                yield
            finally:
                self._live_writer = False

    def pending_events(self, *, from_start=False):
        start, digest = (0, self.root_digest) if from_start else (self.revision, self.digest)
        rows = self.db.execute("SELECT rev,action,digest FROM events WHERE rev>? ORDER BY rev", (start,))
        yield from verified_events(rows, start, digest)

    def context(self, action_revision=None):
        """Read a verified journal head and at most one complete saved action."""
        canvas = dict(self.config["canvas"])
        canvas["pixels_per_unit"] = canvas.get("pixels_per_unit", 1)
        canvas["support"] = canvas.get("support", "paper")
        ground = canvas.get("ground_map")
        if ground is not None:
            canvas["ground_map"] = {key: value for key, value in ground.items() if key != "height_um_f32le"}
            canvas.update(physical_panel(canvas))
        brushes = self.config["brushes"]
        default_brush = "flat" if "flat" in brushes else next(iter(brushes))
        settings = {key: value for key, value in self.config.items()
                    if key not in ("canvas", "brushes", "tip_recession_um")}
        recent = []
        selected = None
        parent = self.root_digest
        with self.db:
            self.db.execute("BEGIN")
            current = head(self.db)
            if action_revision is not None:
                if current == 0:
                    raise ValueError("this journal has no saved actions")
                number(action_revision, "action revision", 1, current, True)
            for row in self.pending_events(from_start=True):
                revision = row["rev"]
                if revision >= current-7 or revision == action_revision:
                    action = json.loads(row["action"])
                    entry = dict(revision=revision, revision_id=row["digest"], op=action["op"])
                    if entry["op"] in ("load", "stroke", "wipe"):
                        if "tool" in action:
                            entry["tool"] = action["tool"]
                        else:
                            entry["brush"] = action.get("brush", default_brush)
                    if revision >= current-7:
                        recent.append(entry)
                    if revision == action_revision:
                        selected = dict(entry, parent_revision=revision-1, parent_revision_id=parent, action=action)
                parent = row["digest"]
        return dict(context_version=1, revision=current, revision_id=parent, history_engine=self.history_engine,
                    kernel=NATIVE_ID, canvas=canvas, brushes_px=brushes, default_brush=default_brush,
                    tip_profiles=sorted(self.config.get("tip_recession_um", {})), settings=settings,
                    recent_actions=recent, selected_action=selected)

    def verify_pending_history(self):
        for _ in self.pending_events():
            pass

    def check_edit_head(self, revision, parent):
        if revision is None and parent is None:
            return
        row = self.db.execute("SELECT rev,digest FROM events ORDER BY rev DESC LIMIT 1").fetchone()
        actual, digest = (row["rev"], row["digest"]) if row is not None else (self.revision, self.digest)
        if revision is not None and revision != actual:
            self.verify_pending_history()
            raise discovery.StaleHead(f"expected revision {revision}, current revision is {actual}", "if_revision")
        if parent is not None and parent != digest:
            self.verify_pending_history()
            raise discovery.StaleHead("parent revision id differs from the current painting", "if_revision_id")

    def apply_paint(self, action):
        engine = self.engine
        if self.auto_checkpoint:
            start = monotonic()
            engine.apply(action)
            self.uncached_paint_seconds += monotonic() - start
        else:
            engine.apply(action)

    def _copy_wet_state(self, source):
        """Reuse the open paint only if it matches a verified prefix of this copy."""
        if source._engine is None or not source.revision or source.root_digest != self.root_digest:
            return
        if source.revision > head(self.db):
            return
        anchor = next((r for r in self.pending_events() if r["rev"] == source.revision), None)
        if anchor is None or anchor["digest"] != source.digest:
            return
        try:
            with tempfile.TemporaryFile() as state:
                tracer = capture_paint_state(source.engine, state)
                state.seek(0)
                restore_paint_state(self.engine, state, tracer)
            self.revision, self.digest = source.revision, source.digest
        except (OSError, ValueError):
            self.reset()

    def _restore(self, digests: Iterable[str], *, source=None):
        """A local checkpoint must belong to the verified prefix being opened."""
        cache = source if source is not None and not self.checkpoint_path.exists() else self
        try:
            if self.progress and cache.checkpoint_path.is_file():
                print("Restoring local paint checkpoint", file=sys.stderr, flush=True)
            self._engine, self.revision, self.digest = restore_checkpoint(
                cache.checkpoint_path, budget=self.checkpoint_budget, identity=cache.identity,
                root=self.root_digest, digests=digests,
                create_engine=lambda: Engine(self.config), binary_identity=checkpoint_binary_identity)
        except FileNotFoundError:
            if not self.auto_checkpoint:
                self.checkpoint_status = dict(status="missing")
        except (OSError, ValueError, EOFError, zlib.error) as exc:
            self.checkpoint_status = dict(status="ignored", reason=str(exc))
        else:
            self.checkpoint_status = dict(status="restored", revision=self.revision)

    def sync(self, *, source=None):
        cold = self._engine is None
        if cold and source is not None:
            self._copy_wet_state(source)
        if self._engine is None and self.checkpoint_budget is not None:
            self._restore((row["digest"] for row in self.pending_events(from_start=True)), source=source)
        inherited = source if cold and self.revision else None
        end = head(self.db) if cold and self.progress else None
        for r in replay_steps(self.pending_events(), "saved painting", end, self.revision):
            self.apply_paint(json.loads(r["action"]))
            self.revision = r["rev"]
            self.digest = r["digest"]
        # The parent can save minutes on this open only. Count edits from
        # the requested revision, after replaying any tail past its checkpoint.
        if inherited is not None:
            restored = any((s.checkpoint_status or {}).get("status") == "restored" for s in (self, inherited))
            if restored or inherited.borrowed_revision or inherited.uncached_paint_seconds >= AUTO_CHECKPOINT_SECONDS:
                self.borrowed_revision = self.revision

    def checkpoint(self, *, at_close=False):
        edited_copy = 0 < self.borrowed_revision < self.revision
        if at_close and (not self.auto_checkpoint or self._engine is None or self.revision == 0
                         or (not edited_copy and self.uncached_paint_seconds < AUTO_CHECKPOINT_SECONDS)):
            return None
        if self.checkpoint_budget is None:
            raise ValueError("enable a local disk budget with serve --checkpoint-mib")
        with self.db:
            self.db.execute("BEGIN")
            if at_close:
                # Another writer may have advanced since our last paint. Leave
                # its cache alone and avoid replaying its edits during shutdown.
                latest = self.db.execute("SELECT rev,digest FROM events ORDER BY rev DESC LIMIT 1").fetchone()
                if latest is None or (latest["rev"], latest["digest"]) != (self.revision, self.digest):
                    return None
            else:
                self.sync()
            if self.revision == 0:
                raise ValueError("paint at least one action before saving a checkpoint")
            binary = local_observation_key()
            if binary is None:
                raise ValueError("could not verify the local kernel used by this session")
            if self.progress:
                print(f"Saving local paint checkpoint at revision {self.revision}", file=sys.stderr, flush=True)
            saved = save_checkpoint(self.checkpoint_path, self.engine, budget=self.checkpoint_budget,
                                    binary=binary, identity=self.identity, root=self.root_digest,
                                    revision=self.revision, revision_id=self.digest)
            self.uncached_paint_seconds = 0.
            self.borrowed_revision = 0
            return saved

    def finish(self) -> dict[str, object]:
        """An optional checkpoint must never turn a successful save into an error."""
        closed: dict[str, object] = dict(ok=True, closed=True)
        try:
            saved = self.checkpoint(at_close=True)
            if saved is not None:
                closed["checkpoint"] = saved
        except (OSError, ValueError, sqlite3.Error, zlib.error) as exc:
            closed["checkpoint_error"] = str(exc)
            if self.progress:
                print(f"Skipped automatic paint checkpoint: {exc}", file=sys.stderr, flush=True)
        return closed

    def reset(self):
        if self._engine is not None:
            self._engine.close()
            self._engine = None
        self.revision = 0
        self.digest = self.root_digest
        self.uncached_paint_seconds = 0.
        self.borrowed_revision = 0

    def close(self):
        if self._engine is not None:
            self._engine.close()
            self._engine = None
        self.db.close()
        self._closed = True

    def validate_crop(self, crop):
        if crop is not None:
            if not isinstance(crop, list) or len(crop)!=4:
                raise ValueError("crop is [x,y,width,height]")
            x,y,w,h=[number(v,"crop coordinate",0,4096,True) for v in crop]
            canvas = self.config["canvas"]
            if not w or not h or x+w>canvas["width"] or y+h>canvas["height"]:
                raise ValueError("crop must lie inside the canvas")

    def artifact_directory(self, revision):
        # A restored journal can reuse a revision number; a new Python finish can reuse a native binary.
        digest = self.root_digest
        if revision:
            row = self.db.execute("SELECT digest FROM events WHERE rev=?", (revision,)).fetchone()
            if row is None:
                raise ValueError("journal revision does not exist")
            digest = row[0]
        return self.previews / revision_id(ENGINE_ID, digest)

    def preview_path(self, revision, crop, view_divisor, light):
        self.validate_crop(crop)
        suffix = "" if crop is None else "-"+"-".join(map(str,crop))
        number(view_divisor, "view divisor", 1, 4096, True)
        if view_divisor != 1:
            suffix += f"-view{view_divisor}"
        if light is not None:
            light = light_config(light, self.config["canvas"])
            suffix += "-light-" + hashlib.sha256(encode(light).encode()).hexdigest()[:16]
        return self.artifact_directory(revision) / f"{revision:06d}{suffix}.png", light

    def image(self, revision, crop=None, view_divisor=1, light=None, *, observation_stats=None):
        target, light = self.preview_path(revision, crop, view_divisor, light)
        key = local_observation_key() if observation_stats is not None and revision == self.revision else None
        if not target.is_file() or (key is not None and self.read_observation(target, self.digest, key) is None):
            if revision == self.revision:
                data = png(reduce_view(self.engine.pixels(crop, light=light), view_divisor))
            else:
                doc = export_study(self.db, revision)
                with Engine(doc) as e:
                    for action in doc["actions"]:
                        e.apply(action)
                    data = png(reduce_view(e.pixels(crop, light=light), view_divisor))
            atomic_write(target, data)
            if key is not None:
                receipt = dict(preview=str(target), revision_id=self.digest, native=key,
                               png_sha256=hashlib.sha256(data).hexdigest(), stats=observation_stats)
                try:
                    atomic_write(self.observation_path(target), encode(receipt).encode())
                except OSError:
                    # A preview remains usable if its optional receipt cannot be saved.
                    pass
        return str(target)

    def observation_path(self, target):
        # Keep one receipt per view, regardless of the number of revisions.
        variant = target.stem.partition("-")[2] or "full"
        return self.previews / f"observe-{variant}.json"

    def read_observation(self, target, digest, key):
        try:
            receipt = read(self.observation_path(target))
            if receipt["revision_id"] != digest or receipt["preview"] != str(target) or receipt["native"] != key:
                return None
            if receipt["png_sha256"] != hashlib.sha256(target.read_bytes()).hexdigest():
                return None
            stats = receipt["stats"]
            return stats if isinstance(stats, dict) else None
        except (OSError, ValueError, TypeError, KeyError):
            return None

    def cached_observation(self, crop, view_divisor, light):
        if self._engine is not None:
            return None
        row = self.db.execute("SELECT rev,digest FROM events ORDER BY rev DESC LIMIT 1").fetchone()
        if row is None:
            return None
        target, _ = self.preview_path(row["rev"], crop, view_divisor, light)
        key = local_observation_key()
        stats = self.read_observation(target, row["digest"], key) if key is not None else None
        if stats is None:
            return None
        # The read transaction pins the journal head while we verify its chain.
        # Leave the engine's revision cursor at zero until it actually replays.
        self.verify_pending_history()
        return dict(revision=row["rev"], revision_id=row["digest"], image=str(target), **stats)

    def preview_stroke(self, message):
        """Try stroke and loading alternatives from one saved native state."""
        fields(message, ("op", "actions", "variants", "overlay", "crop", "light", "guard_crop",
                         "if_revision", "if_revision_id"), "preview-stroke")
        batch = "variants" in message
        variants = prepare_preview_variants(message, self.config)
        overlay_requested = message.get("overlay", False)
        if not isinstance(overlay_requested, bool):
            raise preview_discovery.trial_error("preview overlay must be a boolean", "overlay")
        revision_guard = message.get("if_revision")
        if revision_guard is not None:
            number(revision_guard, "if_revision", 0, 2**53-1, True)
        crop, guard = message.get("crop"), message.get("guard_crop")
        self.validate_crop(crop)
        self.validate_crop(guard)
        light = message.get("light")
        if light is not None:
            light = light_config(light, self.config["canvas"])
        canvas = self.config["canvas"]
        width, height = crop[2:] if crop is not None else (canvas["width"], canvas["height"])
        comparison_width = width + len(variants) * (width + PREVIEW_DIVIDER_WIDTH)
        if batch and comparison_width * height > MAX_PREVIEW_COMPARISON_PIXELS:
            raise preview_discovery.trial_error("preview comparison is too large; choose a smaller crop", "crop", "comparison_size")
        guard_fields = ("amount", "free_surface_um") if "ground_map" in canvas else ("amount",)
        results, after_panels, overlay_panels = [], [], []
        with tempfile.TemporaryFile() as snapshot:
            with self.db:
                self.db.execute("BEGIN")
                try:
                    self.check_edit_head(revision_guard, message.get("if_revision_id"))
                except discovery.StaleHead as exc:
                    retry = {k: v for k, v in message.items() if k not in ("if_revision", "if_revision_id")}
                    raise discovery.DiscoveryError(str(exc), "stale_revision", exc.field, dict(op="context"),
                                                   retry_preview=retry) from exc
                self.sync()
                reference = self.engine
                revision, digest = self.revision, self.digest
                rectangle = reference.rectangle(crop)
                before = reference.pixels(crop, light=light)
                paint_before = paint_summary(reference, crop)
                if guard is not None:
                    guard_rgb = reference.pixels(guard, light=light)[2]
                    guard_state = {key: reference.surface(key, guard) for key in guard_fields}
                tracer_in_use = capture_paint_state(reference, snapshot)
            for variant in variants:
                snapshot.seek(0)
                with Engine(self.config) as trial:
                    restore_paint_state(trial, snapshot, tracer_in_use)
                    for i, action in enumerate(variant["actions"]):
                        try:
                            trial.apply(action)
                        except (ValueError, TypeError, KeyError) as exc:
                            path = f"{variant['path']}[{i}]"
                            raise preview_discovery.nested_error(exc, variant["authored"][i], path, self.config) from exc
                    after = trial.pixels(crop, light=light)[2]
                    overlay = bytearray(after) if overlay_requested else None
                    result = dict(rgb_change=preview_rgb_change(before[2], after, rectangle, overlay),
                                  paint_after=paint_summary(trial, crop), trial_stats=trial.stats())
                    if guard is not None:
                        result["guard"] = dict(
                            crop=guard,
                            rgb_equal=guard_rgb == trial.pixels(guard, light=light)[2],
                            **{key + "_equal": value == trial.surface(key, guard)
                               for key, value in guard_state.items()},
                        )
                if batch:
                    result["label"] = variant["label"]
                results.append(result)
                after_panels.append(after)
                if overlay is not None:
                    overlay_panels.append(overlay)

        folder = self.previews / ("trial-" + uuid.uuid4().hex)
        original = folder / "before.png"
        atomic_write(original, png(before))
        shared = dict(revision=revision, revision_id=digest, crop=list(rectangle),
                      paint_before=paint_before, before_image=str(original))
        for index, (variant, result, after) in enumerate(zip(variants, results, after_panels), 1):
            candidate = folder / (f"variant-{index:02d}.png" if batch else "after.png")
            atomic_write(candidate, png((width, height, after)))
            result["image"] = str(candidate)
            receipt = encode(dict(revision=revision, revision_id=digest, actions=variant["actions"])).encode()
            token = hashlib.sha256(receipt).hexdigest()
            atomic_write(self.previews / "choices" / (token + ".json"), receipt)
            result["keep"] = dict(op="keep-preview", token=token)
        if overlay_requested:
            target = folder / "overlay.png"
            atomic_write(target, preview_comparison(width, height, [before[2], *overlay_panels]) if batch
                         else png((width, height, overlay_panels[0])))
            shared["overlay_image"] = str(target)
        if not batch:
            return dict(shared, **results[0])
        comparison = folder / "comparison.png"
        atomic_write(comparison, preview_comparison(width, height, [before[2], *after_panels]))
        return dict(shared, variants=results, comparison_image=str(comparison))

    def handle(self, message):
        if not isinstance(message, dict):
            raise ValueError("send one JSON object per line")
        op = message.get("op")
        if op == "context":
            fields(message, ("op", "action_revision"), op)
            return self.context(message.get("action_revision"))
        if op == "capabilities":
            fields(message, ("op", "operation", "brush", "tool", "configuration", "field"), op)
            return capabilities(self.config, self.history_engine, **{k: v for k, v in message.items() if k != "op"})
        if op == "set-appearance":
            fields(message, ("op", "appearance"), op)
            if self.set_live_appearance is None:
                raise discovery.DiscoveryError("Start the session with serve --live-assets to set its appearance.",
                                               "live_viewer_required", "op", discovery.lookup(operation=op))
            if "appearance" not in message:
                raise discovery.DiscoveryError("Supply an appearance object.", "missing_field", "appearance",
                                               discovery.lookup(operation=op))
            return dict(appearance=self.set_live_appearance(message["appearance"]))
        if op == "checkpoint":
            fields(message, ("op",), op)
            return self.checkpoint()
        if op == "preview-stroke":
            return self.preview_stroke(message)
        if op == "keep-preview":
            fields(message, ("op", "token"), op)
            token = message.get("token")
            if not isinstance(token, str) or len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
                raise discovery.DiscoveryError("send the keep object returned by preview-stroke",
                    "invalid_value" if "token" in message else "missing_field", "token", discovery.lookup(operation="keep-preview"))
            try:
                receipt = (self.previews / "choices" / (token + ".json")).read_bytes()
            except FileNotFoundError:
                raise discovery.DiscoveryError("This journal has no stored copy of that preview. Preview the stroke again.",
                    "missing_preview", "token", discovery.lookup(operation="preview-stroke")) from None
            if hashlib.sha256(receipt).hexdigest() != token:
                raise discovery.DiscoveryError("preview receipt differs from the original choice", "changed_preview",
                                               "token", discovery.lookup(operation="preview-stroke"))
            choice = json.loads(receipt)
            try:
                result, _ = self._commit_actions(choice["actions"], None, choice["revision"],
                                                 choice["revision_id"], keep_preview=True)
            except discovery.StaleHead as exc:
                raise discovery.DiscoveryError(str(exc), "stale_preview", "token", dict(op="context"),
                    retry_preview=dict(op="preview-stroke", actions=choice["actions"]),
                    retry_note="The choice receipt stores the paint actions. Reapply your previous crop, guard_crop, "
                               "light and overlay to compare the same view at the new head.") from exc
            return result
        if op in STROKE_EDITS:
            stroke = message.get("stroke")
            if isinstance(stroke, dict):
                stroke = expand_stroke_path(stroke)
            prepared, readings = calculate_stroke_edit(stroke, self.config, message)
            return dict(stroke=prepared, **readings)
        if op in ("trace", "backings", "carry"):
            allowed = {
                "trace": ("op", "at", "crop", "sample_ms"),
                "backings": ("op", "at", "crop", "dark", "light", "film_palette"),
                "carry": ("op", "at", "after", "source", "receiver", "routes", "brush_store"),
            }
            fields(message, allowed[op], op)
            self.db.execute("BEGIN")
            try:
                self.sync()
                painting = read_history(self.db, self.revision)
                if op != "carry":
                    stop = (select_stroke(painting.actions, message.get("at")) if op == "trace" else
                            number(message.get("at", self.revision), "revision", 0, self.revision, True))
                    directory = self.artifact_directory(stop)
                self.db.commit()
            except BaseException:
                self.db.rollback()
                raise
            if op == "carry":
                return carry_study(painting, message.get("after"), message.get("at"), message.get("source"),
                                   message.get("receiver"), routes=message.get("routes", False),
                                   brush_store=message.get("brush_store"))
            rect = self.engine.rectangle(message.get("crop"))
            suffix = "-".join(map(str, rect))
            if op == "backings":
                dark, light = (message.get("dark", 0.053), message.get("light", 0.75))
                # Include the requested reflectances as well as the rounded display codes in the record.
                backings.neutral(dark)
                backings.neutral(light)
                palette = None
                palette_suffix = ""
                if "film_palette" in message:
                    if not isinstance(message["film_palette"], dict):
                        raise ValueError("film_palette must contain the two-paint palette object")
                    palette = encode(message["film_palette"]).encode()
                    palette_suffix = "-" + finite_film.FILM_ID[:16] + "-" + hashlib.sha256(palette).hexdigest()
                dest = directory / f"{stop:06d}-{suffix}-{float(dark):.17g}-{float(light):.17g}{palette_suffix}.backings.zip"
                return backing_study(painting, dest, stop, rect, dark, light, palette)
            sample_ms = float(number(message.get("sample_ms", 20), "bristle sample interval in ms", .1, 3600000))
            dest = directory / f"{stop:06d}-{suffix}-{sample_ms}.transfer.zip"
            return trace_study(painting, dest, stop, rect, sample_ms)
        if op in ("observe", "measure", "weigh", "inventory", "capture-relief"):
            allowed = {"observe":("op","crop","view_divisor","light","paint_summary"), "measure":("op","crop","opaque_pair","layers"),
                       "weigh":("op","crop"), "inventory":("op","brush","tool","bins","tip_profile"),
                       "capture-relief":("op","crop","output")}
            fields(message,allowed[op],op)
            self.db.execute("BEGIN")
            try:
                crop = message.get("crop")
                if op == "observe":
                    summary = message.get("paint_summary",False)
                    if not isinstance(summary,bool):
                        raise ValueError("paint_summary must be a boolean")
                    view_divisor = message.get("view_divisor",1)
                    light = message.get("light")
                    if not summary:
                        cached = self.cached_observation(crop, view_divisor, light)
                        if cached is not None:
                            self.db.commit()
                            return cached
                self.sync()
                if op == "capture-relief":
                    output = message.get("output")
                    if not isinstance(output, str) or not output.strip():
                        raise ValueError("capture-relief needs a new output directory")
                    history = dict(start_revision=self.revision, end_revision=self.revision,
                                   start_revision_id=self.digest, end_revision_id=self.digest,
                                   history_engine=self.history_engine)
                    result = relief_replay.capture(None, history, Path(output), crop, 100, current=self.engine)
                elif op == "measure":
                    rect = self.engine.rectangle(crop)
                    suffix = "-".join(map(str, rect))
                    layers = message.get("layers",False)
                    if not isinstance(layers,bool):
                        raise ValueError("layers must be true or false")
                    if layers:
                        suffix += "-layers"
                    pair = named_pair(message.get("opaque_pair"))
                    if pair is not None:
                        suffix += "-" + "-".join(pair) + "-" + calibration()[1]
                    target = self.artifact_directory(self.revision) / f"{self.revision:06d}-{suffix}.material.zip"
                    if not target.is_file():
                        if layers:
                            painting = read_history(self.db, self.revision)
                            measure(painting, target, crop=rect, opaque_pair=pair, layers=True)
                        else:
                            write_measurement(target, self.engine, self.revision, self.digest, rect, opaque_pair=pair)
                    result = dict(revision=self.revision, revision_id=self.digest, measurement=str(target))
                elif op == "weigh":
                    result = dict(revision=self.revision,revision_id=self.digest,**weigh(self.engine,crop))
                elif op == "inventory":
                    bins, profile = message.get("bins"), message.get("tip_profile", False)
                    if "tool" in message:
                        if "brush" in message:
                            raise ValueError("choose either a brush or a tool")
                        reading = tool_inventory(self.engine, message["tool"], bins, profile)
                    else:
                        reading = brush_inventory(self.engine, message.get("brush", self.engine.default_brush), bins, profile)
                    result = dict(revision=self.revision,revision_id=self.digest,**reading)
                else:
                    stats = self.engine.stats()
                    image = self.image(self.revision,crop,view_divisor,light,observation_stats=stats)
                    result = dict(revision=self.revision, revision_id=self.digest, image=image, **stats)
                    if summary:
                        result["paint_summary"]=paint_summary(self.engine,crop)
                self.db.commit()
                return result
            except BaseException:
                self.db.rollback()
                raise
        if op not in discovery.EDIT_OPS:
            raise ValueError(f"unknown operation {op!r}. Use 'observe' for the painting or 'capabilities' to discover operations.")
        request_id = message.get("id")
        if not isinstance(request_id, str) or not 1 <= len(request_id) <= 256:
            raise ValueError("give each edit a request id")
        guard = message.get("if_revision")
        if guard is not None:
            number(guard, "if_revision", 0, 2**53-1, True)
        parent_guard=message.get("if_revision_id")
        action = {key:value for key,value in message.items() if key not in ("id","if_revision","if_revision_id")}
        view_divisor = number(action.pop("view_divisor", 1), "view divisor", 1, 4096, True)
        preview = action.pop("preview", op == "stroke")
        if isinstance(preview, list):
            self.validate_crop(preview)
        elif not isinstance(preview, bool):
            raise ValueError("edit preview must be true, false, or [x,y,width,height]")
        result, stats = self._commit_actions([expand_stroke_path(action)], request_id, guard, parent_guard,
                                            legacy_path=action if op == "stroke" and "path" in action
                                            and not ({"smooth", "timing"} & action["path"].keys()) else None)
        if preview is not False:
            crop = preview if isinstance(preview, list) else None
            try:
                result["image"] = self.image(result["revision"], crop, view_divisor, observation_stats=stats)
            except Exception as exc:
                result["preview_error"] = str(exc)
        return result

    def append(self, *actions: dict) -> int:
        """Apply one gesture atomically at this panel's current revision."""
        try:
            result, _ = self._commit_actions(actions, None, self.revision, self.digest)
        except Exception:
            if self._engine is None:  # A rejected action rolled back the live paint.
                self.sync()
            raise
        return result["revision"]

    def _commit_actions(self, actions, request_id, guard, parent_guard, *, legacy_path=None, keep_preview=False):
        """Only named edits and accepted previews have a receipt to return on retry."""
        if not actions:
            raise ValueError("each edit needs at least one action")
        bodies = [encode(action) for action in actions]
        if keep_preview:
            expected = parent_guard
            for body in bodies:
                expected = revision_id(expected, body)
        with self.writer_access():
            self.db.execute("BEGIN IMMEDIATE")
            changed = False
            stats = None
            try:
                prior = None
                if keep_preview:
                    prior = self.db.execute("SELECT * FROM events WHERE rev=? AND digest=? AND stats<>'{}'",
                                            (guard + len(actions), expected)).fetchone()
                elif request_id is not None:
                    prior = self.db.execute("SELECT * FROM events WHERE request=?", (request_id,)).fetchone()
                if prior is not None:
                    self.verify_pending_history()
                    if prior["action"] != bodies[-1]:
                        if (legacy_path is None or
                                prior["action"] != encode(expand_stroke_path(legacy_path, _legacy_following=True))):
                            raise ValueError("request id already used for a different action")
                    result = dict(revision=prior["rev"], revision_id=prior["digest"], repeated=True, **json.loads(prior["stats"]))
                else:
                    self.check_edit_head(guard, parent_guard)
                    self.sync()
                    changed = True
                    stats = {}
                    for index, (action, body) in enumerate(zip(actions, bodies), 1):
                        self.apply_paint(action)
                        if index == len(actions) and (keep_preview or request_id is not None):
                            stats = self.engine.stats()
                        self.revision += 1
                        self.digest = revision_id(self.digest, body)
                        edit_id = request_id if request_id is not None else uuid.uuid4().hex
                        self.db.execute("INSERT INTO events VALUES (?,?,?,?,?)",
                                        (self.revision, edit_id, body, encode(stats), self.digest))
                    result = dict(revision=self.revision, revision_id=self.digest, repeated=False, **stats)
                self.db.commit()
            except BaseException:
                self.db.rollback()
                if changed:
                    self.reset()
                raise
        if changed and self.on_commit is not None:
            try:
                self.on_commit(self)
            except Exception as exc:
                result["publication_error"] = str(exc)
        return result, stats


def revision_inventory(engine, field, name):
    if field == "brush":
        return engine.brush_inventory(name)["stores"]
    inventory = engine.wet_tool_inventory(name)
    return {"retained": {key: inventory[key] for key in ("load", "donor", "capacity")}}


def revision_stroke_stats(stats, stores):
    stroke = stats["last_stroke"]
    tag = stats.get("tracer", {})
    return dict(
        transfer=dict(deposited=stroke["deposited"], picked_up=stroke["picked_up"],
                      displaced=stroke.get("displaced_volume", 0), lift_film=stroke["lift_film_deposited"],
                      tagged_deposited=tag.get("last_deposited", 0), tagged_picked_up=tag.get("last_picked_up", 0)),
        stores=stores,
    )


def revision_difference(original, revised):
    return dict(original=original, revised=revised,
                change={key: revised[key]-value for key, value in original.items()
                        if isinstance(value, (int, float))})


def revision_implement(action, default):
    field = "tool" if "tool" in action else "brush"
    return field, action.get(field, default)


def replacement_stroke(config, original, edit):
    if original["op"] != "stroke":
        raise ValueError("selected revision is not a stroke")
    if not isinstance(edit, dict):
        raise ValueError("stroke edit must be an object")
    op = edit.get("op")
    if op != "stroke" and op not in STROKE_EDITS:
        raise ValueError("edit requires a stroke editor, new points, or a pressure-displacement setting")
    if "stroke" in edit:
        raise ValueError("the revision tool reads the original stroke from the journal")
    if op == "stroke":
        edit = expand_stroke_path(edit)
        fields(edit, ("op", "points", "pressure_displacement"), op)
        if "points" not in edit and "pressure_displacement" not in edit:
            raise ValueError("set new points or pressure_displacement")
        if "pressure_displacement" in edit and ("tool" in original or type(edit["pressure_displacement"]) is not bool):
            raise ValueError("pressure_displacement must be true or false on a brush stroke")
        return dict(original, **edit), {key: value for key, value in edit.items() if key != "points"}
    if "tool" in original and op != "resample":
        raise ValueError("revise a wet-tool stroke with explicit points or resample")
    replacement, readings = calculate_stroke_edit(expand_stroke_path(original), config, edit)
    return replacement, dict(readings, op=op)


def revise_stroke(source_path, destination, at, edit, crop, expected_head=None, *, full=False, progress=False):
    """Fork a verified journal, change one gesture and compare both replays."""
    return revise_strokes(source_path, destination, [{"at": at, "edit": edit}], crop, expected_head,
                          full=full, progress=progress, single=True)


def revise_strokes(source_path, destination, edits, crop, expected_head=None, *, full=False, progress=False,
                   guard_crops=(), single=False):
    """Replace explicit saved stroke revisions in one guarded fork and replay."""
    destination = destination.parent.resolve() / destination.name
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"destination already exists: {destination}")
    if crop is None:
        raise ValueError("a native comparison crop is required")
    if not isinstance(edits, list) or not edits:
        raise ValueError("provide a nonempty array of stroke revisions and edits")
    with closing(Session(source_path, read_only=True)) as source:
        source.validate_crop(crop)
        for guard in guard_crops:
            source.validate_crop(guard)
        with source.db:
            source.db.execute("BEGIN")
            events = source.db.execute("SELECT rev,request,action,stats,digest FROM events ORDER BY rev")
            rows = list(verified_events(events, 0, source.root_digest))
        end = len(rows)
        original_head = rows[-1]["digest"] if rows else source.root_digest
        if expected_head is not None and original_head != expected_head:
            raise ValueError("source revision id differs from the current painting")
        config, history_engine = source.config, source.history_engine
        root = source.root_digest
        replacements, descriptions, implements = {}, {}, {}
        default = "flat" if "flat" in config["brushes"] else next(iter(config["brushes"]))
        for request in edits:
            if not isinstance(request, dict) or set(request) != {"at", "edit"}:
                raise ValueError("each revision edit requires at and edit")
            at = number(request["at"], "stroke revision", 1, end, True)
            if at in replacements:
                raise ValueError(f"stroke revision {at} was selected twice")
            original = json.loads(rows[at-1]["action"])
            replacement, description = replacement_stroke(config, original, request["edit"])
            replacements[at] = encode(replacement)
            descriptions[at] = description
            implements[at] = revision_implement(original, default)

    at, last = min(replacements), max(replacements)
    parent = rows[at-2]["digest"] if at > 1 else root
    field, name = implements[at]
    tracked = {revision: (*implement, False) for revision, implement in implements.items()}
    last_edit = {implements[revision]: revision for revision in sorted(implements)}
    recharged = dict.fromkeys(last_edit, False)
    later_strokes = dict.fromkeys(last_edit, 0)
    for row in rows[at:]:
        if all(count == 2 for count in later_strokes.values()):
            break
        action = json.loads(row["action"])
        implement = revision_implement(action, default)
        revision = row["rev"]
        if implement not in last_edit or revision <= last_edit[implement] or later_strokes[implement] == 2:
            continue
        if action["op"] in ("load", "wipe"):
            recharged[implement] = True
        if action["op"] == "stroke":
            tracked[revision] = (*implement, recharged[implement])
            later_strokes[implement] += 1

    def replay(stage, db=None):
        frames, strokes = {}, {}
        digest = parent
        side = "revised" if db is not None else "original"
        with Engine(config) as painting:
            for row in replay_steps(rows, side, end if progress else None):
                revision = row["rev"]
                body = replacements.get(revision, row["action"]) if db is not None else row["action"]
                if revision == at:
                    incoming = revision_inventory(painting, field, name)
                try:
                    painting.apply(json.loads(body))
                except (ValueError, KeyError, TypeError) as error:
                    raise ValueError(f"{side} replay failed at revision {revision}. {error}") from error
                receipt = row["stats"] != "{}"
                if revision in tracked or (db is not None and revision >= at and receipt):
                    stats = painting.stats()
                if db is not None and revision >= at:
                    digest = revision_id(digest, body)
                    db.execute("INSERT INTO events VALUES (?,?,?,?,?)",
                               (revision,row["request"],body,encode(stats) if receipt else "{}",digest))
                if revision in tracked:
                    actor, tool, _ = tracked[revision]
                    strokes[revision] = revision_stroke_stats(stats, revision_inventory(painting, actor, tool))
                if revision in (at, last, end):
                    material = paint_summary(painting, crop)
                    material["tagged_volume"] = math.fsum(painting.surface("tracer", crop))/painting.pixels_per_unit**2
                    frames[revision] = (painting.pixels(crop), material)
            if full:
                (stage/f"full-{side}.png").write_bytes(png(painting.pixels()))
            planes = ["amount"]
            if "ground_map" in config["canvas"]:
                planes.append("free_surface_um")
            guards = [{"rgb": painting.pixels(guard)[2],
                       **{key: painting.surface(key, guard) for key in planes}} for guard in guard_crops]
        return dict(incoming=incoming, frames=frames, strokes=strokes, digest=digest, guards=guards)

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".bristle-revision-", dir=destination.parent) as scratch:
        stage = Path(scratch)/"result"
        stage.mkdir()
        journal = "revised.sqlite"
        baseline = replay(stage)
        with new_database(stage/journal) as db:
            setup(db, config, history_engine)
            if json.loads(db.execute("SELECT config FROM meta").fetchone()["config"]) != config:
                raise ValueError("the saved journal configuration would change on fork")
            db.executemany("INSERT INTO events VALUES (?,?,?,?,?)", rows[:at-1])
            revised = replay(stage, db)
        if baseline["incoming"] != revised["incoming"]:
            raise RuntimeError("tool state differed before the stroke revision")

        if progress:
            print("Writing native comparisons", file=sys.stderr, flush=True)
        frames = []
        width, height = crop[2:]
        row_bytes = width*3
        divider = b"\xeb\xe8\xe0"*8
        for revision, (left, original_material) in baseline["frames"].items():
            right, revised_material = revised["frames"][revision]
            names = {kind: f"{revision:06d}-{kind}.png" for kind in ("original", "revised", "comparison")}
            pair = b"".join(left[2][n:n+row_bytes]+divider+right[2][n:n+row_bytes]
                            for n in range(0,len(left[2]),row_bytes))
            for kind, pixels in (("original",left),("revised",right),("comparison",(2*width+8,height,pair))):
                (stage/names[kind]).write_bytes(png(pixels))
            changed = preview_rgb_change(left[2], right[2], crop)["changed_sites"]
            frames.append(dict(revision=revision, images={key: str(destination/name) for key,name in names.items()},
                               changed_pixels=changed, paint=revision_difference(original_material,revised_material)))

        strokes = []
        for revision, (actor, tool, after_charge_action) in sorted(tracked.items()):
            left, right = baseline["strokes"][revision], revised["strokes"][revision]
            strokes.append(dict(revision=revision, after_load_or_wipe=after_charge_action,
                                transfer=revision_difference(left["transfer"],right["transfer"]),
                                **{f"{actor}_stores": {key: revision_difference(store, right["stores"][key])
                                                        for key, store in left["stores"].items()}}))
            if not single:
                strokes[-1].update({actor: tool, "edited": revision in replacements})
        report = dict(kernel=NATIVE_ID, history_engine=history_engine,
                      source=str(source_path.resolve()), source_revision_id=original_head, revised_journal=str(destination/journal),
                      revised_revision_id=revised["digest"], end_revision=end, parent_revision=at-1,
                      parent_revision_id=parent, crop=crop, frames=frames,
                      strokes=strokes, report=str(destination/"comparison.json"))
        if single:
            report.update(format="bristle-paint/revision-comparison/1", edited_revision=at, edit=descriptions[at],
                          **{field: name, f"incoming_{field}": baseline["incoming"]})
        else:
            report.update(format="bristle-paint/group-revision-comparison/1", edited_revisions=sorted(replacements),
                          edits=[dict(revision=revision, edit=descriptions[revision],
                                      **{implements[revision][0]: implements[revision][1]})
                                 for revision in sorted(replacements)],
                          incoming={field: name, "stores": baseline["incoming"]},
                          guards=[dict(crop=guard, **{f"{key}_equal": value == right[key] for key, value in left.items()})
                                  for guard, left, right in zip(guard_crops, baseline["guards"], revised["guards"])])
        if full:
            report["full_images"] = {side: str(destination/f"full-{side}.png") for side in ("original", "revised")}
        (stage/"comparison.json").write_text(encode(report)+"\n")

        # Reserve the final path without overwriting an existing directory.
        destination.mkdir()
        try:
            stage.replace(destination)
        except OSError:
            with suppress(OSError):
                destination.rmdir()
            raise
    return report


def apply_prepared_peak_control(ground):
    recipe = read(MATERIALS / "legacy-peak-control.json")
    height = bytearray(base64.b64decode(ground["height_um_f32le"], validate=True))
    if hashlib.sha256(height).hexdigest() != recipe["source_sha256"]:
        raise ValueError("the peak-control recipe requires the original oil-fast ground")
    for index, value in recipe["height_edits"]:
        struct.pack_into("<f", height, 4 * index, value)
    if hashlib.sha256(height).hexdigest() != recipe["result_sha256"]:
        raise ValueError("the peak-control recipe did not reproduce its registered raster")
    ground.update(sample_id=recipe["sample_id"], height_um_f32le=base64.b64encode(height).decode("ascii"))


def oil_starter(*, leveling=False, scumble=False):
    """Original cotton kit, shared with leveling and older saved sessions."""
    document = read(MATERIALS / "studio-oil.json")
    document["canvas"]["ground_map"]["height_um_f32le"] = studio_scan()
    # A thinning coat should reveal its backing without a false color fringe.
    document["coat_extinction"] = "uniform-rgb-v1"
    document["actions"] = []
    if leveling:
        document["leveling"] = read(MATERIALS / "legacy-oil.json")["leveling"]
        document["wet_rework"].pop("pressure_solver")
        document["wet_rework"].pop("buried_optics")
    if scumble:
        document["canvas"]["ground_map"]["tip_transfer"] = "scumble_relief"
    return document


def studio_document(setup, *, leveling=False, scumble=False, legacy=False):
    document = oil_starter(leveling=leveling, scumble=scumble)
    if setup is not None:
        apply_setup(document, setup)
    wet = document["wet_rework"]
    if not (legacy or leveling or "oil_film_response" in document):
        kit = setup or {}
        overrides = kit.get("wet_rework", {})
        document["wet_exchange"] = "sliding_film"
        if "pickup_layers" not in overrides and wet.get("squeeze_routing") not in ("layered-slide", "layered-flow"):
            wet["pickup_layers"] = "surface"
        if wet["pickup_layers"] == "surface" and "drying_clock" not in overrides:
            wet["drying_clock"] = "oil"
        if document.get("palette") == "winton-v1" and "coat_extinction" not in kit:
            document["coat_extinction"] = "finite-oil-v1"
    oil = wet.get("drying_clock") == "oil"
    if oil:
        document["open_seconds"] = runtime.DAY
    document["canvas"]["light"] = runtime.default_surface_light(oil=oil)
    return document


def serve(path, initial, oil=False, oil_fast=False, context=False, checkpoint_mib=None, progress=False, *,
          live_assets=None, live_port=0, live_crop=None, live_metrics=False, live_uhd=False,
          ground_peak_control=False, scumble_relief=False, studio_setup=None):
    if live_uhd and live_assets is None:
        raise ValueError("--live-uhd requires --live-assets")
    automatic = checkpoint_mib is None
    mib = AUTO_CHECKPOINT_MIB if automatic else number(checkpoint_mib, "checkpoint budget in MiB", 0, 16384, True)
    budget = mib * MIB if mib else None
    if (ground_peak_control or scumble_relief) and not oil_fast:
        raise ValueError("--ground-peak-control and --scumble-relief require --oil-fast")
    if studio_setup is not None and initial is not None:
        raise ValueError("choose --setup for a blank studio or --study for a complete saved study")
    create = not path.exists()
    document = read(initial) if initial is not None else None
    if initial is not None and not isinstance(document, dict):
        raise ConfigurationError("The study must be a JSON object", "study", configuration_request("study"))
    studio = oil or oil_fast or studio_setup is not None or (initial is None and create)
    if create and studio:
        document = studio_document(studio_setup, leveling=oil, scumble=scumble_relief)
    session = None
    if create:
        try:
            # A fresh studio's first response renders the blank panel. Context
            # requests stay lazy, and manual checkpoint controls report status.
            if studio and not context and automatic:
                session = Session.create_blank(path, document, checkpoint_budget=budget,
                                               auto_checkpoint=True, progress=progress)
            else:
                new_session(path, document)
        except ConfigurationError:
            raise
        except (KeyError, TypeError, ValueError) as error:
            if initial is not None:
                raise study_rejection(document, error) from error
            raise
        except FileExistsError:
            pass
    if session is None:
        session = Session(path, checkpoint_budget=budget, auto_checkpoint=automatic, progress=progress)
    bridge = None
    try:
        if studio and not create:
            document = studio_document(studio_setup, leveling=oil, scumble=scumble_relief,
                                       legacy=session.config.get("wet_exchange") != "sliding_film")
        if document is not None:
            try:
                requested=config_of(document)
            except (KeyError, TypeError, ValueError) as error:
                if initial is not None:
                    raise study_rejection(document, error) from error
                raise
            if not create and initial is None:
                if "light" not in session.config["canvas"]:
                    requested["canvas"].pop("light", None)
                elif session.config["canvas"]["light"] == runtime.default_surface_light():
                    requested["canvas"]["light"] = session.config["canvas"]["light"]
                if "coat_extinction" not in session.config and "coat_extinction" not in (studio_setup or {}):
                    requested.pop("coat_extinction", None)
            if (oil_fast or studio_setup is not None) and "buried_optics" not in session.config.get("wet_rework", {}):
                # Saved studio journals retain the layer model under which the paint was applied.
                requested["wet_rework"].pop("buried_optics", None)
            if oil or oil_fast:
                saved_ground = session.config["canvas"].get("ground_map", {})
                if session.config.get("wet_exchange") == "receding_contact":
                    requested["wet_exchange"] = "receding_contact"
                if session.config.get("wet_exchange") == "coated_contact":
                    # Explicitly reopening a pre-upgrade oil journal must verify its own starter.
                    ground = requested["canvas"]["ground_map"]
                    original = read(MATERIALS / "legacy-oil.json")["ground_map"]
                    ground.update(height_um_f32le=legacy_scan(), sample_id=original["sample_id"])
                    if ground_peak_control:
                        apply_prepared_peak_control(ground)
                    requested["wet_exchange"] = "coated_contact"
                    requested["wet_rework"].pop("swept_pressure_um")
                for key in ("tip_transfer", "surface_response"):
                    if key == "tip_transfer" and scumble_relief:
                        continue
                    if key not in saved_ground:
                        requested["canvas"]["ground_map"].pop(key)
                if "light_contact" not in session.config.get("brush_feed", {}):
                    requested["brush_feed"].pop("light_contact", None)
            if oil_fast and "pressure_solver" not in session.config.get("wet_rework", {}):
                requested["wet_rework"].pop("pressure_solver")
            if oil and "bundle_contact" not in session.config:
                # The preceding oil starter differs by this setting alone.
                requested.pop("bundle_contact",None)
            if requested!=session.config:
                raise ValueError("requested canvas and brushes differ from the existing session. "
                                 "Reopen without creation options to resume, or choose a new journal path for this setup.")
        if live_assets is not None:
            from .publication import LiveSurface
            bridge = LiveSurface(session, live_assets, live_port, live_crop, metrics=live_metrics, uhd=live_uhd)
            session.on_commit = bridge.committed
            session.set_live_appearance = bridge.set_appearance
            profile = "&profile=uhd" if live_uhd else ""
            print(f"Live surface viewer: {bridge.url}?live=1{profile}", file=sys.stderr, flush=True)
        if context:
            ready = session.context()
        else:
            ready = dict(kernel=NATIVE_ID, **session.handle({"op":"observe"}))
        def send(response):
            if session.checkpoint_status is not None:
                response["checkpoint_status"] = session.checkpoint_status
                session.checkpoint_status = None
            print(encode(response), flush=True)

        send(dict(ok=True, session=str(path.resolve()), discover=dict(op="capabilities"), **ready))
        quit_requested = False
        for line in sys.stdin:
            msg = None
            try:
                msg = json.loads(line)
                if msg == {"op":"quit"}:
                    quit_requested = True
                    break
                response = dict(ok=True, **session.handle(msg))
            except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
                if isinstance(exc, ConfigurationError):
                    response = dict(ok=False, error=exc.cli_message(path), **exc.guidance())
                else:
                    response = discovery.error_reply(msg, exc, session.config)
            send(response)
        # A quit acknowledgement guarantees that the next painter can already
        # use a completed save. EOF also ends a healthy interactive session.
        closed = session.finish()
        if quit_requested:
            print(encode(closed), flush=True)
    finally:
        try:
            if bridge is not None:
                bridge.close()
        finally:
            session.close()


def dispatch():
    p = argparse.ArgumentParser(prog=TOOL_MAP_GUIDE, description=__doc__)
    sub = p.add_subparsers(dest="op",required=True)
    g = sub.add_parser("regrid", help="set the material sampling density of a replayable study")
    g.add_argument("study", type=Path)
    g.add_argument("output", type=Path)
    g.add_argument("--pixels-per-unit", type=int, required=True)
    w = sub.add_parser("weigh",help="read the calibrated wet brush and canvas masses at a revision")
    w.add_argument("study",type=Path)
    w.add_argument("--at",type=int)
    w.add_argument("--crop",nargs=4,type=int,metavar=("X","Y","W","H"),help="also weigh paint on this rectangle")
    carry = sub.add_parser("carry",help="follow paint from the canvas or a brush store through later strokes")
    carry.add_argument("study",type=Path)
    carry.add_argument("--routes",action="store_true",help="break down source paint exchanged over the whole stroke by transfer mechanism")
    carry.add_argument("--after",type=int,required=True,help="mark source paint immediately after this revision")
    carry.add_argument("--at",type=int,help="stop after this revision")
    origin = carry.add_mutually_exclusive_group()
    origin.add_argument("--brush-store",nargs=2,metavar=("BRUSH","STORE"),help="mark one brush store: tip, belly, skin or pocket")
    origin.add_argument("--source",nargs=4,type=int,metavar=("X","Y","W","H"),help="source rectangle, default whole canvas")
    carry.add_argument("--receiver",nargs=4,type=int,metavar=("X","Y","W","H"),help="also track source paint in this rectangle")
    inv=sub.add_parser("inventory",help="read paint in the tip, belly, outer coat and between hairs")
    inv.add_argument("study",type=Path)
    inventory_target = inv.add_mutually_exclusive_group(required=True)
    inventory_target.add_argument("--brush")
    inventory_target.add_argument("--tool")
    inv.add_argument("--at",type=int)
    inv.add_argument("--tip-profile",action="store_true",help="include free-tip recession in micrometers across the ferrule")
    inv.add_argument("--bins",type=int,help="group stores into equal intervals across the ferrule (1–128)")
    r = sub.add_parser("render", help="render a painting journal or exported study to PNG or MP4")
    r.add_argument("study", type=Path, help="SQLite journal or study JSON (plain or gzip)")
    r.add_argument("output", type=Path, help="PNG or a new MP4 (requires FFmpeg with libx264)")
    r.add_argument("--frames",type=Path,help="save the initial canvas and each completed stroke");r.add_argument("--at",type=int)
    r.add_argument("--motion",type=Path,help="record the actual mark within each stroke")
    r.add_argument("--fps", type=int, help="frames per second (60 for MP4, 24 for --motion)")
    r.add_argument("--speed", type=float, help="MP4 brush speed multiplier (default 10)")
    r.add_argument("--window-light", action="store_true", help="light an oil panel from a broad studio window for this render")
    r.add_argument("--light-turn", type=float, default=0, metavar="DEGREES",
                   help="rotate the lamp for a print or sweep it over the finished painting in an MP4 (-360 to 360)")
    r.add_argument("--view-divisor", type=int, default=1, help="resolve each block of material pixels to one output pixel")
    r.add_argument("--film-palette", type=Path, help="render each deposited layer using a fitted two-paint linear RGB calibration")
    texture = sub.add_parser("texture-replay", help="export native color, evolving surface height and directional replay")
    texture.add_argument("source", type=Path, help="a gesture study or painting journal")
    texture.add_argument("bundle", type=Path)
    texture.add_argument("--journal", action="store_true", help="replay the verified history of an existing SQLite journal")
    texture.add_argument("--crop", nargs=4, type=int, metavar=("X", "Y", "W", "H"), required=True)
    texture.add_argument("--after", type=int, default=0, help="begin observing the painting after this revision")
    texture.add_argument("--at", type=int, help="finish after this revision")
    texture.add_argument("--every-ms", type=float, default=100, help="requested capture interval in the native motion")
    texture.add_argument("--light", nargs=3, type=float, metavar=("AZIMUTH", "ELEVATION", "AMBIENT"),
                         help="override the saved light or the current oil finish with a raking light")
    relief_replay.add_cli(sub)
    m = sub.add_parser("measure", help="export paint amount, mobility, occupancy, support and appearance")
    m.add_argument("study", type=Path)
    m.add_argument("bundle", type=Path)
    m.add_argument("--at", type=int, help="stop after this revision")
    m.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    m.add_argument("--trace-ms", type=float, help="also record in-stroke tip positions at this interval")
    m.add_argument("--layers", action="store_true", help="preserve each cell's ordered tagged and untagged paint deposits")
    m.add_argument("--opaque-pair", nargs=2, metavar=("TAGGED","UNTAGGED"),
                   help="add an opaque mixture map using two Winton oils (BU, CR, CY, CB, TW)")
    cards = sub.add_parser("backings", help="measure the same paint on two neutral backings")
    cards.add_argument("study", type=Path)
    cards.add_argument("bundle", type=Path)
    cards.add_argument("--at", type=int, help="stop after this revision")
    cards.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    cards.add_argument("--film-palette",type=Path,help="measure ordered pigment layers under diffuse light")
    cards.add_argument("--dark", type=float, default=0.053, help="dark backing diffuse reflectance, 0–1")
    cards.add_argument("--light", type=float, default=0.75, help="light backing diffuse reflectance, 0–1")
    proof = sub.add_parser("film", help="project ordered deposited paint under D65 light")
    proof.add_argument("bundle",type=Path)
    proof.add_argument("palette",type=Path)
    proof.add_argument("png",type=Path)
    proof.add_argument("--pair",nargs=2,metavar=("TAGGED","UNTAGGED"),required=True)
    proof.add_argument("--passes-per-depth",type=float,help="nominal applications per engine depth unit for a drawdown-based palette")
    proof.add_argument("--order",choices=("deposited","premixed","reversed"),default="deposited")
    proof.add_argument("--ground",default="white",help="backing spectrum from this palette")
    t = sub.add_parser("trace", help="follow individual bristles and material transfers on one saved stroke")
    t.add_argument("study", type=Path)
    t.add_argument("bundle", type=Path)
    t.add_argument("--at", type=int, help="stroke revision, defaults to the last stroke")
    t.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    t.add_argument("--sample-ms", type=float, default=20, help="bristle-state sampling interval")
    orient=sub.add_parser("orient",help="retain a fraction of the stroke’s original in-plane brush rotation")
    orient.add_argument("study",type=Path)
    orient.add_argument("output",type=Path)
    orient.add_argument("--rotation-fraction",type=float,required=True,help="0 holds the initial angle, 1 follows every recorded turn")
    orient.add_argument("--at",type=int,help="stroke revision, defaults to the last stroke")
    turn = sub.add_parser("turn-lift", help="rotate the brush in the canvas plane during its final contact run")
    turn.add_argument("study", type=Path)
    turn.add_argument("output", type=Path)
    turn.add_argument("--degrees", type=float, required=True)
    turn.add_argument("--widths", type=float, required=True)
    turn.add_argument("--at", type=int, help="stroke revision, defaults to the last stroke")
    move = sub.add_parser("move-stroke", help="replay a stroke at a different canvas position")
    move.add_argument("study", type=Path)
    move.add_argument("output", type=Path)
    move.add_argument("--by-widths", type=float, nargs=2, metavar=("RIGHT","DOWN"), required=True,
                      help="horizontal and vertical offsets in nominal brush widths")
    move.add_argument("--at", type=int, help="stroke revision, defaults to the last stroke")
    pressure = sub.add_parser("set-pressure", help="set one stroke's peak and scale its pressure profile")
    pressure.add_argument("study", type=Path)
    pressure.add_argument("output", type=Path)
    pressure.add_argument("--peak", type=float, required=True, help="normalized peak pressure from 0 to 1")
    pressure.add_argument("--at", type=int, help="stroke revision, defaults to the last stroke")
    speed = sub.add_parser("retime", help="change speed within a timed stroke interval")
    speed.add_argument("study", type=Path)
    speed.add_argument("output", type=Path)
    speed.add_argument("--start-ms", type=float, required=True, help="start on the original stroke clock")
    speed.add_argument("--end-ms", type=float, required=True, help="end on the original stroke clock")
    speed.add_argument("--speed", type=float, required=True, help="speed multiplier, 0.5 takes twice as long")
    speed.add_argument("--at", type=int, help="stroke revision, defaults to the last stroke")
    shape=sub.add_parser("shape-lift",help="reshape pressure and speed during the last timed release")
    shape.add_argument("study",type=Path)
    shape.add_argument("output",type=Path)
    shape.add_argument("--last-ms",type=float,required=True,help="duration ending at the last commanded lift-off")
    shape.add_argument("--speed", type=float, default=argparse.SUPPRESS,
                       help="release speed multiplier, 2 takes half as long")
    shape.add_argument("--hold-fraction", type=float, default=argparse.SUPPRESS,
                       help="hold starting pressure for this fraction of the interval, then complete the release")
    shape.add_argument("--exponent", type=float, default=argparse.SUPPRESS,
                       help="below 1 holds pressure longer, above 1 releases earlier")
    shape.add_argument("--at",type=int,help="stroke revision, defaults to the last stroke")
    taper=sub.add_parser("taper",help="ease the final contact pressure over a distance in brush widths")
    taper.add_argument("study",type=Path)
    taper.add_argument("output",type=Path)
    taper.add_argument("--widths",type=float,required=True)
    taper.add_argument("--from-pressure", type=float, default=argparse.SUPPRESS,
                       help="normalized pressure ceiling at the start of the lift")
    taper.add_argument("--at",type=int,help="stroke revision, defaults to the last stroke")
    q = sub.add_parser("resample", help="prepare timed stroke gestures on a common clock for replay")
    q.add_argument("study", type=Path)
    q.add_argument("output", type=Path)
    q.add_argument("--hz", type=float, default=120, help="sampling clock for timed handle poses")
    s=sub.add_parser("serve",help="receive artist actions on stdin as JSON lines",
                     epilog='Send one JSON request per line. With --context, use the opening discover request '
                            'for journal-specific operations and examples. Send {"op":"capabilities"} for '
                            'the saved tool setup and fresh-study choices.')
    s.add_argument("session",type=Path)
    start=s.add_mutually_exclusive_group()
    start.add_argument("--study",type=Path,help="start with a saved study and its strokes")
    start.add_argument("--oil",action="store_true",help="start a blank oil panel with resting capillary leveling")
    start.add_argument("--oil-fast",action="store_true",help="select the stock blank setup with resting capillary leveling disabled (default)")
    s.add_argument("--setup", metavar="JSON_OR_FILE",
                   help="choose a blank studio canvas, named brushes, brush_heads, brush_profiles, brush_blend, brush_tint or tools")
    s.add_argument("--ground-peak-control", action="store_true",
                   help=argparse.SUPPRESS)
    s.add_argument("--scumble-relief", action="store_true",
                   help="with --oil-fast, favor local rises when releasing a lightly supplied tip")
    s.add_argument("--context", action="store_true", help="start with journal context instead of rendering a preview")
    s.add_argument("--checkpoint-mib", nargs="?", const=2048, type=int,
                   help=f"set a manual checkpoint budget (2048 MiB with no value, 0 disables). "
                        f"By default, cleanly closing a session after {AUTO_CHECKPOINT_SECONDS:g} seconds of "
                        f"uncached paint work saves one local checkpoint up to {AUTO_CHECKPOINT_MIB} MiB")
    s.add_argument("--progress", action="store_true", help="report cold replay and checkpoint work on stderr")
    s.add_argument("--live-assets", type=Path, help="publish a read-only live surface with this viewer asset directory")
    s.add_argument("--live-port", type=int, default=0, help="localhost viewer port (default: choose a free port)")
    s.add_argument("--live-crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"),
                   help="publish a rectangle in native canvas pixels when the full view exceeds live viewer limits")
    s.add_argument("--live-uhd", action="store_true",
                   help="opt in to an experimental texture-only live view up to 8,294,400 native sites")
    s.add_argument("--live-metrics", action="store_true", help="report live extraction, encoding and delivery on stderr")
    c = sub.add_parser("context", help="read saved setup, recent actions and one exact action without rendering")
    c.add_argument("session", type=Path)
    c.add_argument("--action", type=int, help="include the exact action and its parent at this revision")
    caps = sub.add_parser("capabilities", help="inspect materials, tools and operations without replay",
                          description="Read the tool map as JSON. Use --help on the main command to see all commands.")
    caps.add_argument("session", type=Path, nargs="?", help="also show the setup of this existing journal")
    caps.add_argument("--operation", help="show the request and controls for one painting operation")
    implement = caps.add_mutually_exclusive_group()
    implement.add_argument("--brush", help="look up a brush by its saved name")
    implement.add_argument("--tool", help="look up a wet tool by its saved name")
    caps.add_argument("--configuration", help="describe creation settings for a fresh painting (setup or study)")
    caps.add_argument("--field", help="focus on a field path in the selected configuration")
    revise = sub.add_parser("revise-stroke", help="fork, edit one stroke, replay later actions and compare native crops")
    revise.add_argument("session", type=Path)
    revise.add_argument("destination", type=Path, help="new directory for the edited journal and comparison")
    revise.add_argument("--at", required=True, type=int, help="revision of the stroke to edit")
    edits = revise.add_mutually_exclusive_group(required=True)
    edits.add_argument("--edit", help="JSON stroke editor request with the op and its parameters")
    edits.add_argument("--edit-file", type=Path, help="read the stroke editor request from a JSON file")
    revise.add_argument("--crop", required=True, nargs=4, type=int, metavar=("X","Y","W","H"))
    revise.add_argument("--if-revision-id", help="require this journal head digest")
    revise.add_argument("--full", action="store_true", help="also save both finished paintings at native size")
    revise.add_argument("--progress", action="store_true", help="report each replay's progress on stderr")
    group = sub.add_parser("revise-strokes", help="replay one coordinated edit of several saved gestures")
    group.add_argument("session", type=Path)
    group.add_argument("destination", type=Path, help="new directory for the edited journal and comparison")
    group.add_argument("--edits-file", required=True, type=Path, help="array of objects with at and edit fields")
    group.add_argument("--crop", required=True, nargs=4, type=int, metavar=("X","Y","W","H"))
    group.add_argument("--guard-crop", action="append", default=[], nargs=4, type=int, metavar=("X","Y","W","H"),
                       help="compare exact RGB, amount and mapped free height at the finished head")
    group.add_argument("--if-revision-id", help="require this journal head digest")
    group.add_argument("--full", action="store_true", help="also save both finished paintings at native size")
    group.add_argument("--progress", action="store_true", help="report each replay's progress on stderr")
    f=sub.add_parser("fork",help="branch a saved painting at a revision");f.add_argument("session",type=Path);f.add_argument("revision",type=int);f.add_argument("destination",type=Path)
    x = sub.add_parser("export", help="export a replayable document")
    x.add_argument("session", type=Path)
    x.add_argument("study", type=Path, help="destination study, compressed when its name ends in .gz")
    x.add_argument("--at", type=int)
    sub.add_parser("build",help="compile the bundled C++ kernel for this computer")
    a=p.parse_args()
    if a.op in BRUSH_STROKE_EDITORS:
        if a.study.resolve() == a.output.resolve():
            raise ValueError("use a separate destination for the revised study")
        doc = open_painting(a.study).document
        actions = doc.get("actions", [])
        at = select_stroke(actions, a.at)
        request = {key: value for key, value in vars(a).items() if key not in ("study", "output", "at")}
        actions[at - 1], readings = calculate_stroke_edit(actions[at - 1], config_of(doc), request)
        write_study(a.output, encode(doc))
        print(encode(dict(study=str(a.output.resolve()), revision=at, **readings)))
    elif a.op=="regrid":
        if a.study.resolve()==a.output.resolve():
            raise ValueError("use a separate destination for the regridded study")
        doc = regrid(open_painting(a.study).document, a.pixels_per_unit)
        write_study(a.output, encode(doc))
        print(encode(dict(study=str(a.output.resolve()), pixels_per_unit=a.pixels_per_unit,
                          width=doc["canvas"]["width"], height=doc["canvas"]["height"])))
    elif a.op=="resample":
        if a.study.resolve()==a.output.resolve():
            raise ValueError("use a separate destination for the prepared study")
        doc,receipt=prepare_study(open_painting(a.study).document,a.hz)
        write_study(a.output, encode(doc))
        print(encode(dict(study=str(a.output.resolve()),**receipt)))
    elif a.op=="weigh":
        print(encode(weigh_study(open_painting(a.study, a.at), crop=a.crop)))
    elif a.op=="carry":
        print(encode(carry_study(open_painting(a.study, a.at), a.after, source=a.source, receiver=a.receiver, routes=a.routes,brush_store=a.brush_store)))
    elif a.op=="inventory":
        print(encode(weigh_study(open_painting(a.study, a.at), a.brush,a.bins,tip_profile=a.tip_profile,tool=a.tool)))
    elif a.op=="render":
        if a.study.resolve()==a.output.resolve() or (a.film_palette and a.film_palette.resolve()==a.output.resolve()):
            raise ValueError("use a separate destination for the rendered image or video")
        print(encode(render(a.study, a.output, a.frames, a.at, a.motion, a.fps, a.film_palette, a.view_divisor,
                            speed=a.speed, light_turn=a.light_turn, window_light=a.window_light,
                            progress=sys.stderr.isatty() or a.output.suffix.lower() == ".mp4")))
    elif a.op == "texture-replay":
        lamp = dict(zip(("azimuth_deg", "elevation_deg", "ambient"), a.light)) if a.light is not None else None
        print(encode(replay_texture(a.source, a.bundle, a.journal, a.after, a.at, a.crop, a.every_ms, lamp)))
    elif a.op == "relief-replay":
        if a.relief_op == "capture":
            detail = [(int(start), int(end), float(ms)) for start, end, ms in a.detail]
            interval = a.every_ms if a.every_ms is not None else (12 if a.record_brush else 100)
            print(encode(capture_relief(a.source, a.output, a.after, a.at, a.crop, interval,
                                        require_journal=a.journal, codec=a.codec, detail=detail,
                                        record_brush=a.record_brush,
                                        brush_samples=12 if a.record_brush and a.every_ms is None else 0)))
        elif (a.relief_op in ("render", "still") and a.artist_view and a.source.is_file()
              and (runtime.is_sqlite(a.source) or a.source.name.lower().endswith((".json", ".json.gz")))):
            relief_replay.render(a, record=capture_relief)
        else:
            relief_replay.render(a)
    elif a.op == "measure":
        if a.study.resolve() == a.bundle.resolve():
            raise ValueError("use a separate destination for the measurement")
        print(encode(measure(open_painting(a.study, a.at), a.bundle, crop=a.crop, trace_ms=a.trace_ms,
                             opaque_pair=a.opaque_pair, layers=a.layers)))
    elif a.op == "film":
        print(encode(finite_film.project(a.bundle,a.palette,a.png,a.pair,a.passes_per_depth,a.order,a.ground)))
    elif a.op == "backings":
        if a.study.resolve() == a.bundle.resolve() or (a.film_palette and a.film_palette.resolve()==a.bundle.resolve()):
            raise ValueError("use a separate destination for the optical measurement")
        palette = encode(read(a.film_palette)).encode() if a.film_palette else None
        print(encode(backing_study(open_painting(a.study, a.at), a.bundle, a.at, a.crop, a.dark, a.light, film_palette=palette)))
    elif a.op == "trace":
        if a.study.resolve() == a.bundle.resolve():
            raise ValueError("use a separate destination for the transfer trace")
        print(encode(trace_study(open_painting(a.study, a.at), a.bundle, a.at, a.crop, a.sample_ms)))
    elif a.op=="serve":
        setup = None
        if a.setup is not None:
            try:
                setup = json.loads(a.setup) if a.setup.lstrip().startswith(("{", "[")) else read(Path(a.setup))
                if not isinstance(setup, dict):
                    raise ValueError("--setup needs a JSON object")
            except (ValueError, OSError) as error:
                raise ConfigurationError(str(error), "setup", configuration_request("setup")) from error
        try:
            serve(a.session,a.study,a.oil,a.oil_fast,a.context,a.checkpoint_mib,a.progress,
                  live_assets=a.live_assets, live_port=a.live_port, live_crop=a.live_crop, live_metrics=a.live_metrics, live_uhd=a.live_uhd,
                  ground_peak_control=a.ground_peak_control, scumble_relief=a.scumble_relief, studio_setup=setup)
        except (KeyError, TypeError, ValueError) as error:
            if setup is not None:
                rejection = setup_rejection(setup, studio_document(None, leveling=a.oil), error)
                if rejection is not None:
                    raise rejection from error
            raise
    elif a.op=="context":
        with closing(Session(a.session, read_only=True)) as session:
            print(encode(session.context(a.action)))
    elif a.op=="capabilities":
        selectors = dict(operation=a.operation, brush=a.brush, tool=a.tool, configuration=a.configuration, field=a.field)
        try:
            if a.session is None:
                result = capabilities(**selectors)
            else:
                with closing(connect(a.session, read_only=True)) as db:
                    result = capabilities(*load_meta(db), **selectors)
        except (ConfigurationError, discovery.DiscoveryError) as exc:
            raise ValueError(exc.cli_message(a.session)) from exc
        print(encode(result))
    elif a.op=="revise-stroke":
        edit = read(a.edit_file) if a.edit_file else json.loads(a.edit)
        print(encode(revise_stroke(a.session, a.destination, a.at, edit, a.crop, a.if_revision_id,
                                   full=a.full, progress=a.progress)))
    elif a.op=="revise-strokes":
        print(encode(revise_strokes(a.session, a.destination, read(a.edits_file), a.crop, a.if_revision_id,
                                    full=a.full, progress=a.progress, guard_crops=a.guard_crop)))
    elif a.op=="fork":
        print(encode(fork(a.session,a.revision,a.destination)))
    elif a.op=="export":
        if not a.session.is_file():
            raise ValueError("session does not exist")
        if a.session.resolve()==a.study.resolve():
            raise ValueError("use a separate destination for the exported study")
        with closing(connect(a.session, read_only=True)) as db:
            painting = read_history(db, a.at)
        write_study(a.study, json.dumps(painting.document, indent=2, allow_nan=False))
        print(encode(dict(study=str(a.study.resolve()), revision=painting.revision, history_engine=painting.engine)))
    else:
        path=ROOT/"bin"/native_name()
        compile_native(path)
        print(encode(dict(kernel=str(path),id=NATIVE_ID)))


def main() -> None:
    try:
        dispatch()
    except (ValueError, KeyError, TypeError, RuntimeError, OSError, sqlite3.Error) as error:
        raise SystemExit(str(error)) from None
