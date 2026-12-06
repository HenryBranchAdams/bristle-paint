"""SQLite journal creation and export, independent of live painting sessions."""
from contextlib import contextmanager, nullcontext
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import uuid

from engine import ENGINE_ID, config_of, encode, number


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
    db.execute("CREATE TABLE meta (config TEXT NOT NULL, engine TEXT NOT NULL, identity TEXT NOT NULL)")
    db.execute("CREATE TABLE events (rev INTEGER PRIMARY KEY, request TEXT UNIQUE NOT NULL, action TEXT NOT NULL, stats TEXT NOT NULL, digest TEXT NOT NULL)")
    db.execute("INSERT INTO meta VALUES (?,?,?)", (encode(config_of(document)), history_engine, uuid.uuid4().hex))


def revision_id(parent, content):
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


def export_study(db, through):
    with nullcontext() if db.in_transaction else db:
        if not db.in_transaction:
            db.execute("BEGIN")
        meta = db.execute("SELECT config, engine FROM meta").fetchone()
        config = json.loads(meta["config"])
        latest = head(db)
        end = latest if through is None else number(through, "revision", 0, latest, True)
        if through is not None and end == 0:
            return dict(config, actions=[])

        # Use the journal's chain root even when its kernel cannot be replayed here.
        root = revision_id(meta["engine"], encode(config))
        rows = db.execute("SELECT rev,action,digest FROM events WHERE rev<=? ORDER BY rev", (end,))
        actions = []
        for row in verified_events(rows, 0, root):
            try:
                action = json.loads(row["action"], parse_constant=reject_json_constant)
                if not isinstance(action, dict):
                    raise ValueError("expected an action object")
            except ValueError as error:
                raise ValueError(f"invalid stored action JSON at revision {row['rev']}: {error}") from error
            actions.append(action)
        if len(actions) != end:
            raise ValueError("stored gesture history failed its revision check")
        return dict(config, actions=actions)
