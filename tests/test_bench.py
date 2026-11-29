import re, unittest
from latticefire import Machine
from veyrforge import assemble
from bench.baseline64 import Machine64
from bench import kernels, run as benchrun
from tests.helpers import run as asm_run


class Baseline(unittest.TestCase):
    def test_rejects_operations_outside_the_64_bit_subset(self):
        for op in ("padd.64 a6, a5, a5", "wmul a6, a5, a5", "fhi a6, a5", "ld256 a6, [a2]", "divu a6, a5, a5", "ins32 a6, 1, 0", "rol a6, a5, a5"):
            m = Machine64().load(assemble(f".text\n_start:\n li a5, 3\n {op}\n halt")).run()
            self.assertEqual((m.stop_reason, m.fault.cause), ("fault", "NOT_IN_BASELINE"), op)

    def test_registers_wrap_at_64_bits(self):
        m = Machine64().load(assemble(".text\n_start:\n li a5, -1\n addi a6, a5, 1\n mul a7, a5, a5\n mulhu a8, a5, a5\n shli a9, a5, 63\n halt")).run()
        self.assertEqual((m.r[6], m.r[7], m.r[8], m.r[9]), (0, 1, 2**64 - 2, 2**63))

    def test_same_baseline_program_agrees_on_both_machines(self):
        """The 64-bit vector-add kernel never overflows 64 bits in a way the two machines treat differently (it stores 64 bits), so both must agree."""
        asm, setup, check = kernels.vecadd(256, "b64")
        img = assemble(asm)
        for cls in (Machine64, Machine):
            m = cls().load(img); setup(m, img); m.run(); check(m, img)


class Suite(unittest.TestCase):
    def test_every_kernel_is_correct_on_every_machine(self):
        res = benchrun.measure()                  # run() asserts each result against Python before returning
        self.assertEqual(len(res), 8)
        for rows in res.values():
            for r in rows.values():
                self.assertGreater(r["instructions"], 0)

    def test_committed_results_and_tables_are_current(self):
        self.assertEqual(benchrun.main(["--check"]), 0)

    def test_claimed_inner_loop_lengths(self):
        """docs/24 says the 64-bit and 256-bit-limb inner loops take 15 instructions and the wmul loop 12."""
        def inner(variant):
            asm, *_ = kernels.bigmul(512, variant)
            tail = asm.split("inner:\n")[1].split("bne a12, a0, inner")[0]
            return len([l for l in tail.splitlines() if l.strip()]) + 1          # + the closing branch
        self.assertEqual((inner("b64"), inner("a256"), inner("w128")), (15, 15, 12))

    def test_multiplication_work_scales_as_n_squared_in_limbs(self):
        res = benchrun.measure()
        r = {n: v["b64"]["mul"] for n, v in res.items() if n.startswith("bigmul")}
        self.assertEqual((r["bigmul-512"], r["bigmul-1024"], r["bigmul-2048"]), (8 * 8, 16 * 16, 32 * 32))


if __name__ == "__main__":
    unittest.main()
