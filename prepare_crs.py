"""Optional HTTPS bootstrap for bb 6.0.0 when its automatic CRS download fails."""
import hashlib
from pathlib import Path
from urllib.request import Request, urlopen

cache = Path.home() / ".bb-crs"
cache.mkdir(exist_ok=True)
for name, size, digest in [
    ("g1_compressed.dat", 65536, "97759270e0935cbb35c95222070bab985e5b70fcc705aca91ed77fecee1b563a"),
    ("g2.dat", 128, "01797bfc4de5a96f0e516a9ea4537d18786dc30cb991aca4274c95822b69c32f"),
]:
    path = cache / ("bn254_" + name)
    if path.exists():
        with path.open("rb") as f:
            data = f.read(size)
    else:
        req = Request("https://crs.aztec-labs.com/" + name, headers={"Range": f"bytes=0-{size-1}"})
        with urlopen(req, timeout=30) as response:
            data = response.read(size)
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f"Unexpected CRS prefix for {name}. Inspect your bb cache.")
    if not path.exists():
        with path.open("xb") as out:
            out.write(data)
    print("Checked", path)
