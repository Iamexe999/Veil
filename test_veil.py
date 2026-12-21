from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import tempfile
import unittest

import backend as box
import protocol as p


class Voting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p.build()
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name)
        cls.key = cls.base / "key"
        cls.leaves = [p.keygen(cls.base / "other"), p.keygen(cls.key)]
        cls.db = cls.base / "box.db"
        cls.m = box.create(cls.db, "Approve?", cls.leaves)
        cls.yes = p.prove(cls.m, cls.key, True)
        cls.no = p.prove(cls.m, cls.key, False)

    def test_abi(self):
        self.assertEqual(len(self.yes), p.SIZE)
        self.assertEqual(box.check(self.m, self.yes)[1], 1)
        self.assertEqual(box.check(self.m, self.no)[1], 0)
        self.assertEqual(self.yes[96:128], self.no[96:128])
        self.assertNotEqual(self.yes[128:160], self.no[128:160])

    def test_mutation(self):
        for offset in [31, 63, 95, 127, 159, 200, -1]:
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                packet = bytearray(self.yes)
                packet[offset] ^= 1
                box.check(self.m, bytes(packet))

    def test_encoding(self):
        for packet in [self.yes[:-1], self.yes+b"x", self.yes[:96]+p.P.to_bytes(32,"big")+self.yes[128:]]:
            with self.assertRaises(ValueError):
                box.check(self.m, packet)

    def test_scope(self):
        m = box.create(self.base/"new.db", "Approve?", self.leaves)
        with self.assertRaises(ValueError):
            box.check(m, self.yes)
        fresh = p.prove(m, self.key, True)
        self.assertNotEqual(box.check(m, fresh)[0], box.check(self.m, self.yes)[0])

    def test_roster(self):
        with self.assertRaises(ValueError):
            p.tree(self.leaves * 2)
        outsider = self.base / "outsider"
        p.keygen(outsider)
        with self.assertRaises(ValueError):
            p.prove(self.m, outsider, True)
        # A genuine proof for a different tree, with the original scope.
        from unittest.mock import patch
        alt = self.leaves[::-1]
        with patch.object(p, "scope", return_value=p.scope(self.m)):
            packet = p.prove(dict(self.m, leaves=alt, root=p.tree(alt)[0]), self.key, True)
        with self.assertRaisesRegex(ValueError, "roster"):
            box.check(self.m, packet)

    def test_concurrent_double_vote_and_audit(self):
        def cast(packet):
            try:
                box.submit(self.db, packet)
                return "accepted"
            except ValueError as exc:
                return str(exc)
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(cast, [self.yes,self.no])), ["accepted","Already voted"])
        self.assertEqual(cast(self.yes), "Already voted")
        box.close(self.db)
        self.assertEqual(cast(self.no), "Poll closed")
        self.assertEqual(len(box.audit(self.db,self.m)["receipts"]), 1)
        with sqlite3.connect(self.db) as conn:
            conn.execute("UPDATE votes SET choice=1-choice")
        conn.close()
        with self.assertRaisesRegex(ValueError, "Inconsistent"):
            box.audit(self.db,self.m)


if __name__ == "__main__":
    unittest.main()
