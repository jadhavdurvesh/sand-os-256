"""A deliberately small 64-bit reference machine, used only as a comparison baseline for instruction counts.

It is an independent interpreter (it does not call Latticefire's ALU): 64-bit registers, wraparound arithmetic, and a RISC subset in which every
instruction costs one. It decodes the same Kethline words, so one assembler serves both machines, but it **rejects every operation outside the
subset** so a baseline kernel cannot quietly use a 256-bit feature. Cost model: a hypothetical single-issue 64-bit RISC with add, sub, mul
(low 64), mulhu (high 64), sltu and branch each costing one instruction. It is a baseline for counting, not a model of any real processor.
"""
from latticefire.machine import Machine, Fault, WORD
from latticefire.isa import decode, IllegalKeth

M = (1 << 64) - 1


def s64(x):
    return x - (1 << 64) if x >> 63 else x


ALLOWED = {"nop", "halt", "li", "add", "sub", "mul", "mulhu", "and", "or", "xor", "shl", "shr", "slt", "sltu", "not", "neg", "addi", "andi", "ori",
           "xori", "shli", "shri", "slti", "sltiu", "ld8", "ld16", "ld32", "ld64", "st8", "st16", "st32", "st64", "beq", "bne", "blt", "bge", "bltu",
           "bgeu", "jal", "jalr"}


class Machine64(Machine):
    def load(self, img):
        super().load(img)
        self.reg.r = [0] * 32
        self.r = [0] * 32
        self.r[2] = self.mem.size
        return self

    def step(self):
        pc = self.pc
        if pc % WORD:
            raise Fault("MISALIGNED_FETCH", pc)
        try:
            k = decode(self.mem.read(pc, WORD, pc, "x"))
        except IllegalKeth as e:
            raise Fault("ILLEGAL", pc, str(e))
        n, r = k.name, self.r
        if n not in ALLOWED:
            raise Fault("NOT_IN_BASELINE", pc, n)
        a, b, imm = r[k.ra], r[k.rb], k.imm & M
        wr, val, npc = None, 0, pc + WORD
        if n in ("add", "addi"): wr, val = k.rd, (a + (b if n == "add" else imm)) & M
        elif n == "sub": wr, val = k.rd, (a - b) & M
        elif n == "mul": wr, val = k.rd, a * b & M
        elif n == "mulhu": wr, val = k.rd, a * b >> 64
        elif n in ("and", "andi"): wr, val = k.rd, a & (b if n == "and" else imm)
        elif n in ("or", "ori"): wr, val = k.rd, a | (b if n == "or" else imm)
        elif n in ("xor", "xori"): wr, val = k.rd, a ^ (b if n == "xor" else imm)
        elif n in ("shl", "shli"):
            c = b if n == "shl" else k.imm & 0xFFFFFFFF; wr, val = k.rd, (a << c) & M if c < 64 else 0
        elif n in ("shr", "shri"):
            c = b if n == "shr" else k.imm & 0xFFFFFFFF; wr, val = k.rd, a >> c if c < 64 else 0
        elif n in ("slt", "slti"): wr, val = k.rd, int(s64(a) < s64(b if n == "slt" else imm))
        elif n in ("sltu", "sltiu"): wr, val = k.rd, int(a < (b if n == "sltu" else imm))
        elif n == "not": wr, val = k.rd, ~a & M
        elif n == "neg": wr, val = k.rd, -a & M
        elif n == "li": wr, val = k.rd, imm
        elif n.startswith("ld"):
            nb = int(n[2:]) // 8; ea = (a + k.imm) & M
            if ea % nb: raise Fault("MISALIGNED", pc)
            wr, val = k.rd, self.mem.read(ea, nb, pc)
        elif n.startswith("st"):
            nb = int(n[2:]) // 8; ea = (a + k.imm) & M
            if ea % nb: raise Fault("MISALIGNED", pc)
            self.mem.write(ea, nb, b, pc)
        elif n in ("beq", "bne", "blt", "bge", "bltu", "bgeu"):
            t = {"beq": a == b, "bne": a != b, "blt": s64(a) < s64(b), "bge": s64(a) >= s64(b), "bltu": a < b, "bgeu": a >= b}[n]
            if t: npc = pc + k.imm
        elif n == "jal": wr, val, npc = k.rd, pc + WORD, pc + k.imm
        elif n == "jalr": wr, val, npc = k.rd, pc + WORD, (a + k.imm) & M
        elif n == "halt": self.halted, self.stop_reason = True, "halt"
        if npc % WORD and not self.halted:
            raise Fault("MISALIGNED_FETCH", pc)
        if wr:
            r[wr] = val
            self.reg.r[wr] = val
        self.pc, self.count = npc, self.count + 1
        self.opcount[n] += 1
        if wr:
            self.written.add(wr)
