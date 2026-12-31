"""scripts/wheels.py: a wheel with the index's program is the plain one plus its folder, and no wrong program gets in."""
import base64
import contextlib
import hashlib
import io
import struct
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import programs  # noqa: E402
import wheels  # noqa: E402

SAYS = b"..Server: CuttleSearch/%s\r\n.." % wheels.VERSION.encode() + b"".join(wheels.SPEAKS)
EXE = b"MZ" + bytes(58) + struct.pack("<I", 64) + b"PE\0\0\x64\x86" + SAYS
ELF = (b"\x7fELF\x02" + bytes(13) + b"\x3e\0" + bytes(12) + struct.pack("<Q", 64) + bytes(14) + struct.pack("<HH", 56, 2) +
       bytes(6) + b"\1\0\0\0" + bytes(52) + b"\3\0\0\0" + bytes(52) + SAYS + b"GLIBC_2.4\0GLIBC_2.34\0")
INFO = "memcrumbs-9.dist-info/"


class Wheels(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.plain = self.d / "memcrumbs-9-py3-none-any.whl"
        with zipfile.ZipFile(self.plain, "w") as z:
            for n, text in (("memcrumbs/cli.py", "x = 1\n"), ("memcrumbs/templates/a.md", "ü\n"),
                            (INFO + "WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n\n"),
                            (INFO + "METADATA", "Name: memcrumbs\n"), (INFO + "RECORD", "old\n")):
                z.writestr(n, text)

    def program(self, data, name="cuttlesearch-host.exe", without=""):
        folder = self.d / ("p%d" % len(list(self.d.iterdir())))
        folder.mkdir()
        for part in wheels.PROGRAMS:
            if part != without:
                (folder / (part + ".tbin")).write_bytes(part.encode())
        (folder / name).write_bytes(data)
        return folder / name

    def made(self, system, data, out="out"):
        (self.d / out).mkdir(exist_ok=True)
        return wheels.make(self.plain, system, self.program(data), self.d / out)

    def test_the_plain_wheel_plus_the_program(self):
        for system, data, tag, file in (("windows-x64", EXE, "win_amd64", "cuttlesearch-host.exe"),
                                        ("linux-x64", ELF, "manylinux_2_34_x86_64", "cuttlesearch-host")):
            path = self.made(system, data)
            self.assertEqual(path.name, "memcrumbs-9-py3-none-%s.whl" % tag)
            with zipfile.ZipFile(self.plain) as a, zipfile.ZipFile(path) as b:
                old, new = ({n: z.read(n) for n in z.namelist()} for z in (a, b))
                mode = b.getinfo("memcrumbs/bin/%s/%s" % (system, file)).external_attr >> 16
            self.assertTrue(mode & 0o111)                                               # pip lets it run
            folder = "memcrumbs/bin/%s/" % system
            self.assertEqual({n for n in new if n not in old},
                             {folder + n for n in [file, "NOTICE.txt"] + [p + ".tbin" for p in wheels.PROGRAMS]})
            self.assertEqual({n for n in old if old[n] != new[n]}, {INFO + "WHEEL", INFO + "RECORD"})
            self.assertEqual(new[folder + file], data)
            self.assertIn("Root-Is-Purelib: false\nTag: py3-none-%s\n" % tag, new[INFO + "WHEEL"].decode())
            rows = dict(r.split(",", 1) for r in new.pop(INFO + "RECORD").decode().splitlines())
            self.assertEqual(rows.pop(INFO + "RECORD"), ",")
            self.assertEqual(rows, {n: "sha256=%s,%d" % (base64.urlsafe_b64encode(
                hashlib.sha256(v).digest()).decode().rstrip("="), len(v)) for n, v in new.items()})

    def test_made_twice_the_same_bytes(self):
        self.assertEqual(self.made("windows-x64", EXE, "a").read_bytes(), self.made("windows-x64", EXE, "b").read_bytes())

    def test_which_linux(self):
        self.assertIn("-manylinux_2_17_x86_64.whl", self.made("linux-x64", ELF.replace(b"2.34", b"2.9\0")).name)
        path = self.made("linux-x64", ELF.replace(b"\3\0\0\0", b"\2\0\0\0"))                # everything linked in
        self.assertIn("-manylinux_2_17_x86_64.musllinux_1_1_x86_64.whl", path.name)
        with zipfile.ZipFile(path) as z:
            self.assertIn("Tag: py3-none-manylinux_2_17_x86_64\nTag: py3-none-musllinux_1_1_x86_64\n",
                          z.read(INFO + "WHEEL").decode())

    def test_what_is_not_made(self):
        version = wheels.VERSION.encode()
        for says, system, data, without in (
                ("no program for Windows", "windows-x64", ELF, ""), ("no program for Linux", "linux-x64", EXE, ""),
                ("no program for Windows", "windows-x64", EXE.replace(b"\x64\x86", b"\x64\xaa"), ""),     # for ARM
                ("no program for Windows", "windows-x64", b"MZ", ""), ("no such system", "macos", EXE, ""),
                ("snip.tbin is not beside", "windows-x64", EXE, "snip"),
                ("is not CuttleSearch", "windows-x64", EXE.replace(version, b"0.9.0"), ""),
                ("is not CuttleSearch", "windows-x64", EXE.replace(version, version + b".1"), ""),
                *(("without the part that keeps an index", "windows-x64", EXE.replace(s, b""), "") for s in wheels.SPEAKS)):
            with self.subTest(says), self.assertRaises(SystemExit) as e, contextlib.redirect_stdout(io.StringIO()):
                wheels.make(self.plain, system, self.program(data, without=without), self.d)
            self.assertIn(says, str(e.exception))
        self.plain = self.made("windows-x64", EXE)                                       # one that has a program
        with self.assertRaises(SystemExit):
            self.made("windows-x64", EXE)


class Programs(unittest.TestCase):
    """scripts/programs.py: the published file is taken only with the sum written there, and only what a wheel carries."""

    def archive(self, system, without=""):
        exe = "cuttlesearch-host" + (".exe" if system == "windows-x64" else "")
        files = {n: n.encode() for n in [exe, "README.md", "scripts/make_rows.py"] + [p + ".tbin" for p in wheels.PROGRAMS]
                 if n != without}
        out = io.BytesIO()
        if system == "windows-x64":
            with zipfile.ZipFile(out, "w") as z:
                for n, data in files.items():
                    z.writestr("cuttlesearch-windows-x64/" + n, data)
        else:
            with tarfile.open(fileobj=out, mode="w:gz") as t:
                for n, data in files.items():
                    i = tarfile.TarInfo("../../cuttlesearch-linux-x64/" + n)            # a path that leads out
                    i.size = len(data)
                    t.addfile(i, io.BytesIO(data))
        return exe, out.getvalue()

    def test_fetched_and_unpacked(self):
        for system in programs.FILES:
            exe, data = self.archive(system)
            name, right = programs.FILES[system][0], "sha256:" + hashlib.sha256(data).hexdigest()
            with self.subTest(system), tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(programs.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(data)):
                with mock.patch.dict(programs.FILES, {system: (name, right[::-1])}), self.assertRaises(SystemExit) as e:
                    programs.main([d + "/out", system])
                self.assertIn("has the sum " + right, str(e.exception))
                self.assertEqual(list(Path(d).iterdir()), [])
                with mock.patch.dict(programs.FILES, {system: (name, right)}):
                    programs.main([d + "/out", system])
                self.assertEqual({p.relative_to(d).as_posix() for p in Path(d).rglob("*") if p.is_file()},
                                 {"out/%s/%s" % (system, n) for n in [exe] + [p + ".tbin" for p in wheels.PROGRAMS]})
                with self.assertRaises(SystemExit) as e:
                    programs.unpack(system, self.archive(system, "snip.tbin")[1], d)
                self.assertIn("lacks snip.tbin", str(e.exception))


if __name__ == "__main__":
    unittest.main()
