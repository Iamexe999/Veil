"""Local proving tools. No secret or witness is part of the ballot packet."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import secrets
import shutil
import subprocess
import tomllib

BASE = Path(__file__).resolve().parent
P = 21888242871839275222246405745257275088548364400416034343698204186575808495617
DEPTH = 4
TARGET = "noir-recursive"
VK = BASE / "ballot/target/vk"
PUBLIC = 5 * 32
SIZE = PUBLIC + 14656


def run(*args, cwd=BASE):
    try:
        return subprocess.run(args, cwd=cwd, capture_output=True, check=True,
                              timeout=120, text=True).stdout
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"{args[0]} {args[1]} failed: {exc.stderr[-400:]}") from None


def build():
    if "nargo version = 1.0.0\n" not in run("nargo", "--version") or run("bb", "--version").strip() != "6.0.0":
        raise ValueError("Use nargo 1.0.0 and bb 6.0.0")
    run("nargo", "compile", cwd=BASE / "ballot")
    run("bb", "write_vk", "-t", TARGET, "-b", "ballot/target/veil_ballot.json",
        "-o", "ballot/target")


def stage(tmp, package):
    # Isolate Prover.toml and witnesses, including concurrent invocations.
    for name in ("core", package):
        dest = Path(tmp) / name
        shutil.copytree(BASE / name / "src", dest / "src")
        shutil.copy(BASE / name / "Nargo.toml", dest)
    return Path(tmp) / package


def h(tag, a, b):
    with TemporaryDirectory() as tmp:
        work = stage(tmp, "hashes")
        inputs = work / "Prover.toml"
        inputs.write_text(f'tag="{tag}"\na="{a}"\nb="{b}"\n')
        run("nargo", "execute", "--overwrite-return", cwd=work)
        return int(tomllib.loads(inputs.read_text())["return"], 16)


def keygen(path):
    secret = secrets.randbelow(P - 1) + 1
    leaf = h(1, secret, 0)
    with Path(path).open("x") as key:
        Path(path).chmod(0o600)
        key.write(str(secret))
    return leaf


def tree(leaves, index=0):
    if not 2 <= len(leaves) <= 2**DEPTH or len(set(leaves)) != len(leaves):
        raise ValueError("Need 2 to 16 distinct commitments")
    if any(type(x) is not int or not 0 < x < P for x in leaves):
        raise ValueError("Invalid commitment")
    padded = leaves + [0] * (2**DEPTH - len(leaves))
    with TemporaryDirectory() as tmp:
        work = stage(tmp, "roster")
        inputs = work / "Prover.toml"
        inputs.write_text("leaves=" + json.dumps(list(map(str, padded))))
        run("nargo", "execute", "--overwrite-return", cwd=work)
        nodes = [0] + [int(x, 16) for x in tomllib.loads(inputs.read_text())["return"]]
    # Use 1-based heap indices so XOR toggles siblings.
    index += 2**DEPTH
    siblings, right = [], []
    while index > 1:
        siblings.append(str(nodes[index ^ 1]))
        right.append(bool(index & 1))
        index //= 2
    return nodes[1], siblings, right


def scope(manifest):
    data = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(b"veil/v1\0" + data).digest(), "big") % P


def prove(manifest, key, choice):
    if type(choice) is not bool:
        raise ValueError("Expected boolean vote")
    secret = int(Path(key).read_text())
    if not 0 < secret < P:
        raise ValueError("Invalid key")
    leaves = manifest["leaves"]
    leaf = h(1, secret, 0)
    if leaf not in leaves:
        raise ValueError("Credential is absent from this roster")
    root, siblings, right = tree(leaves, leaves.index(leaf))
    if root != manifest["root"] or manifest["vk"] != hashlib.sha256(VK.read_bytes()).hexdigest():
        raise ValueError("Snapshot or verifier mismatch")
    args = dict(scope=str(scope(manifest)), choice=choice, secret=str(secret),
                siblings=siblings, right=right)
    with TemporaryDirectory() as tmp:
        work = stage(tmp, "ballot")
        (work / "Prover.toml").write_text("".join(f"{k}={json.dumps(v)}\n" for k, v in args.items()))
        run("nargo", "execute", cwd=work)
        run("bb", "prove", "-t", TARGET, "-b", "target/veil_ballot.json",
            "-w", "target/veil_ballot.gz", "-k", VK, "-o", "target", cwd=work)
        return (work / "target/public_inputs").read_bytes() + (work / "target/proof").read_bytes()
