import unittest
from latticefire import Machine, wide as w
from latticefire.machine import TEXT_BASE
from tests.helpers import run, read


def prog(body, data=".zero 64"):
    return f".text\n_start:\n{body}\n halt\n.data\nbuf: {data}\n"


class LoadStore(unittest.TestCase):
    def test_little_endian_and_all_widths(self):
        m = run(prog(" la a5, buf\n li a6, 0x0102030405060708090A0B0C0D0E0F101112131415161718191A1B1C1D1E1F20\n st256 a6, [a5]\n ld8 a7, [a5]\n ld64 a8, [a5 + 8]\n ld128 a9, [a5 + 16]\n ld256 a10, [a5]"))
        self.assertEqual(m.stop_reason, "halt")
        v = 0x0102030405060708090A0B0C0D0E0F101112131415161718191A1B1C1D1E1F20
        self.assertEqual(m.reg[7], 0x20)                         # least significant octet at the lowest address
        self.assertEqual(m.reg[8], (v >> 64) & ((1 << 64) - 1))
        self.assertEqual(m.reg[9], v >> 128)
        self.assertEqual(m.reg[10], v)

    def test_partial_stores_touch_only_their_bytes(self):
        m = run(prog(" la a5, buf\n li a6, -1\n st256 a6, [a5]\n li a7, 0\n st16 a7, [a5 + 2]\n ld256 a8, [a5]"))
        self.assertEqual(m.reg[8], w.MASK & ~(0xFFFF << 16))

    def test_sign_and_zero_extension(self):
        m = run(prog(" la a5, buf\n li a6, 0x80\n st8 a6, [a5]\n ld8 a7, [a5]\n lds8 a8, [a5]\n li a6, 0x80000000\n st32 a6, [a5 + 8]\n lds32 a9, [a5 + 8]\n ld32 a10, [a5 + 8]"))
        self.assertEqual(m.reg[7], 0x80)
        self.assertEqual(m.reg[8], w.MASK - 0x7F)
        self.assertEqual(m.reg[9], w.MASK - 0x7FFFFFFF)
        self.assertEqual(m.reg[10], 0x80000000)

    def test_zero_register_ignores_writes(self):
        m = run(prog(" li a0, 99\n addi a0, a0, 5\n mv a5, a0"))
        self.assertEqual((m.reg[0], m.reg[5]), (0, 0))


class Faults(unittest.TestCase):
    def fault(self, body, data=".zero 64"):
        m = run(prog(body, data))
        self.assertEqual(m.stop_reason, "fault", m.stop_reason)
        return m

    def test_misaligned_access(self):
        m = self.fault(" la a5, buf\n ld64 a6, [a5 + 4]")
        self.assertEqual(m.fault.cause, "MISALIGNED")

    def test_address_range_is_48_bits(self):
        m = self.fault(" li a5, 1\n shli a5, a5, 48\n ld8 a6, [a5]")
        self.assertEqual(m.fault.cause, "ADDR_RANGE")
        m = self.fault(" li a5, -8\n ld64 a6, [a5]")                       # negative effective address wraps far above 2^48
        self.assertEqual(m.fault.cause, "ADDR_RANGE")

    def test_outside_installed_ram(self):
        m = self.fault(" li a5, 0x200000\n ld8 a6, [a5]")
        self.assertEqual(m.fault.cause, "ACCESS")

    def test_permissions(self):
        self.assertEqual(self.fault(f" li a5, {TEXT_BASE}\n st8 a5, [a5]").fault.cause, "PERM")        # text is not writable
        self.assertEqual(self.fault(" la a5, buf\n jalr a0, a5, 0").fault.cause, "PERM")             # data is not executable
        self.assertEqual(self.fault(" li a5, 0x8000\n ld8 a6, [a5]").fault.cause, "PERM")            # unmapped

    def test_stack_is_mapped_and_sp_starts_at_top(self):
        m = run(prog(" addi sp, sp, -32\n li a5, 77\n st256 a5, [sp]\n ld256 a6, [sp]"))
        self.assertEqual(m.reg[6], 77)

    def test_illegal_instruction_faults(self):
        m = Machine()
        m.mem.ram[TEXT_BASE:TEXT_BASE + 8] = (0xFF << 56).to_bytes(8, "little")
        m.mem.map(TEXT_BASE, 4096, "rx")
        m.run()
        self.assertEqual((m.stop_reason, m.fault.cause), ("fault", "ILLEGAL"))

    def test_division_by_zero_is_a_fault(self):
        self.assertEqual(self.fault(" li a5, 3\n divu a6, a5, a0").fault.cause, "DIV_ZERO")

    def test_unknown_ecall(self):
        self.assertEqual(self.fault(" li a3, 99\n ecall").fault.cause, "BAD_ECALL")

    def test_faults_are_precise(self):
        """A faulting instruction changes no register, no memory and does not advance the pc."""
        for body, reg in ((" la a5, buf\n li a6, 5\n st64 a6, [a5 + 4]", 6), (" li a5, 9\n divu a6, a5, a0", 6), (" la a5, buf\n ld64 a6, [a5 + 4]", 6)):
            m = Machine().load(__import__("veyrforge").assemble(prog(body)))
            before_mem = None
            while True:
                pc = m.pc
                snap = (list(m.reg.r), bytes(m.mem.ram))
                try:
                    m.step()
                except Exception as f:
                    self.assertEqual(m.pc, pc)
                    self.assertEqual((list(m.reg.r), bytes(m.mem.ram)), snap)
                    break

    def test_misaligned_jump_target(self):
        m = self.fault(" li a5, 4100\n jalr a0, a5, 0")
        self.assertEqual(m.fault.cause, "MISALIGNED_FETCH")

    def test_run_off_the_end_of_text_faults(self):
        m = run(".text\n_start:\n nop")
        self.assertEqual(m.stop_reason, "fault")


class Determinism(unittest.TestCase):
    def test_same_program_same_trace(self):
        src = read("examples/fib256.kl")
        a, b = run(src, trace=True), run(src, trace=True)
        self.assertEqual(a.trace, b.trace)
        self.assertEqual(a.output, b.output)


if __name__ == "__main__":
    unittest.main()
