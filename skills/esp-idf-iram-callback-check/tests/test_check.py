"""Build isolated ELF fixtures with the ESP32-S3 GNU toolchain on PATH."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
PREFIX = "xtensa-esp32s3-elf-"
LABELS = ("--internal", "internal_code", "--mapped", "mapped_code")


def build(directory, name, extra=(), layout=None, assembly=False):
    layout = layout or (FIXTURES / "layout.ld").read_text()
    (directory / f"{name}.ld").write_text(layout, encoding="ascii")
    subprocess.run([PREFIX + "gcc", "-Os", "-mlongcalls", "-mtext-section-literals",
                    "-ffunction-sections", *extra, "-c", FIXTURES / "cases.c", "-o", name + ".o"],
                   cwd=directory, check=True)
    objects = [name + ".o"]
    if assembly:
        objects.append(name + "-extra.o")
        subprocess.run([PREFIX + "gcc", *extra, "-c", FIXTURES / "edge-cases.S", "-o", objects[-1]],
                       cwd=directory, check=True)
    subprocess.run([PREFIX + "ld", "-T", name + ".ld", "-Map", name + ".map",
                    *objects, "-o", name + ".elf"], cwd=directory, check=True)


class CallbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.dir = Path(temp.name)
        layout = (FIXTURES / "layout.ld").read_text()
        build(cls.dir, "base")
        build(cls.dir, "fixed", ["-DPLACE_HELPER_IRAM=1"])
        # Artificial proximity forces a direct call8 across output sections.
        near = layout.replace("0x42000020", "0x40390000")
        build(cls.dir, "near", layout=near, assembly=True)
        large = near.replace("0x40390000, LENGTH = 64K", "0x40390000, LENGTH = 128K")
        build(cls.dir, "large", ["-DLARGE"], layout=large, assembly=True)
        build(cls.dir, "attrs", layout=layout.replace("(rx)", "", 1).replace("(rx)", "(r)"))
        build(cls.dir, "ram", layout=layout.replace("> mapped_code", "> internal_code"))
        build(cls.dir, "plain", layout=layout.replace(".iram0.text", "iram_code"))

    def check(self, code, *expected, case="base", symbol="on_sent", labels=LABELS,
              elf=None, mapfile=None):
        result = subprocess.run([sys.executable, "-B", ROOT / "scripts" / "check.py",
                                 elf or case + ".elf", mapfile or case + ".map", symbol, *labels],
                                cwd=self.dir, text=True, capture_output=True)
        text = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, text)
        for token in expected:
            self.assertIn(token, text)
        return text

    def test_exception_transfers(self):
        for op in ("syscall", "ill", "ill.n"):
            with self.subTest(op=op):
                self.check(2, f" {op} ", "RESULT UNKNOWN", case="near", symbol="trap_" + op.replace(".", "_"))

    def test_mapped_prefix_survives_decode_gap(self):
        text = self.check(1, "UNKNOWN incomplete decoding", "call8", "helper", "RESULT MAPPED",
                          case="near", symbol="partial")
        self.assertNotIn("no_size", text)  # Do not resume after the gap.

    def test_unrelated_large_symbol(self):
        self.check(1, "helper", "RESULT MAPPED", case="large")

    def test_explicit_regions_without_x(self):
        self.check(1, "internal_code", "mapped_code", "RESULT MAPPED", case="attrs")

    def test_unclassified_region_without_x(self):
        self.check(2, "mapped_code", "RESULT UNKNOWN", case="attrs", labels=LABELS[:2])

    def test_overlapping_regions(self):
        original = (self.dir / "attrs.map").read_text()
        overlap = original.replace("*default*", "other 0x40380000 0x10000 r\n*default*")
        (self.dir / "overlap.map").write_text(overlap)
        self.check(3, "ambiguous or missing executable region", case="attrs", mapfile="overlap.map")

    def test_non_executable_section(self):
        subprocess.run([PREFIX + "objcopy", "--set-section-flags",
                        ".flash.text=alloc,load,readonly,data,contents", "attrs.elf", "data.elf"],
                       cwd=self.dir, check=True)
        self.check(3, "invalid executable range for helper", case="attrs", elf="data.elf")

    def test_zero_size_outside_section(self):
        self.check(3, "invalid executable range for end_label", case="near", symbol="call_end")

    def test_zero_size_callee(self):
        self.check(0, "no_size", "entry only", "RESULT INTERNAL", case="near", symbol="only_zero")
        self.check(1, "helper", "no_size", "RESULT MAPPED", case="near", symbol="mixed")

    def test_zero_size_root(self):
        self.check(3, "invalid executable range", case="near", symbol="no_size")

    def test_cli_exit_codes(self):
        for args, expected in [([], 3), (["a", "b", "c", "--mappd", "flash"], 3), (["--help"], 0)]:
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, "-B", ROOT / "scripts" / "check.py", *args],
                                        cwd=self.dir, capture_output=True)
                self.assertEqual(result.returncode, expected)
                self.assertNotIn(b"RESULT", result.stdout)

    def test_long_call(self):
        self.check(1, "callx8", "literal@", "=20000042", "helper 0x42000020", "RESULT MAPPED")

    def test_direct_cross_section(self):
        self.check(1, "call8", "[direct]", "helper 0x40390000", "RESULT MAPPED", case="near")

    def test_internal_and_bounds(self):
        text = self.check(0, "local_step", "RESULT INTERNAL", symbol="on_local")
        self.assertNotIn("callx8", text)
        self.check(0, "RESULT INTERNAL", symbol="local_step")

    def test_relocate_helper(self):
        self.check(0, "helper", ".iram0.text internal_code", "RESULT INTERNAL", case="fixed")

    def test_section_name_is_not_policy(self):
        self.check(0, ".flash.text internal_code", "RESULT INTERNAL", case="ram")

    def test_output_section_without_dot(self):
        self.check(0, "iram_code internal_code", "RESULT INTERNAL", case="plain", symbol="on_local")

    def test_mutable_dispatch(self):
        text = self.check(2, "callx8", "register target", "RESULT UNKNOWN", symbol="on_dynamic")
        self.assertNotIn("-> local_step", text)

    def test_unclassified_target(self):
        self.check(2, "mapped_code", "RESULT UNKNOWN", labels=LABELS[:2])

    def test_mapped_entry(self):
        self.check(1, "MAPPED entry", symbol="helper")

    def test_conflicting_labels(self):
        self.check(3, "distinct", labels=(*LABELS, "--mapped", "internal_code"))

    def test_object(self):
        self.check(3, "linked", elf="base.o")

    def test_missing_symbol(self):
        self.check(3, "found 0", symbol="absent")

    def test_region_mismatch(self):
        text = (self.dir / "base.map").read_text().replace("0x40380000", "0x40381000", 1)
        (self.dir / "region.map").write_text(text)
        self.check(3, "executable region", mapfile="region.map")

    def test_live_section_mismatch(self):
        self.check(3, "ELF/map output range mismatch", mapfile="ram.map")

    def test_ambiguous_entry(self):
        subprocess.run([PREFIX + "objcopy", "--add-symbol", "on_sent=.iram0.text:0,function",
                        "base.elf", "duplicate.elf"], cwd=self.dir, check=True)
        self.check(3, "found 2", elf="duplicate.elf")

    def test_ambiguous_target(self):
        subprocess.run([PREFIX + "objcopy", "--add-symbol", "alias=.flash.text:0,function",
                        "base.elf", "alias.elf"], cwd=self.dir, check=True)
        self.check(2, "no unique function target", "RESULT UNKNOWN", elf="alias.elf")

    def test_unknown_literal_value(self):
        image = (self.dir / "base.elf").read_bytes()
        # Change the literal in .iram0.text without changing the ELF header or symbols.
        dump = self.dir / "code.bin"
        subprocess.run([PREFIX + "objcopy", "-O", "binary", "-j", ".iram0.text",
                        "base.elf", dump], cwd=self.dir, check=True)
        code = dump.read_bytes()
        self.assertEqual(image.count(code), 1)
        self.assertEqual(code.count(bytes.fromhex("20000042")), 1)
        changed = code.replace(bytes.fromhex("20000042"), bytes.fromhex("24000042"))
        (self.dir / "changed.elf").write_bytes(image.replace(code, changed))
        self.check(2, "=24000042", "RESULT UNKNOWN", elf="changed.elf")

    def test_stripped(self):
        subprocess.run([PREFIX + "strip", "-o", "stripped.elf", "base.elf"], cwd=self.dir, check=True)
        self.check(3, "found 0", elf="stripped.elf")


if __name__ == "__main__":
    unittest.main()
