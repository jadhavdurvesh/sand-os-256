"""Latticefire: the executable reference for Caelvyr profile 0 (sequential, single core, precise faults)."""
from collections import Counter
from dataclasses import dataclass, field
from . import wide
from .isa import decode, IllegalKeth, MEM_BYTES, LANES, NREGS, WORD
from .wide import MASK, u, s, sext

ADDR_BITS = 48                     # implemented virtual address width (C256-005, proposed); physical = installed RAM
TEXT_BASE = 0x1000
PAGE = 4096
STACK_BYTES = 64 * 1024
M128 = (1 << 128) - 1
ALIASES = {"zero": 0, "ra": 1, "sp": 2}


def align_up(x, a=PAGE):
    return (x + a - 1) // a * a


class Fault(Exception):
    def __init__(self, cause, pc, detail=""):
        super().__init__(f"{cause} at pc={pc:#x} {detail}".strip())
        self.cause, self.pc, self.detail = cause, pc, detail


@dataclass
class Image:
    text: bytes = b""
    data: bytes = b""
    data_base: int = 0
    entry: int = TEXT_BASE
    symbols: dict = field(default_factory=dict)


class Aruvane:
    """The register file: 32 Aru of 256 bits; a0 reads as zero and ignores writes."""
    def __init__(self):
        self.r = [0] * NREGS

    def __getitem__(self, i):
        return self.r[i]

    def __setitem__(self, i, v):
        if i:
            self.r[i] = u(v)


class Memory:
    def __init__(self, size):
        self.size, self.ram, self.regions = size, bytearray(size), []
        self.rbytes = self.wbytes = 0          # data traffic (instruction fetch excluded)

    def map(self, base, length, perms):
        self.regions.append((base, base + length, perms))

    def check(self, addr, n, perm, pc):
        if addr >> ADDR_BITS:
            raise Fault("ADDR_RANGE", pc, f"address {addr:#x} exceeds {ADDR_BITS} bits")
        if addr + n > self.size:
            raise Fault("ACCESS", pc, f"address {addr:#x} outside installed RAM")
        for lo, hi, p in self.regions:
            if lo <= addr and addr + n <= hi:
                if perm in p:
                    return
                raise Fault("PERM", pc, f"{perm} denied at {addr:#x}")
        raise Fault("PERM", pc, f"{perm} to unmapped {addr:#x}")

    def read(self, addr, n, pc, perm="r"):
        self.check(addr, n, perm, pc)
        if perm == "r":
            self.rbytes += n
        return int.from_bytes(self.ram[addr:addr + n], "little")

    def write(self, addr, n, value, pc):
        self.check(addr, n, "w", pc)
        self.wbytes += n
        self.ram[addr:addr + n] = (value & ((1 << 8 * n) - 1)).to_bytes(n, "little")


# ---- ALU: the contract of docs/05 ---------------------------------------------------------------------------------------
def shift_count(c):
    return c                       # a count is the full unsigned register value; >= 256 saturates


def alu(name, a, b, pc=0):
    """a, b are 256-bit unsigned values; returns the 256-bit result."""
    if name == "add": return u(a + b)
    if name == "sub": return u(a - b)
    if name == "mul": return u(a * b)
    if name == "mulhu": return (a * b) >> 256
    if name in ("divu", "remu", "divs", "rems") and b == 0:
        raise Fault("DIV_ZERO", pc)
    if name == "divu": return a // b
    if name == "remu": return a % b
    if name in ("divs", "rems"):
        x, y = s(a), s(b)
        if x == -(1 << 255) and y == -1:           # the one overflowing case: quotient wraps to MIN, remainder 0
            return u(x) if name == "divs" else 0
        q = abs(x) // abs(y) * (1 if (x < 0) == (y < 0) else -1)   # truncate toward zero
        return u(q) if name == "divs" else u(x - q * y)
    if name == "and": return a & b
    if name == "or": return a | b
    if name == "xor": return a ^ b
    if name == "shl": return u(a << b) if b < 256 else 0
    if name == "shr": return a >> b if b < 256 else 0
    if name == "sar": return u(s(a) >> min(b, 255))
    if name == "rol": b %= 256; return u(a << b | a >> (256 - b)) if b else a
    if name == "ror": b %= 256; return u(a >> b | a << (256 - b)) if b else a
    if name == "slt": return int(s(a) < s(b))
    if name == "sltu": return int(a < b)
    raise KeyError(name)


def lanes_of(x, w):
    return [(x >> i) & ((1 << w) - 1) for i in range(0, 256, w)]


def join(ls, w):
    return sum(v << (w * i) for i, v in enumerate(ls))


def lane_op(name, a, b, w):
    mk = (1 << w) - 1
    f = {"padd": lambda x, y: (x + y) & mk, "psub": lambda x, y: (x - y) & mk, "pmul": lambda x, y: (x * y) & mk,
         "pminu": min, "pmaxu": max, "pceq": lambda x, y: mk if x == y else 0, "pcltu": lambda x, y: mk if x < y else 0}[name]
    return join([f(x, y) for x, y in zip(lanes_of(a, w), lanes_of(b, w))], w)


def lane_shift(name, a, count, w):
    """Shift every w-bit lane of `a` by the same count; a count of w or more empties the lane."""
    mk = (1 << w) - 1
    f = (lambda x: (x << count) & mk) if name == "pshli" else (lambda x: x >> count)
    return join([f(x) if count < w else 0 for x in lanes_of(a, w)], w)


RR = {"add", "sub", "mul", "mulhu", "divu", "remu", "divs", "rems", "and", "or", "xor", "shl", "shr", "sar", "rol", "ror", "slt", "sltu"}
RI = {"addi": "add", "andi": "and", "ori": "or", "xori": "xor", "shli": "shl", "shri": "shr", "sari": "sar", "slti": "slt", "sltiu": "sltu"}
BRANCH = {"beq": lambda a, b: a == b, "bne": lambda a, b: a != b, "blt": lambda a, b: s(a) < s(b), "bge": lambda a, b: s(a) >= s(b),
          "bltu": lambda a, b: a < b, "bgeu": lambda a, b: a >= b}


class Machine:
    def __init__(self, ram=1 << 20, trace=False):
        self.mem, self.reg = Memory(ram), Aruvane()
        self.pc, self.count, self.opcount = TEXT_BASE, 0, Counter()
        self.written = set()                   # distinct destination registers (a0 excluded), for state-footprint measurements
        self.halted, self.stop_reason, self.fault, self.exit_code, self.output = False, None, None, None, []
        self.trace = [] if trace else None

    # ---- loading --------------------------------------------------------------------------------------------------------
    def load(self, img: Image):
        m = self.mem
        m.ram[TEXT_BASE:TEXT_BASE + len(img.text)] = img.text
        m.map(TEXT_BASE, align_up(len(img.text)), "rx")
        if img.data:
            m.ram[img.data_base:img.data_base + len(img.data)] = img.data
            m.map(img.data_base, align_up(len(img.data)), "rw")
        m.map(m.size - STACK_BYTES, STACK_BYTES, "rw")
        self.pc = img.entry
        self.reg[2] = m.size
        self.symbols = img.symbols
        return self

    # ---- execution ------------------------------------------------------------------------------------------------------
    def step(self):
        pc = self.pc
        if pc % WORD:
            raise Fault("MISALIGNED_FETCH", pc)
        word = self.mem.read(pc, WORD, pc, "x")
        try:
            k = decode(word)
        except IllegalKeth as e:
            raise Fault("ILLEGAL", pc, str(e))
        R, name = self.reg, k.name
        a, b = R[k.ra], R[k.rb]
        imm = sext(k.imm, 32)
        wr, val, npc, store = None, 0, pc + WORD, None

        if name in RR:
            wr, val = k.rd, alu(name, a, b, pc)
        elif name in RI:
            op = RI[name]
            wr, val = k.rd, alu(op, a, k.imm & 0xFFFFFFFF if op in ("shl", "shr", "sar") else imm, pc)
        elif name == "li":
            wr, val = k.rd, imm
        elif name == "ins32":
            cur = R[k.rd]; sh = 32 * k.aux
            wr, val = k.rd, (cur & ~(0xFFFFFFFF << sh) & MASK) | (k.imm << sh)
        elif name == "not":
            wr, val = k.rd, u(~a)
        elif name == "neg":
            wr, val = k.rd, u(-a)
        elif name in ("padd", "psub", "pmul", "pminu", "pmaxu", "pceq", "pcltu"):
            wr, val = k.rd, lane_op(name, a, b, LANES[k.aux])
        elif name in ("pshli", "pshri"):
            w = LANES[k.aux]
            wr, val = k.rd, lane_shift(name, a, k.imm & 0xFFFFFFFF, w)
        elif name == "fhi":
            wr, val = k.rd, a >> 128
        elif name == "flo":
            wr, val = k.rd, a & M128
        elif name == "fpair":
            wr, val = k.rd, (a & M128) << 128 | (b & M128)
        elif name == "fswap":
            wr, val = k.rd, (a & M128) << 128 | a >> 128
        elif name == "wmul":
            wr, val = k.rd, (a & M128) * (b & M128)
        elif name in MEM_BYTES:
            n = MEM_BYTES[name]
            ea = u(a + imm)
            if n > 1 and ea % n:
                raise Fault("MISALIGNED", pc, f"{name} at {ea:#x}")
            if name.startswith("ld"):
                v = self.mem.read(ea, n, pc)
                wr, val = k.rd, sext(v, 8 * n) if name.startswith("lds") else v
            else:
                self.mem.check(ea, n, "w", pc)
                store = (ea, n, b)
        elif name in BRANCH:
            if BRANCH[name](a, b):
                npc = pc + k.imm
        elif name == "jal":
            wr, val, npc = k.rd, pc + WORD, pc + k.imm
        elif name == "jalr":
            wr, val, npc = k.rd, pc + WORD, u(a + imm)
        elif name == "nop":
            pass
        elif name == "halt":
            self.halted, self.stop_reason = True, "halt"
        elif name == "ecall":
            self._ecall(pc)
        else:  # pragma: no cover
            raise Fault("ILLEGAL", pc, name)
        if npc % WORD and not self.halted:
            raise Fault("MISALIGNED_FETCH", pc, f"target {npc:#x}")
        # ---- commit (nothing above has changed architectural state) ----
        if store:
            self.mem.write(*store[:2], store[2], pc)
        if wr is not None:
            R[wr] = val
            if wr:
                self.written.add(wr)
        if self.trace is not None:
            self.trace.append({"pc": pc, "op": name, "rd": wr, "val": val if wr is not None else None, "store": store})
        self.pc, self.count = npc, self.count + 1
        self.opcount[name] += 1

    def _ecall(self, pc):
        n, arg = self.reg[3], self.reg[4]
        if n == 0:
            self.halted, self.stop_reason, self.exit_code = True, "exit", arg
        elif n == 1:
            self.output.append(chr(arg & 0xFF))
        elif n == 2:
            self.output.append(str(arg) + "\n")
        else:
            raise Fault("BAD_ECALL", pc, f"unknown call {n}")

    def run(self, limit=5_000_000):
        while not self.halted and self.count < limit:
            try:
                self.step()
            except Fault as f:
                self.halted, self.stop_reason, self.fault = True, "fault", f
                break
        if not self.halted:
            self.stop_reason = "limit"
        return self
