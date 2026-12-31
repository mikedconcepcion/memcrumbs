"""Make the wheels that carry the index's program, out of the plain wheel.

    python -m build --wheel
    python scripts/wheels.py dist/memcrumbs-X-py3-none-any.whl windows-x64=PROGRAM linux-x64=PROGRAM [--out DIR]

PROGRAM is CuttleSearch's program for that system, with the parts it runs beside it (NAME.tbin). Each wheel is the
plain one with `memcrumbs/bin/<system>/` added, its own tag and a new list of files. pip takes the one that fits the
computer, and the plain one where none does; there SQLite holds the index. The same files give the same bytes."""
import argparse
import base64
import hashlib
import re
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from memcrumbs.cuttle.program import NAME, PROGRAMS, VERSION  # noqa: E402

SPEAKS = b"an N line comes first", b"--db\0"        # in a program that keeps memcrumbs' index; one for searching alone has none
OLDEST_GLIBC = 17                           # pip knows the tags manylinux_2_17 and later
WHEN = (2020, 1, 1, 0, 0, 0)
NOTICE = """The program in this folder keeps and searches memcrumbs' index. It is made of:

  CuttleSearch %s   https://github.com/mikedconcepcion/CuttleSearch   The CuttleSearch Authors
  CuttleDB          https://github.com/mikedconcepcion/CuttleDB       The CuttleDB Authors
  Trine             https://github.com/mikedconcepcion/Trine          The Trine Authors

All three are open source under the Apache License 2.0; memcrumbs' own LICENSE file holds its text.
The program reads and writes the index's files in the project's .memcrumbs folder. It opens no network connection when
memcrumbs runs it. Without it memcrumbs keeps the index in SQLite: `memcrumbs doctor` says which one is at work.
""" % VERSION


def wrong(why):
    raise SystemExit("wheels: " + why)


def tag_of(system, data, name):
    """The wheel's platform for a program that is one of `system`. A Linux program with everything linked in names no
    loader (its header has no entry of type 3): it runs beside any system library, musl's too."""
    if system == "windows-x64":
        at = struct.unpack_from("<I", data, 60)[0] if data[:2] == b"MZ" and len(data) > 64 else 0
        if data[at:at + 6] != b"PE\0\0\x64\x86":
            wrong("%s is no program for Windows on x64" % name)
        return "win_amd64"
    if system == "linux-x64":
        if data[:5] != b"\x7fELF\x02" or data[18:20] != b"\x3e\0":
            wrong("%s is no program for Linux on x64" % name)
        at, size, n = struct.unpack_from("<Q", data, 32)[0], *struct.unpack_from("<HH", data, 54)
        if not any(data[at + i * size:at + i * size + 4] == b"\3\0\0\0" for i in range(n)):
            return "manylinux_2_%d_x86_64.musllinux_1_1_x86_64" % OLDEST_GLIBC
        needs = [int(n) for n in re.findall(rb"GLIBC_2\.(\d+)", data)]
        return "manylinux_2_%d_x86_64" % max(needs + [OLDEST_GLIBC])
    wrong("no such system: %s (windows-x64, linux-x64)" % system)


def added(system, program):
    """({name in the wheel: (bytes, mode)}, the wheel's platform)"""
    p = Path(program)
    if not p.is_file():
        wrong("no file %s" % program)
    data = p.read_bytes()
    tag = tag_of(system, data, p.name)
    if not re.search(rb"CuttleSearch/%s(?![\d.])" % re.escape(VERSION).encode(), data):
        wrong("%s is not CuttleSearch %s" % (p.name, VERSION))
    if not all(s in data for s in SPEAKS):
        wrong("%s was built without the part that keeps an index for memcrumbs" % p.name)
    folder = "memcrumbs/bin/%s/" % system
    out = {folder + NAME + (".exe" if system.startswith("windows") else ""): (data, 0o755),
           folder + "NOTICE.txt": (NOTICE.encode(), 0o644)}
    for part in PROGRAMS:
        f = p.with_name(part + ".tbin")
        if not f.is_file():
            wrong("%s.tbin is not beside %s" % (part, p.name))
        out[folder + f.name] = (f.read_bytes(), 0o644)
    return out, tag


def row(name, data):
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    return "%s,sha256=%s,%d" % (name, digest, len(data))


def make(plain, system, program, out):
    new, tag = added(system, program)
    with zipfile.ZipFile(plain) as z:
        files = {i.filename: (z.read(i), i.external_attr >> 16 & 0o777 or 0o644) for i in z.infolist() if not i.is_dir()}
    info = next(n for n in files if n.endswith(".dist-info/WHEEL"))
    record = info[:-len("WHEEL")] + "RECORD"
    if any(n.startswith("memcrumbs/bin/") for n in files):
        wrong("%s already holds a program" % plain)
    head = files[info][0].decode().replace("\r\n", "\n")
    if "Tag: py3-none-any\n" not in head:
        wrong("%s is not the plain wheel" % plain)
    head = head.replace("Tag: py3-none-any\n", "".join("Tag: py3-none-%s\n" % t for t in tag.split(".")))
    files[info] = head.replace("Root-Is-Purelib: true", "Root-Is-Purelib: false").encode(), 0o644
    files.pop(record)
    files.update(new)
    names = sorted(files, key=lambda n: (".dist-info/" in n, n))
    listed = "\n".join([row(n, files[n][0]) for n in names] + [record + ",,", ""])
    path = Path(out) / Path(plain).name.replace("py3-none-any", "py3-none-" + tag)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n in names + [record]:
            data, mode = files[n] if n != record else (listed.encode(), 0o644)
            i = zipfile.ZipInfo(n, WHEN)
            i.create_system, i.external_attr, i.compress_type = 3, (0o100000 | mode) << 16, zipfile.ZIP_DEFLATED
            z.writestr(i, data)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("wheel")
    ap.add_argument("programs", nargs="+", metavar="SYSTEM=PROGRAM")
    ap.add_argument("--out", help="default: beside the plain wheel")
    a = ap.parse_args()
    out = Path(a.out or Path(a.wheel).parent)
    out.mkdir(parents=True, exist_ok=True)
    for spec in a.programs:
        system, _, program = spec.partition("=")
        p = make(a.wheel, system, program, out)
        print("%s  %d bytes" % (p, p.stat().st_size))


if __name__ == "__main__":
    main()
