"""Offline check of relative inline links in the explicit agent entrypoint scope.

SCOPE lists the checked documents. Relative inline links and images must point
to tracked files or directories. Markdown anchors use plain ATX headings with
punctuation removed and numeric suffixes for duplicates. The checker ignores
top-level fenced/indented examples, single-line inline code and HTML comments.
Reference links, link titles, nested labels, nested/escaped parentheses,
multiline links, blockquoted fences, formatted/Setext headings and HTML IDs
are outside the supported subset.

External and site-root URLs, ignored untracked outputs and non-Markdown
anchors report SKIP. A missing target or unmatched supported anchor fails
with its source line. Exit codes are 0 for no failures (possibly with skips),
1 for broken links and 2 for an incomplete check.
"""
from pathlib import Path
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit


SCOPE = (
    "AGENTS.md", "README.md", "CONTRIBUTING.md",
    ".agents/skills/bristle-paint/SKILL.md",
    ".agents/skills/bristle-finish/SKILL.md",
    ".agents/skills/bristle-replay/SKILL.md",
    ".agents/skills/bristle-evaluate/SKILL.md",
    ".github/pull_request_template.md", "evaluation/README.md",
)
LINK = re.compile(r"(?<!\\)!?\[[^\]\n]*\]\((<[^>\n]*>|[^()\s]*)\)")
CODE = re.compile(r"(?<!`)(`+)(?!`)(.*?)(?<!`)\1(?!`)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def prose_lines(text):
    fence, comment = None, False
    for number, line in enumerate(text.splitlines(), 1):
        if fence:
            match = FENCE.match(line)
            if match and match[1][0] == fence[0] and len(match[1]) >= fence[1] and not match[2].strip():
                fence = None
            continue
        if not comment and line.startswith(("    ", "\t")):
            continue
        if comment:
            end = line.find("-->")
            if end < 0:
                continue
            line, comment = " " * (end + 3) + line[end + 3:], False
        while True:
            start = CODE.sub(lambda m: " " * len(m[0]), line).find("<!--")
            if start < 0:
                break
            end = line.find("-->", start + 4)
            if end < 0:
                line, comment = line[:start], True
                break
            line = line[:start] + " " * (end + 3 - start) + line[end + 3:]
        match = FENCE.match(line)
        if match:
            fence = (match[1][0], len(match[1]))
        else:
            yield number, line


def anchors(text):
    used = set()
    for _, line in prose_lines(text):
        match = re.match(r"^ {0,3}#{1,6}\s+(.+?)\s*$", line)
        if not match:
            continue
        title = re.sub(r"\s+#+$", "", match[1])
        if any(char in title for char in "`*_[]<>"):
            continue  # Formatted headings and HTML IDs are outside this subset.
        slug = re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
        candidate, suffix = slug, 0
        while candidate in used:
            suffix += 1
            candidate = f"{slug}-{suffix}"
        used.add(candidate)
    return used


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], text=True, capture_output=True, check=True).stdout


def check(root, scope=SCOPE, stream=None):
    root = Path(root).resolve()
    stream = sys.stdout if stream is None else stream
    tracked = set(git(root, "ls-files", "-z").split("\0")) - {""}
    counts = {"checked": 0, "skipped": 0, "failed": 0}

    def report(status, source, line, target, reason):
        counts["failed" if status == "FAIL" else "skipped"] += 1
        print(f"{status} {source}:{line}: {target!r}: {reason}", file=stream)

    for source in scope:
        doc = root / source
        if source not in tracked or not doc.is_file():
            report("FAIL", source, 1, source, "scoped document must exist and be tracked")
            continue
        for line, prose in prose_lines(doc.read_text(encoding="utf-8")):
            for match in LINK.finditer(CODE.sub("", prose)):
                target = match[1].removeprefix("<").removesuffix(">")
                if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", target) or target.startswith("//"):
                    report("SKIP", source, line, target, "external URL; no network check")
                    continue
                if target.startswith("/"):
                    report("SKIP", source, line, target, "site-root URL; not repository-relative")
                    continue
                url = urlsplit(target)
                name = posixpath.normpath(posixpath.join(posixpath.dirname(source), unquote(url.path))) if url.path else source
                path = root / name
                if not path.resolve().is_relative_to(root):
                    report("FAIL", source, line, target, "target escapes repository; use a repository-relative path")
                    continue
                is_tracked = name in tracked or name == "." or any(p.startswith(name.rstrip("/") + "/") for p in tracked)
                if not is_tracked:
                    ignored = subprocess.run(["git", "-C", str(root), "check-ignore", "--no-index", "-q", "--", name])
                    if ignored.returncode == 0:
                        report("SKIP", source, line, target, "ignored, untracked output; not validated")
                        continue
                    if ignored.returncode != 1:
                        raise subprocess.CalledProcessError(ignored.returncode, ignored.args)
                    report("FAIL", source, line, target, "missing or untracked target; fix link or track the target")
                elif not path.exists():
                    report("FAIL", source, line, target, "tracked target is missing; restore it or fix the link")
                elif url.fragment and (not path.is_file() or path.suffix.lower() != ".md"):
                    report("SKIP", source, line, target, "path exists; anchors supported only in Markdown files")
                elif url.fragment and unquote(url.fragment) not in anchors(path.read_text(encoding="utf-8")):
                    report("FAIL", source, line, target, "anchor not found among plain ATX headings; fix anchor or heading syntax")
                else:
                    counts["checked"] += 1
    status = "FAIL" if counts["failed"] else "PASS"
    print(f"Agent links: {status}; {len(scope)} scoped docs; {counts['checked']} checked, "
          f"{counts['skipped']} skipped, {counts['failed']} failed (inline links only).", file=stream)
    return int(bool(counts["failed"]))


if __name__ == "__main__":
    try:
        raise SystemExit(check(Path(__file__).resolve().parents[1]))
    except (OSError, UnicodeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"ERROR: agent link check incomplete: {error}", file=sys.stderr)
        raise SystemExit(2)
