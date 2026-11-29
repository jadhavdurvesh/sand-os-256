import json, subprocess, sys, unittest
from latticefire import Machine, wide as w
from latticefire.isa import OPS, decode
from latticefire.machine import TEXT_BASE
from veyrforge import assemble, disassemble, AsmError
from tests.helpers import run, read
from tests.test_isa import sample
from veyrforge.asm import format_keth


class RoundTrip(unittest.TestCase):
    def test_every_operation_disassembles_and_reassembles_identically(self):
        from latticefire.isa import encode
        for n, _, _ in OPS:
            k = sample(n)
            text = format_keth(k)
            img = assemble(".text\n" + text)
            self.assertEqual(int.from_bytes(img.text, "little"), encode(k), (n, text))

    def test_disassembly_of_a_program_reassembles_to_the_same_bytes(self):
        img = assemble(read("examples/fib256.kl"))
        lines = [l.split(": ", 1)[1] for l in disassemble(img.text).splitlines()]
        again = assemble(".text\n" + "\n".join(lines))
        self.assertEqual(again.text, img.text)


class Assembler(unittest.TestCase):
    def test_li_expands_to_the_exact_constant(self):
        for v in (0, 1, -1, 2**31 - 1, 2**31, -2**31, -2**31 - 1, w.MASK, w.SIGN, 2**255 - 1, 0xDEADBEEF << 200 | 0x12345):
            m = run(f".text\n_start:\n li a5, {v}\n halt")
            self.assertEqual(m.reg[5], v & w.MASK, hex(v))

    def test_labels_branches_and_calls(self):
        m = run(""".text
_start:
  li a5, 0
  li a6, 10
loop:
  addi a5, a5, 3
  addi a6, a6, -1
  bne a6, a0, loop
  call twice
  halt
twice:
  add a5, a5, a5
  ret""")
        self.assertEqual((m.stop_reason, m.reg[5]), ("halt", 60))

    def test_equ_and_data_directives(self):
        m = run(""".equ N, 5
.text
_start:
  la a5, tbl
  ld256 a6, [a5 + 32]
  ld64 a7, [a5 + 64]
  ld8 a8, [a5 + 72]
  li a9, N
  halt
.data
tbl: .aru 1, 2
.quad 0x1122334455667788
.byte 0xAB""")
        self.assertEqual((m.reg[6], m.reg[7], m.reg[8], m.reg[9]), (2, 0x1122334455667788, 0xAB, 5))

    def test_errors_are_reported_with_line_numbers(self):
        for src in (".text\n frob a1, a2", ".text\n add a1, a2", ".text\n add a1, a2, a99", ".text\n padd a1, a2, a3", ".text\n add.64 a1, a2, a3",
                    ".text\n li a1, undefined_symbol", ".text\nx:\nx:\n nop", ".text\n ld64 a1, a2", ".data\n .byte 300", ".text\n addi a1, a2, 4294967296"):
            with self.assertRaises((AsmError, ValueError)):
                assemble(src)
        try:
            assemble(".text\n nop\n frob a1")
        except AsmError as e:
            self.assertIn("line 3", str(e))

    def test_comments_and_blank_lines(self):
        m = run(".text ; a section\n\n_start: # entry\n li a5, 4 ; four\n halt")
        self.assertEqual(m.reg[5], 4)

    def test_entry_point_is_start(self):
        img = assemble(".text\n nop\n_start:\n halt")
        self.assertEqual(img.entry, TEXT_BASE + 8)


class Examples(unittest.TestCase):
    def out(self, path):
        m = run(read(path))
        self.assertIn(m.stop_reason, ("halt", "exit"), m.fault)
        return m.output

    def test_fibonacci_370_is_the_largest_that_fits(self):
        a, b = 0, 1
        for _ in range(370):
            a, b = b, a + b
        self.assertLess(a, 2**256); self.assertGreaterEqual(a + b, 2**256)
        self.assertEqual(self.out("examples/fib256.kl"), [f"{a}\n"])

    def test_factorial_57(self):
        import math
        self.assertLess(math.factorial(57), 2**256); self.assertGreaterEqual(math.factorial(58), 2**256)
        self.assertEqual(self.out("examples/factorial256.kl"), [f"{math.factorial(57)}\n"])

    def test_paired_lane_add_versus_scalar_add(self):
        a = 0xFFFFFFFFFFFFFFFF0000000000000001FFFFFFFFFFFFFFFF0000000000000002
        b = 0x0000000000000001000000000000000200000000000000010000000000000003
        lanes = 0
        for i in range(4):
            lanes |= (((a >> 64 * i) + (b >> 64 * i)) & (2**64 - 1)) << 64 * i
        self.assertNotEqual(lanes, (a + b) & w.MASK)                       # the example is chosen so carries differ
        self.assertEqual(self.out("examples/pairs.kl"), [f"{lanes}\n", f"{(a + b) & w.MASK}\n"])

    def test_widening_multiply(self):
        x = 2**128 - 1
        self.assertEqual(self.out("examples/wmul.kl"), [f"{x * x}\n"])


class Spec(unittest.TestCase):
    def test_generated_opcode_table_is_current(self):
        out = subprocess.run([sys.executable, "-m", "latticefire", "opcodes"], capture_output=True, text=True, check=True).stdout
        self.assertEqual(out, read("specifications/caelvyr-v0-ops.json"),
                         "specifications/caelvyr-v0-ops.json is stale: run `python3 -m latticefire opcodes > specifications/caelvyr-v0-ops.json`")
        self.assertEqual(len(json.loads(out)), len(OPS))


if __name__ == "__main__":
    unittest.main()
