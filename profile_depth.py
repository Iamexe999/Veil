"""Measure isolated builds. Never overwrite the live verification key."""
import json
from tempfile import TemporaryDirectory

from protocol import run, stage, TARGET

print("depth,capacity,permutations,acir_opcodes,circuit_size")
for depth in (2, 4, 8, 12, 16, 20):
    with TemporaryDirectory() as tmp:
        work = stage(tmp, "ballot")
        source = work / "src/main.nr"
        lines = source.read_text().splitlines()
        assert lines[0].startswith("global DEPTH:")
        lines[0] = f"global DEPTH: u32 = {depth};"
        source.write_text("\n".join(lines)+"\n")
        run("nargo", "compile", cwd=work)
        report = run("bb", "gates", "-t", TARGET, "-b", "target/veil_ballot.json", cwd=work)
        stats = json.loads(report)["functions"][0]
        print(depth, 2**depth, depth+3, stats["acir_opcodes"], stats["circuit_size"], sep=",")
