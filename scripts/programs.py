"""Fetch the program that keeps the index: CuttleSearch's published files, each checked against the sum written here.

    python scripts/programs.py OUT [SYSTEM ...]        SYSTEM: windows-x64, linux-x64 (default: both)

Each system gets a folder OUT/SYSTEM with the program and the parts it runs. A file with another sum is not unpacked.
From there `scripts/wheels.py` puts it into a wheel, and MEMCRUMBS_CUTTLE=OUT/SYSTEM/cuttlesearch-host tries it as it is."""
import hashlib
import io
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from memcrumbs.cuttle.program import NAME, PROGRAMS, VERSION  # noqa: E402

FROM = "https://github.com/mikedconcepcion/CuttleSearch/releases/download/v%s/" % VERSION
FILES = {       # system: (the release's file, its SHA-256), as its SHA256SUMS.txt has them
    "windows-x64": ("cuttlesearch-windows-x64.zip",
                    "sha256:a091e7cd48c2d918bfb94c4b5846c6d79900631c322a9d44c89740a4714793be"),
    "linux-x64": ("cuttlesearch-linux-x64.tar.gz",
                  "sha256:51f1fd25aea4f69446110347b28ab7259ef5c93b1e6df4e87a46314da9be7bca"),
}


def fetch(system):
    name, want = FILES[system]
    with urllib.request.urlopen(FROM + name, timeout=60) as r:
        data = r.read()
    got = "sha256:" + hashlib.sha256(data).hexdigest()
    if got != want:
        raise SystemExit("programs: %s has the sum %s, not %s" % (name, got, want))
    return data


def unpack(system, data, out):
    """Only the files a wheel carries, each by its bare name: nothing in the archive says where it is written."""
    wanted = [NAME + (".exe" if system.startswith("windows") else "")] + [p + ".tbin" for p in PROGRAMS]
    if system.startswith("windows"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            held = {n.rsplit("/", 1)[-1]: z.read(n) for n in z.namelist() if n.rsplit("/", 1)[-1] in wanted}
    else:
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            held = {m.name.rsplit("/", 1)[-1]: t.extractfile(m).read() for m in t if m.isfile()
                    and m.name.rsplit("/", 1)[-1] in wanted}
    missing = [w for w in wanted if w not in held]
    if missing:
        raise SystemExit("programs: %s lacks %s" % (FILES[system][0], ", ".join(missing)))
    folder = Path(out) / system
    folder.mkdir(parents=True, exist_ok=True)
    for name, body in held.items():
        (folder / name).write_bytes(body)
        (folder / name).chmod(0o755 if name.startswith(NAME) else 0o644)
    return folder / wanted[0]


def main(argv):
    if not argv or argv[0].startswith("-") or any(s not in FILES for s in argv[1:]):
        raise SystemExit(__doc__)
    for system in argv[1:] or FILES:
        print("%s: %s" % (system, unpack(system, fetch(system), argv[0])))


if __name__ == "__main__":
    main(sys.argv[1:])
