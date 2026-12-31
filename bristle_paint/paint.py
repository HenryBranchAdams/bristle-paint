"""Author and reopen Bristle oil paintings. Each gesture is an ordinary journal edit."""
from __future__ import annotations

from collections.abc import Generator, Mapping, Sequence
from contextlib import AbstractContextManager, closing, contextmanager
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory

from . import engine as runtime
from .brush_path import MAX_PATH_POSES
from .engine import (BRUSH_HEADS as BRUSH_HEADS, atomic_write, check_position, check_tool_load, check_wait,
                     dry_time, glaze_absorption, glaze_path, number, oil_clock, png, wait_seconds)
from .film_view import turned_light
from .painting import AUTO_CHECKPOINT_MIB, MIB, Session, fork, studio_document
from .stroke_edit import expand_stroke_path

Point = tuple[float, float]
Brush = float | tuple[float, str]
Paint = str | Mapping[str, float]
Control = float | Sequence[float]


def _travel(value: Control, name: str) -> float | list[list[float]]:
    if not isinstance(value, Sequence):
        return value
    if not 2 <= len(value) <= MAX_PATH_POSES:
        raise ValueError(f"give one {name} or 2 to {MAX_PATH_POSES} values")
    return [[i / (len(value) - 1), v] for i, v in enumerate(value)]


class Panel:
    """An open journal. Each stroke, including its optional load, commits as a unit."""

    def __init__(self, session: Session):
        self._session = session

    @property
    def revision(self) -> int:
        """The last saved action. A load and stroke count as two actions."""
        return self._session.revision

    def _select(self, name: str | None) -> dict[str, str]:
        engine = self._session.engine
        if name is None:
            name = engine.default_brush
        if name in engine.tools:
            return {"tool": name}
        if name in engine.brushes:
            return {"brush": name}
        raise ValueError(f"unknown brush {name!r}")

    def wipe(self, brush: str) -> int:
        """Empty a brush or tool. The next pass starts clean."""
        return self._session.append(dict(op="wipe", **self._select(brush)))

    def stroke(
        self, *points: Point, brush: str | None = None, color: Paint | tuple[Paint, Paint] | None = None,
        amount: float | None = None, medium: float | None = None, pressure: Control = (.08, .68, .55, .03),
        ms: float | None = None, turn: Control = 0., lean: Control = 0.,
    ) -> int:
        """Follow a smooth curve. Omit color to reuse the paint on the brush.
        Without a brush name, use "flat" if present, else the first sorted brush name.

        Use a #rrggbb color, or parts by weight such as {"yellow": 3,
        "blue": 1} on a Winton panel. A pair loads opposite sides of a
        clean brush. On a flat moving right without a turn, the first
        color runs along the top. Set ms for the duration in milliseconds.

        Medium is the clear fraction of the fresh load by volume. Try .5
        for half the pigment at the same thickness, or 1 for clear oil.
        Amount and pressure range from 0 to 1. Turn rotates a flat, fan or
        tool across its path (−180 to 180 degrees). Other heads steer
        themselves. Lean shifts contact toward one edge (−1 to 1).
        Pressure, turn and lean each take a number or a sequence at equal
        fractions of travel. Try turn=(0, 90) to roll a flat onto its edge.
        """
        if len(points) < 2:
            raise ValueError("a moving stroke needs at least two points")
        selected = self._select(brush)
        if ms is None:
            length = sum(dist(a, b) for a, b in zip(points, points[1:]))
            ms = max(25., length * 2)
        path = dict(smooth=[list(p) for p in points], duration_ms=ms, pressure=_travel(pressure, "pressure"),
                    ferrule_offset_deg=_travel(turn, "turn"), lean=_travel(lean, "lean"))
        gesture = expand_stroke_path(dict(op="stroke", path=path, **selected))
        # Validate the curve before its load changes any live paint. Rolling
        # back a gesture that has begun can require replaying the whole panel.
        engine = self._session.engine
        for row in gesture["points"]:
            check_position(row[1], row[2], engine.width, engine.height)
        if color is None:
            if medium is not None:
                raise ValueError("medium needs a fresh color")
            if amount is not None:
                raise ValueError("amount needs a fresh color")
            return self._session.append(gesture)
        if "tool" in selected:
            check_tool_load(engine.config["tools"][selected["tool"]])
        load: dict[str, object] = dict(op="load", **selected)
        if amount is not None:
            load["amount"] = number(amount, "amount", 0, 1)
        if medium is not None:
            if not oil_clock(engine.config):
                raise ValueError("clear medium needs the oil drying clock")
            load["medium"] = medium

        def checked(paint: Paint) -> str | dict[str, float]:
            value = dict(paint) if isinstance(paint, Mapping) else paint
            engine.load_color(value, medium=load.get("medium", 0))
            return value

        if isinstance(color, tuple):
            if len(color) != 2 or "brush" not in selected:
                raise ValueError("a split load needs a brush and exactly two colors")
            # Complementary coverage keeps the dose constant across the join.
            # Replacing paint twice would wipe part of the first color away.
            load.update(mode="topup", feather=.2)
            return self._session.append(
                dict(op="wipe", **selected),
                dict(load, color=checked(color[0]), range=[0, .5]),
                dict(load, color=checked(color[1]), range=[.5, 1]),
                gesture,
            )
        return self._session.append(dict(load, color=checked(color)), gesture)

    def glaze(self, *points: Point, width: float, color: str, opacity: float = .12) -> int:
        """Tint a strip of the finished painting without disturbing its relief.

        Join the points with straight segments. Width is in pixels, with soft
        edges. A pass coats each spot once. Further passes deepen the color.
        Call dry() to set it. On the oil clock a long wait sets it too.
        """
        path = [list(p) for p in points]
        glaze_path(path, width, self._session.engine.config["canvas"])
        glaze_absorption(color, opacity)
        return self._session.append(dict(op="glaze", points=path,
                                         width=width, thickness_um=14, color=color, opacity=opacity))

    def wait(self, seconds: float) -> int:
        """Advance the painting clock. On a new panel 86400 seconds is one day."""
        return self._session.append(dict(op="wait", seconds=wait_seconds(seconds, self._session.engine.config)))

    def dry(self) -> int:
        """Set the whole panel before painting over it.

        A glaze loses its gloss and leaves its color in the dry paint below.
        Brushes retain their paint. Use wait(seconds) for partial drying.
        """
        seconds = dry_time(self._session.engine.config)
        check_wait(self._session.engine.config, seconds, True)
        return self._session.append(dict(op="wait", seconds=seconds, set_glaze=True))

    def fork(self, path: str | Path | None = None, *, at: int | None = None) -> AbstractContextManager[Panel]:
        """Try a change in 'with panel.fork() as study'. Render proofs before leaving.

        Pass a path to save a permanent copy, even without entering the block.
        """
        revision = self.revision if at is None else at
        if path is None:
            return _study(self._session, revision)
        journal = Path(path).absolute()
        fork(self._session.path, revision, journal)
        return _open(journal, self._session)

    def plate(self, crop=None):
        """Freeze a journal's physical relief and albedo for independent relighting."""
        from .plate import Plate
        return Plate._legacy(self._session.engine, crop)

    def render(
        self, path: str | Path, *, crop: tuple[int, int, int, int] | None = None, light_turn: float = 0.,
        window_light: bool = False,
    ) -> None:
        """Save a PNG. A crop is (left, top, width, height) in canvas pixels.

        Use window_light=True for a broad studio reflection. Turn the
        selected light from its starting direction by −360 to 360 degrees
        for this print only. A half turn reveals the other side of each ridge.
        """
        engine = self._session.engine
        lamp = turned_light(runtime.window_light() if window_light else engine.current_light(), light_turn)
        atomic_write(Path(path), png(engine.pixels(crop, light=lamp)))


def resume(path: str | Path) -> AbstractContextManager[Panel]:
    """Continue a saved journal. Opening a missing file is an error."""
    return _open(Path(path))


@contextmanager
def _study(source: Session, revision: int) -> Generator[Panel, None, None]:
    with TemporaryDirectory(prefix="bristle-study-") as folder:
        journal = Path(folder) / "panel.sqlite"
        fork(source.path, revision, journal)
        with _open(journal, source, checkpoint=False) as study:
            yield study


@contextmanager
def _open(journal: Path, source: Session | None = None, *, checkpoint: bool = True,
          blank: dict | None = None) -> Generator[Panel, None, None]:
    budget = AUTO_CHECKPOINT_MIB * MIB
    if blank is None:
        if not journal.is_file():
            raise FileNotFoundError(journal)
        panel = Session(journal, auto_checkpoint=checkpoint, checkpoint_budget=budget)
    else:
        panel = Session.create_blank(journal, blank, auto_checkpoint=checkpoint, checkpoint_budget=budget)
    with closing(panel) as session:
        session.sync(source=source)
        yield Panel(session)
        session.finish()


@contextmanager
def create(
    path: str | Path, width: int, height: int, *, paper: str = "#f1e9d9",
    brushes: Mapping[str, Brush] | None = None, palette: str | None = None, window_light: bool = False,
) -> Generator[Panel, None, None]:
    """Start a new cotton panel. An existing painting is never replaced.

    Each named brush takes a width in pixels, or (width, head) for a shaped
    tuft, for example {"flat": 32, "point": (6, "round-v3")}. See BRUSH_HEADS.
    Alongside a brush, add (width, "knife") for a flexible palette knife
    or (width, "card") for a rigid edge. Try pressure=.9 to spread color.
    A "sponge" picks up and prints color. A "pad" only lifts wet paint.

    Set window_light=True to save the broad window as the panel light.
    Set palette="winton-v1" to carry red, yellow, blue, umber and white
    through wet mixtures and translucent layers. Paper and glazes take
    #rrggbb colors. Use wait(86400) for a day or dry() for a set surface.
    """
    setup: dict[str, object] = dict(canvas=dict(width=width, height=height, paper=paper))
    if palette is not None:
        setup["palette"] = palette
    if brushes is not None:
        widths: dict[str, float] = {}
        heads: dict[str, str] = {}
        tools = {}
        for name, item in brushes.items():
            if not isinstance(item, tuple):
                widths[name] = item
                continue
            size, head = item
            if head not in ("pad", "sponge", "knife", "card"):
                widths[name], heads[name] = size, head
                continue
            span = number(size, f"{head} size", 1, 256)
            # Room for a film one paint unit deep along a 192-pixel pull.
            tool = dict(kind=head, width=span, depth=max(1., .36 * span), capacity=192 * span)
            if head == "pad":
                tool.update(depth=span, pickup_allocation="proportional")
            elif head in ("knife", "card"):
                tool.update(kind="knife", profile="card" if head == "card" else "compliant_edge")
            tools[name] = tool
        if tools and not widths:
            raise ValueError("include a brush alongside the wet tools")
        setup["brushes"] = widths
        if heads:
            setup["brush_heads"] = heads
        if tools:
            setup["tools"] = tools
    document = studio_document(setup)
    # One brush unit per sample keeps fine hairs distinct on a small panel.
    # Keep the physical pitch of the cotton scan and every saved journal intact.
    canvas = document["canvas"]
    if window_light:
        canvas["light"] = runtime.window_light()
    canvas["pixels_per_unit"] = 1
    ground = canvas["ground_map"]
    ground["mm_per_unit"] = ground["pitch_mm"][0]
    with _open(Path(path), blank=document) as panel:
        yield panel
