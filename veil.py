"""Command line for the voter, organizer and auditor."""
import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile

import backend
import protocol


def demo():
    protocol.build()
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "poll.db"
        keys = [Path(tmp) / str(i) for i in range(3)]
        m = backend.create(db, "Fund the student lab?", [protocol.keygen(k) for k in keys])
        for key, vote in zip(keys, (True, False, True)):
            packet = protocol.prove(m, key, vote)
            print("Accepted", backend.submit(db, packet))
        try:
            backend.submit(db, protocol.prove(m, keys[0], False))
        except ValueError as exc:
            if str(exc) != "Already voted":
                raise
            print("Changed second vote rejected:", exc)
        else:
            raise RuntimeError("Duplicate accepted")
        backend.close(db)
        print(json.dumps(backend.audit(db, m), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    for name, fields in dict(build="", demo="", keygen="key", create="db manifest question",
                             prove="manifest key choice packet", submit="db packet",
                             audit="db manifest", close="db").items():
        sub = commands.add_parser(name)
        for field in fields.split():
            sub.add_argument(field, choices=["yes", "no"] if field == "choice" else None)
        if name == "create":
            sub.add_argument("commitments", type=int, nargs="+")
    a = parser.parse_args()
    if a.cmd == "build":
        protocol.build()
    elif a.cmd == "demo":
        demo()
    elif a.cmd == "keygen":
        print(protocol.keygen(a.key))
    elif a.cmd == "create":
        if Path(a.manifest).exists():
            raise ValueError("Manifest already exists")
        m = backend.create(a.db, a.question, a.commitments)
        with open(a.manifest, "x") as f:
            json.dump(m, f, indent=2)
    elif a.cmd == "prove":
        data = protocol.prove(json.loads(Path(a.manifest).read_text()), a.key, a.choice == "yes")
        with open(a.packet, "xb") as f:
            f.write(data)
    elif a.cmd == "submit":
        with open(a.packet, "rb") as f:
            print(backend.submit(a.db, f.read(protocol.SIZE + 1)))
    elif a.cmd == "close":
        backend.close(a.db)
    elif a.cmd == "audit":
        print(json.dumps(backend.audit(a.db, json.loads(Path(a.manifest).read_text())), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        raise SystemExit(str(exc))
