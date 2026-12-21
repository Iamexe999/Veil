# Veil | Anonymous governance lab

Run a yes/no poll for 2–16 registered commitments. Voters prove eligibility on their own machines. The backend sees a choice and a one-use token without learning the secret, roster position or Merkle path from the proof. **Choices are public.** Use synthetic voters for this unaudited learning project.

## Run the experiment

Tested on Linux x86-64 with Python 3.12. Python 3.11+ uses only the standard library. Put these exact executables on PATH. The binary packet layout is version-specific.

- [Noir 1.0.0](https://github.com/noir-lang/noir/releases/tag/v1.0.0) supplies nargo.
- [Barretenberg 6.0.0](https://github.com/AztecProtocol/aztec-packages/releases/tag/v6.0.0) supplies bb. Choose the barretenberg archive for your CPU and OS.

From the extracted veil directory, run these commands in Bash. The optional first command seeds the default bb cache over HTTPS with the small reference string prefix needed here. It compares SHA-256 digests with the bytes used during development and leaves existing files intact. Skip it if bb already has a working cache. Automatic bb downloads failed in the development environment.

```bash
python3 prepare_crs.py
python3 veil.py demo
python3 -m unittest -v
(cd ballot && nargo test)
python3 profile_depth.py
```

The demo builds a verification key, enrolls three temporary users, counts yes/no/yes, rejects a second vote with a different choice, closes and re-verifies the ledger. Expect 2 yes, 1 no and three changing receipt hashes. Temporary keys and database disappear on exit. The build leaves public artifacts under ballot/target.

## Walk through one election

This single-machine exercise simulates separate roles. Use a fresh directory or fresh filenames for each run. Execute from the project root.

```bash
python3 veil.py build
A=$(python3 veil.py keygen a.key)
B=$(python3 veil.py keygen b.key)
python3 veil.py create poll.db poll.json "Fund the student lab?" "$A" "$B"
python3 veil.py prove poll.json a.key yes first.ballot
python3 veil.py submit poll.db first.ballot
python3 veil.py prove poll.json a.key no second.ballot
python3 veil.py submit poll.db second.ballot
```

The last command should exit with “Already voted”. Continue with the second credential.

```bash
python3 veil.py prove poll.json b.key no third.ballot
python3 veil.py submit poll.db third.ballot
python3 veil.py close poll.db
python3 veil.py audit poll.db poll.json
```

Expect a tie. The operator closes the poll manually. Audit also works while voting is open. It checks every stored proof and recomputes counts. Compare your receipt with the list. A tie has no automatic policy effect.

For separate machines, each participant builds from identical trusted source. Each voter runs keygen locally and sends only the printed decimal commitment to the registrar. The registrar checks eligibility and one registration per person. The organizer distributes the same authenticated poll.json to everyone. Compare its SHA-256 fingerprint over an independent channel and check the question before voting. Preserve large JSON integers exactly. Each voter sends only the .ballot file through a channel that protects metadata. The operator runs submit on a local copy and keeps exclusive write access to poll.db. For independent review, provide a clean, closed database snapshot to trusted auditors who kept the original manifest. Use only trusted local database files and paths.

## Read the proof from the outside in

Start with backend.check, then ballot/src/main.nr, then backend.submit. The packet is five 32-byte big-endian canonical BN254 scalar fields followed by a 14,656-byte UltraHonk proof. bb uses the ZK-enabled noir-recursive target. There is no second choice field supplied by the caller.

| Bytes | Public value | Responsibility |
|---|---|---|
| 0–31 | scope | Backend recomputes from the trusted manifest |
| 32–63 | choice | Boolean, 0 for no or 1 for yes |
| 64–95 | root | Circuit computes it, backend compares with the snapshot |
| 96–127 | nullifier | SQLite primary key for this poll |
| 128–159 | binding | Circuit binds the choice to the secret and scope |
| 160 onward | proof | bb verifies with the locally pinned key |

Let H(t,a,b) be fixed-length Poseidon2 over three field elements. core/src/lib.nr specializes the [Noir Poseidon2 sponge](https://github.com/noir-lang/poseidon/blob/master/src/poseidon2.nr) to one rate block, with capacity initialized to 3 × 2^64. Tags separate the uses of the same hash.

1. A voter samples a nonzero field secret s. Publish H(1,s,0). Zero pads unused leaves. The public roster helper builds an ordered tree with H(2,left,right).
2. The prover supplies s, four siblings and four private direction bits. Recompute the leaf, then walk to the root. A valid proof can compute a root for an arbitrary tree. Comparing this output against the authorized snapshot is essential.
3. Scope e is SHA-256 of the bytes veil/v1 followed by a zero byte and the compact sorted Python JSON manifest, reduced modulo the field prime. A fresh 256-bit nonce distinguishes repeated proposals. The manifest also includes the question, ordered commitments, root and verification key digest.
4. Compute N = H(3,s,e). Changing a vote leaves N unchanged. Hashing the choice into N would let the same credential get two tokens. Distinct scopes give separate tokens under the hash assumptions.
5. Compute B = H(4+choice,s,e). This separate output makes the choice part of a secret-dependent relation. Editing the choice invalidates verification. B does not encrypt the choice.
6. Verify outside the database lock. Begin an immediate transaction, check the poll state again, then insert. Two valid proofs can arrive simultaneously. The database permits only one row per N.

## Constraint lab

Run python3 profile_depth.py to regenerate measurements.csv on stdout. Each experiment compiles a temporary copy and runs bb gates. The shipped roster builder stays at depth four.

| Depth | Capacity | Permutations | ACIR opcodes | bb circuit_size |
|---:|---:|---:|---:|---:|
| 2 | 4 | 5 | 27 | 408 |
| 4 | 16 | 7 | 39 | 564 |
| 8 | 256 | 11 | 63 | 876 |
| 12 | 4,096 | 15 | 87 | 1,188 |
| 16 | 65,536 | 19 | 111 | 1,500 |
| 20 | 1,048,576 | 23 | 135 | 1,812 |

One leaf hash, d internal hashes and two ballot hashes give d+3 permutations. At each level the circuit selects the left child once and recovers the other as node + sibling − left. A boolean direction makes that identity valid. In these builds each additional level costs six ACIR opcodes and 78 units of reported circuit size. ACIR opcodes, backend gates, padded proving domains, memory and elapsed time measure different things.

## Security boundaries

- One credential gets one vote. A registrar can issue extra credentials, a voter can share a key, and a stolen key can vote first. Enrollment and key custody remain external trust assumptions.
- A small group, enrollment records, timing, file metadata, IP addresses and receipts can reveal voters. The demo runs all roles together. It provides no anonymous transport, coercion resistance or encrypted tally.
- Anyone holding a packet can submit that same vote first. Changing its choice fails. A second database for the same manifest would create a separate spent-token set. Maintain one authoritative ledger.
- A dishonest operator can censor, delete, roll back, equivocate about the manifest or close early. Audit detects corrupted entries but cannot establish completeness or prove when votes arrived. Receipts help spot missing submissions. A public append-only log and authenticated snapshots would strengthen accountability.
- Keep secret files private. Prover inputs and witnesses use temporary directories. Deletion cannot guarantee secure erasure. The CLI assumes trusted local tools, source, reference string and host. Isolate the native verifier and add resource limits before accepting untrusted network traffic.
- No smart contract, automated treasury actions, or production election assurance. For secret ballots, a future protocol would need encrypted choices, proofs of valid encryption and a verifiable tally.

