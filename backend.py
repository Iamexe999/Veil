"""Trusted local ballot box. Only the fixed-size packet crosses the voter boundary."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory

from protocol import P, PUBLIC, SIZE, TARGET, VK, run, scope, tree


def create(db, question, leaves):
    if not question.strip():
        raise ValueError("Empty proposal")
    root, _, _ = tree(leaves)
    manifest = dict(question=question, nonce=secrets.token_hex(32), leaves=leaves,
                    root=root, vk=hashlib.sha256(VK.read_bytes()).hexdigest())
    Path(db).touch(exist_ok=False, mode=0o600)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("CREATE TABLE poll(id INTEGER PRIMARY KEY CHECK(id=1), manifest TEXT, closed INTEGER)")
        conn.execute("INSERT INTO poll VALUES(1,?,0)", (json.dumps(manifest),))
        conn.execute("""CREATE TABLE votes(
            nullifier BLOB PRIMARY KEY NOT NULL, choice INTEGER CHECK(choice IN (0,1)),
            packet BLOB NOT NULL) WITHOUT ROWID""")
    return manifest


def check(manifest, packet):
    if len(packet) != SIZE:
        raise ValueError("Wrong ballot length")
    fields = [int.from_bytes(packet[i:i+32], "big") for i in range(0, PUBLIC, 32)]
    election, choice, root, nullifier, _ = fields
    if max(fields) >= P or choice not in (0, 1):
        raise ValueError("Noncanonical public inputs")
    if election != scope(manifest) or root != manifest["root"]:
        raise ValueError("Wrong election or roster")
    vk = VK.read_bytes()
    if hashlib.sha256(vk).hexdigest() != manifest["vk"]:
        raise ValueError("Unrecognized verification key")
    with TemporaryDirectory() as tmp:
        for name, data in [("vk", vk), ("public", packet[:PUBLIC]), ("proof", packet[PUBLIC:])]:
            (Path(tmp) / name).write_bytes(data)
        try:
            run("bb", "verify", "-t", TARGET, "-k", "vk", "-i", "public", "-p", "proof", cwd=tmp)
        except ValueError:
            raise ValueError("Proof rejected") from None
    return nullifier.to_bytes(32, "big"), choice


def poll(conn):
    raw, closed = conn.execute("SELECT manifest,closed FROM poll WHERE id=1").fetchone()
    return json.loads(raw), closed


def submit(db, packet):
    with closing(sqlite3.connect(db)) as conn, conn:
        manifest, closed = poll(conn)
        if closed:
            raise ValueError("Poll closed")
        token, choice = check(manifest, packet)
        # Expensive verification happens outside the write lock. Recheck before insertion.
        conn.execute("BEGIN IMMEDIATE")
        if poll(conn) != (manifest, 0):
            raise ValueError("Poll closed or changed")
        try:
            conn.execute("INSERT INTO votes VALUES(?,?,?)", (token, choice, packet))
        except sqlite3.IntegrityError:
            raise ValueError("Already voted") from None
    return hashlib.sha256(packet).hexdigest()


def close(db):
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE poll SET closed=1")


def audit(db, expected):
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("BEGIN")
        manifest, closed = poll(conn)
        if manifest != expected or tree(manifest["leaves"])[0] != manifest["root"]:
            raise ValueError("Snapshot mismatch")
        counts = [0, 0]
        seen = set()
        receipts = []
        for token, choice, packet in conn.execute("SELECT * FROM votes"):
            if check(manifest, packet) != (token, choice) or token in seen:
                raise ValueError("Inconsistent ballot ledger")
            seen.add(token)
            counts[choice] += 1
            receipts.append(hashlib.sha256(packet).hexdigest())
        return dict(question=manifest["question"], closed=bool(closed), no=counts[0],
                    yes=counts[1], receipts=receipts)
