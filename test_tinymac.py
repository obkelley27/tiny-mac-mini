"""Tests for tinymac.py, with made-up measurements and throw-away files:  python3 test_tinymac.py"""
import contextlib, io, os, shutil, sys, tempfile, unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tinymac as t

VM = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                               10000.
Pages active:                            200000.
Pages inactive:                           50000.
Pages speculative:                         4000.
Pages wired down:                        100000.
Pages purgeable:                           1536.
"Translation faults":                 999999999.
"""


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = t.main(list(args))
    return code, out.getvalue()


class Tests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="tinymac-test-")

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_reading_the_mac(self):
        self.assertEqual(t.parse_vm_stat(VM), 65536 * 16384)
        self.assertEqual(t.parse_swap("vm.swapusage: total = 3072.00M  used = 1536.00M  free = 1536.00M  (encrypted)"), 1.5 * t.GB)
        self.assertEqual(t.parse_ps("  1024 /bin/a\n 2048 /Apps/My App\n 1024 /usr/bin/a\n 512 b", 2), [(2 * t.MB, "a"), (2 * t.MB, "My App")])

    def test_advice(self):
        self.assertEqual(t.advice(8 * t.GB, 3 * t.GB, 1 * t.GB, 100 * t.GB), [])
        self.assertEqual(len(t.advice(8 * t.GB, 0.5 * t.GB, 6 * t.GB, 1 * t.GB)), 3)

    def test_verdict_on_8_gb(self):
        self.assertEqual([t.verdict(x * t.GB, 8 * t.GB)[0] for x in (2.5, 3.3, 5)], ["fits", "tight", "too big"])

    def test_model_folder_counts_only_weights(self):
        for name, size in (("a.safetensors", 3000), ("b.safetensors", 2000), ("readme.md", 9999)):
            open(os.path.join(self.d, name), "wb").write(b"x" * size)
        self.assertEqual(t.model_size(self.d), 5000)

    def test_trim(self):
        p = os.path.join(self.d, "server.log")
        with open(p, "w") as f:
            for i in range(40000):
                f.write("line %06d of the log\n" % i)
        keep_out = os.path.join(self.d, "diary.txt")
        shutil.copy(p, keep_out)
        size, inode = os.path.getsize(p), os.stat(p).st_ino
        writer = open(p, "a")                                   # a program that has the log open
        code, out = run("trim", self.d, "--over", "0.5", "--keep", "0.1")
        self.assertIn("Nothing was changed", out)
        self.assertEqual(os.path.getsize(p), size)
        run("trim", self.d, "--over", "0.5", "--keep", "0.1", "--yes")
        writer.write("after\n")
        writer.close()
        lines = open(p).read().splitlines()
        self.assertEqual((lines[0], lines[-2], lines[-1]), ("(older lines were cut)", "line 039999 of the log", "after"))
        self.assertRegex(lines[1], r"^line \d{6} of the log$")
        self.assertLess(os.path.getsize(p), 0.11 * t.MB)
        self.assertEqual(os.stat(p).st_ino, inode)
        self.assertEqual(os.path.getsize(keep_out), size)      # only logs are touched

    def test_trim_needs_sensible_numbers(self):
        self.assertEqual(run("trim", self.d, "--over", "5", "--keep", "5")[0], 2)

    def test_says_so_when_it_can_not_look(self):
        old, t.tell = t.tell, lambda *cmd: "something else"
        try:
            code, out = run("status")
        finally:
            t.tell = old
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", out)

    @unittest.skipUnless(sys.platform == "darwin", "needs a Mac")
    def test_on_this_mac(self):
        code, out = run("status")
        self.assertIn(code, (0, 1))
        self.assertRegex(out, "Biggest programs|not allowed to look")
        self.assertEqual(run("fits", os.path.join(self.d, "nothing"))[0], 2)


if __name__ == "__main__":
    unittest.main(warnings="ignore")
