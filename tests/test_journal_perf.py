"""Large journal records must keep their original revision identifiers."""
from contextlib import closing
from hashlib import sha256
import json
import unittest

from bristle_paint.journal import connect, read_history, setup


class JournalHistory(unittest.TestCase):
    def test_long_records_hash_exact_text_and_keep_strict_json_errors(self):
        with closing(connect(":memory:")) as db:
            setup(db, {"format": "bristle-paint/2", "canvas": {"width": 16, "height": 16}})
            parent = read_history(db).ids[0]
            # Multibyte text across several chunk boundaries, with historical spacing.
            first = '  { "op": "load", "brush": "' + "é🌿" * 270000 + '" }\n'
            for rev, body in enumerate((first, '{"op":"wait","seconds":1}'), 1):
                parent = sha256((parent + "\n" + body).encode()).hexdigest()
                db.execute("INSERT INTO events VALUES (?,?,?,?,?)", (rev, str(rev), body, "{}", parent))
            history = read_history(db)
            self.assertEqual(history.ids[-1], parent)
            self.assertEqual(history.actions[0], json.loads(first))

            for body in ('{"seconds":NaN}', '{"seconds":-Infinity}', '\ufeff{"op":"dry"}'):
                with self.subTest(malformed=body):
                    digest = sha256((history.ids[1] + "\n" + body).encode()).hexdigest()
                    db.execute("UPDATE events SET action=?,digest=? WHERE rev=2", (body, digest))
                    with self.assertRaisesRegex(ValueError, "invalid stored action JSON at revision 2"):
                        read_history(db)
