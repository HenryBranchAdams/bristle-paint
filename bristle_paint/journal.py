"""SQLite journal creation and export, independent of live painting sessions."""
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import uuid

from .engine import ENGINE_ID, config_of, encode, number


_DIGEST_CHUNK = 256 * 1024


@contextmanager
def new_database(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent,prefix="."+path.name+".")
    os.close(fd)
    db = connect(temporary)
    try:
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
        db.close()
        # Publish the complete closed database only if no other writer has claimed this path.
        os.link(temporary,path)
    finally:
        db.close()
        Path(temporary).unlink(missing_ok=True)


def connect(path, *, read_only=False):
    source = path.resolve().as_uri() + "?mode=ro" if read_only else str(path)
    db = sqlite3.connect(source, timeout=30, isolation_level=None, uri=read_only)
    db.row_factory = sqlite3.Row
    return db


def setup(db, document, history_engine=ENGINE_ID):
    setup_config(db, config_of(document), history_engine)


def setup_config(db, config, history_engine=ENGINE_ID):
    """Store a validated engine configuration and return its exact JSON for the root digest."""
    encoded = encode(config)
    db.execute("CREATE TABLE meta (config TEXT NOT NULL, engine TEXT NOT NULL, identity TEXT NOT NULL)")
    db.execute("CREATE TABLE events (rev INTEGER PRIMARY KEY, request TEXT UNIQUE NOT NULL, action TEXT NOT NULL, stats TEXT NOT NULL, digest TEXT NOT NULL)")
    db.execute("INSERT INTO meta VALUES (?,?,?)", (encoded, history_engine, uuid.uuid4().hex))
    return encoded


def revision_id(parent, content):
    # A scanned ground can add tens of MiB to the root. Feed the same UTF-8
    # bytes in pieces instead of holding both a joined string and its encoding.
    if isinstance(content, str) and len(content) > _DIGEST_CHUNK:
        digest = hashlib.sha256((parent + "\n").encode())
        for start in range(0, len(content), _DIGEST_CHUNK):
            digest.update(content[start:start + _DIGEST_CHUNK].encode())
        return digest.hexdigest()
    return hashlib.sha256((parent+"\n"+content).encode()).hexdigest()


def verified_events(rows, start, digest):
    for expected, row in enumerate(rows, start+1):
        digest = revision_id(digest, row["action"])
        if row["rev"] != expected or digest != row["digest"]:
            raise ValueError("stored gesture history failed its revision check")
        yield row


def head(db):
    return db.execute("SELECT coalesce(max(rev),0) FROM events").fetchone()[0]


def reject_json_constant(token):
    raise ValueError(f"unexpected JSON constant {token}")


def verified_prefix(db: sqlite3.Connection, end: int, root: str):
    """Check the exact stored text, even when a historical writer formatted JSON differently."""
    rows = db.execute("SELECT * FROM events WHERE rev<=? ORDER BY rev", (end,))
    # Supplying parse_constant to json.loads rebuilds its decoder for every gesture.
    decoder = json.JSONDecoder(parse_constant=reject_json_constant)
    last = 0
    for row in verified_events(rows, 0, root):
        last = row["rev"]
        try:
            text = row["action"]
            # json.loads provides a specific error for a leading byte order mark.
            if text.startswith("\ufeff"):
                action = json.loads(text, parse_constant=reject_json_constant)
            else:
                action = decoder.decode(text)
            if not isinstance(action, dict):
                raise ValueError("expected an action object")
        except ValueError as error:
            raise ValueError(f"invalid stored action JSON at revision {last}: {error}") from error
        yield row, action
    if last != end:
        raise ValueError("stored gesture history failed its revision check")


@dataclass(frozen=True)
class Painting:
    """A snapshot of one painting. Index zero identifies the clean panel."""

    document: dict
    engine: str
    ids: tuple[str, ...]

    @property
    def revision(self) -> int:
        return len(self.ids) - 1

    @property
    def actions(self) -> list[dict]:
        return self.document.get("actions", [])

    def passage(self, after: int) -> dict:
        number(after, "start revision", 0, self.revision, True)
        return dict(start_revision=after, end_revision=self.revision,
                    start_revision_id=self.ids[after], end_revision_id=self.ids[-1],
                    history_engine=self.engine)

    @classmethod
    def from_study(cls, document: dict, through: int | None = None) -> "Painting":
        if not isinstance(document, dict):
            raise ValueError("study must be an object")
        actions = document.get("actions", [])
        if not isinstance(actions, list):
            raise ValueError("study actions must be an array")
        if through is not None:
            actions = actions[:number(through, "revision", 0, len(actions), True)]
            if "actions" in document:
                document = dict(document, actions=actions)
        ids = [revision_id(ENGINE_ID, encode(config_of(document)))]
        for action in actions:
            ids.append(revision_id(ids[-1], encode(action)))
        return cls(document, ENGINE_ID, tuple(ids))


def read_history(db: sqlite3.Connection, through: int | None = None) -> Painting:
    """Use the stored digests and the same read transaction for setup and edits."""
    with nullcontext() if db.in_transaction else db:
        if not db.in_transaction:
            db.execute("BEGIN")
        meta = db.execute("SELECT config, engine FROM meta").fetchone()
        if meta is None:
            raise ValueError("missing journal metadata")
        config = json.loads(meta["config"])
        history_engine = meta["engine"]
        del meta  # Release the raw ground scan before encoding the root or collecting gestures.
        latest = head(db)
        end = latest if through is None else number(through, "revision", 0, latest, True)
        ids = [revision_id(history_engine, encode(config))]
        actions = []
        for row, action in verified_prefix(db, end, ids[0]):
            actions.append(action)
            ids.append(row["digest"])
        return Painting(dict(config, actions=actions), history_engine, tuple(ids))


def export_study(db: sqlite3.Connection, through: int | None) -> dict:
    return read_history(db, through).document
