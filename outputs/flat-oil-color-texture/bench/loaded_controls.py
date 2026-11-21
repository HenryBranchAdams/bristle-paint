"""Switch only the native coating law between the two frozen transport kernels."""
import argparse
import hashlib
import sys
import tempfile
from pathlib import Path

from loaded_reference import OUT, PROTOCOL, ROOT, archive, fitted, save
from loaded_replay import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", choices=("color-only", "transfer-only"))
    args = parser.parse_args()
    before = ROOT.parent / "flat-oil-microrelief/agent"
    after = ROOT / "agent"
    transport, optics = (before, after) if args.control == "color-only" else (after, before)
    marker = "    Color coat(Color under, Color paint, float amount, float film = 0) const {"
    end = "\n};\nconst Tables optics;"

    def parts(directory):
        source = (directory / "src/bristle.cpp").read_text()
        assert source.count(marker) == source.count(end) == 1
        prefix, body = source.split(marker)
        coat, suffix = body.split(end)
        return prefix, marker + coat, end + suffix

    front, _, back = parts(transport)
    _, coat, _ = parts(optics)
    code = (front + coat + back).encode()
    with tempfile.TemporaryDirectory(prefix="flat-oil-control-") as path:
        root = Path(path)
        (root / "src").mkdir()
        (root / "src/bristle.cpp").write_bytes(code)
        for header in (transport / "src").glob("*.hpp"):
            assert header.read_bytes() == (optics / "src" / header.name).read_bytes()
            (root / "src" / header.name).write_bytes(header.read_bytes())
        binding = (transport / "engine.py").read_bytes()
        assert binding == (optics / "engine.py").read_bytes()
        (root / "engine.py").write_bytes(binding)
        sys.path.insert(0, str(root))
        import engine
        assert engine.ROOT == root.resolve() and engine.NATIVE_ID not in PROTOCOL["versions"].values()
        fit = fitted()
        save(OUT / args.control / "build.json", dict(kernel=engine.NATIVE_ID, cpp_sha256=hashlib.sha256(code).hexdigest(),
             transport=str(transport.relative_to(ROOT.parent)), optics=str(optics.relative_to(ROOT.parent))))
        with archive() as z:
            for index in fit["reserved_ids"]:
                run(engine, z, index, 2, args.control, fit)
        print(f"{args.control} finished {len(fit['reserved_ids'])} strokes at 2x")


if __name__ == "__main__":
    main()
