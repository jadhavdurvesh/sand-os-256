"""Kethline assembler and disassembler.

Syntax: `label:`, `mnemonic operands` (`;` or `#` starts a comment), registers a0..a31 (aliases zero, ra, sp), memory operands `[ra + imm]`,
lane suffixes `padd.64`, sections `.text` / `.data`, data directives `.byte .quad .u128 .aru .zero .align`, constants `.equ NAME, value`.
Pseudo-instructions: li (any 256-bit constant, or a symbol), la, mv, j, call, ret.
Branch and jal targets are labels, or a plain integer taken as a raw byte offset from the instruction.
"""
import re
from latticefire.isa import BY_NAME, Keth, encode, decode, LANE_CODE, LANES, NREGS, WORD, IllegalKeth
from latticefire.machine import Image, TEXT_BASE, ALIASES, align_up
from latticefire.wide import MASK


class AsmError(Exception):
    def __init__(self, line, msg):
        super().__init__(f"line {line}: {msg}")


def reg(tok, line):
    t = tok.strip().lower()
    if t in ALIASES:
        return ALIASES[t]
    m = re.fullmatch(r"a(\d+)", t)
    if m and int(m.group(1)) < NREGS:
        return int(m.group(1))
    raise AsmError(line, f"bad register {tok!r}")


def split_ops(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip()); cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def number(tok):
    return int(tok.replace("_", ""), 0)


def expr(tok, syms, line):
    tok = tok.strip()
    try:
        return number(tok)
    except ValueError:
        pass
    m = re.fullmatch(r"([A-Za-z_.][\w.]*)\s*(?:([+-])\s*(\w+))?", tok)
    if not m or m.group(1) not in syms:
        raise AsmError(line, f"cannot evaluate {tok!r}")
    v = syms[m.group(1)]
    if m.group(2):
        d = number(m.group(3)); v = v + d if m.group(2) == "+" else v - d
    return v


def li_chunks(v):
    v &= MASK
    return [(k, (v >> 32 * k) & 0xFFFFFFFF) for k in range(8) if (v >> 32 * k) & 0xFFFFFFFF]


def fits32(v):
    return -(1 << 31) <= v < 1 << 31


def parse(src):
    items, section = [], "text"
    for n, raw in enumerate(src.splitlines(), 1):
        line = re.split(r"[;#]", raw)[0].strip()
        while True:
            m = re.match(r"([A-Za-z_.][\w.]*):\s*(.*)", line)
            if not m:
                break
            items.append((section, "label", m.group(1), n)); line = m.group(2)
        if not line:
            continue
        head, _, rest = line.partition(" ")
        head = head.lower()
        if head in (".text", ".data"):
            section = head[1:]; continue
        items.append((section, head, rest.strip(), n))
    return items


def assemble(src: str) -> Image:
    items = parse(src)
    syms, equs = {}, {}
    sizes = {"text": 0, "data": 0}
    pend = []                                   # (section, offset, head, rest, line)
    for sec, head, rest, n in items:
        if head == "label":
            if rest in syms or rest in equs:
                raise AsmError(n, f"duplicate symbol {rest}")
            syms[rest] = (sec, sizes[sec]); continue
        if head == ".equ":
            a, _, b = rest.partition(",")
            equs[a.strip()] = expr(b, equs, n); continue
        off = sizes[sec]
        if sec == "text":
            if head == "li":
                ops = split_ops(rest)
                if len(ops) != 2:
                    raise AsmError(n, "li needs 2 operands")
                try:
                    v = expr(ops[1], equs, n)
                    sz = 1 if fits32(v) else 1 + len(li_chunks(v))
                except AsmError:
                    sz = 1                      # a label: la
            elif head in ("la", "mv", "j", "call", "ret") or head.split(".")[0] in BY_NAME or head in BY_NAME:
                sz = 1
            else:
                raise AsmError(n, f"unknown mnemonic {head}")
            sizes["text"] += sz * WORD
        else:
            sizes["data"] += data_size(head, rest, n, off)
        pend.append((sec, off, head, rest, n))
    data_base = align_up(TEXT_BASE + sizes["text"])
    allsyms = dict(equs)
    for k, (sec, off) in syms.items():
        allsyms[k] = (TEXT_BASE if sec == "text" else data_base) + off
    text, data = bytearray(), bytearray()
    for sec, off, head, rest, n in pend:
        if sec == "text":
            for k in emit_text(head, rest, n, TEXT_BASE + off, allsyms):
                text += encode(k).to_bytes(WORD, "little")
        else:
            emit_data(head, rest, n, data, allsyms)
    entry = allsyms.get("_start", TEXT_BASE)
    return Image(bytes(text), bytes(data), data_base, entry, {k: v for k, v in allsyms.items() if k in syms})


def data_size(head, rest, n, off):
    if head == ".align":
        a = number(rest); return (-off) % a
    ops = split_ops(rest)
    per = {".byte": 1, ".quad": 8, ".u128": 16, ".aru": 32}
    if head in per:
        return per[head] * len(ops)
    if head == ".zero":
        return number(rest)
    raise AsmError(n, f"unknown directive {head}")


def emit_data(head, rest, n, out, syms):
    if head == ".align":
        out += bytes((-len(out)) % number(rest)); return
    if head == ".zero":
        out += bytes(number(rest)); return
    w = {".byte": 1, ".quad": 8, ".u128": 16, ".aru": 32}[head]
    for tok in split_ops(rest):
        v = expr(tok, syms, n)
        if not -(1 << (8 * w - 1)) <= v < 1 << (8 * w):
            raise AsmError(n, f"{tok} does not fit {8 * w} bits")
        out += (v & ((1 << 8 * w) - 1)).to_bytes(w, "little")


def mem_operand(tok, syms, line):
    m = re.fullmatch(r"\[\s*(\w+)\s*(?:([+-])\s*([^\]]+))?\]", tok.strip())
    if not m:
        raise AsmError(line, f"bad memory operand {tok!r}")
    imm = 0
    if m.group(2):
        imm = expr(m.group(3), syms, line); imm = imm if m.group(2) == "+" else -imm
    return reg(m.group(1), line), imm


def target(tok, pc, syms, line):
    try:
        return number(tok)                       # raw offset
    except ValueError:
        return expr(tok, syms, line) - pc


def emit_text(head, rest, n, pc, syms):
    ops = split_ops(rest)
    def need(c):
        if len(ops) != c:
            raise AsmError(n, f"{head} takes {c} operands, got {len(ops)}")
    try:
        if head == "li" or head == "la":
            need(2); rd = reg(ops[0], n); v = expr(ops[1], syms, n)
            if head == "la" or fits32(v):
                return [Keth("li", rd, 0, 0, 0, v)]
            ch = li_chunks(v)
            return [Keth("li", rd, 0, 0, 0, 0)] + [Keth("ins32", rd, 0, 0, k, c) for k, c in ch]
        if head == "mv":
            need(2); return [Keth("addi", reg(ops[0], n), reg(ops[1], n))]
        if head == "j":
            need(1); return [Keth("jal", 0, 0, 0, 0, target(ops[0], pc, syms, n))]
        if head == "call":
            need(1); return [Keth("jal", 1, 0, 0, 0, target(ops[0], pc, syms, n))]
        if head == "ret":
            need(0); return [Keth("jalr", 0, 1)]
        base, _, lane = head.partition(".")
        if base not in BY_NAME:
            raise AsmError(n, f"unknown mnemonic {head}")
        fmt = BY_NAME[base][1]
        aux = 0
        if fmt in ("lrrr", "lrri"):
            if int(lane or 0) not in LANE_CODE:
                raise AsmError(n, f"{base} needs a lane suffix .128/.64/.32")
            aux = LANE_CODE[int(lane)]
        elif lane:
            raise AsmError(n, f"{base} takes no lane suffix")
        if fmt == "none":
            need(0); return [Keth(base)]
        if fmt in ("rrr", "lrrr"):
            need(3); return [Keth(base, reg(ops[0], n), reg(ops[1], n), reg(ops[2], n), aux)]
        if fmt == "rr":
            need(2); return [Keth(base, reg(ops[0], n), reg(ops[1], n))]
        if fmt in ("rri", "lrri"):
            need(3); return [Keth(base, reg(ops[0], n), reg(ops[1], n), 0, aux, expr(ops[2], syms, n))]
        if fmt == "ri":
            need(2); return [Keth(base, reg(ops[0], n), 0, 0, 0, expr(ops[1], syms, n))]
        if fmt == "rik":
            need(3); return [Keth(base, reg(ops[0], n), 0, 0, number(ops[2]), expr(ops[1], syms, n))]
        if fmt == "load":
            need(2); ra, imm = mem_operand(ops[1], syms, n); return [Keth(base, reg(ops[0], n), ra, 0, 0, imm)]
        if fmt == "store":
            need(2); ra, imm = mem_operand(ops[1], syms, n); return [Keth(base, 0, ra, reg(ops[0], n), 0, imm)]
        if fmt == "branch":
            need(3); return [Keth(base, 0, reg(ops[0], n), reg(ops[1], n), 0, target(ops[2], pc, syms, n))]
        if fmt == "jal":
            need(2); return [Keth("jal", reg(ops[0], n), 0, 0, 0, target(ops[1], pc, syms, n))]
    except ValueError as e:
        raise AsmError(n, str(e))
    raise AsmError(n, f"cannot assemble {head}")


R = lambda i: f"a{i}"


def format_keth(k: Keth) -> str:
    f = k.fmt
    name = k.name + (f".{LANES[k.aux]}" if f in ("lrrr", "lrri") else "")
    if f == "none": return name
    if f in ("rrr", "lrrr"): return f"{name} {R(k.rd)}, {R(k.ra)}, {R(k.rb)}"
    if f == "rr": return f"{name} {R(k.rd)}, {R(k.ra)}"
    if f in ("rri", "lrri"): return f"{name} {R(k.rd)}, {R(k.ra)}, {k.imm}"
    if f == "ri": return f"{name} {R(k.rd)}, {k.imm}"
    if f == "rik": return f"{name} {R(k.rd)}, {k.imm:#x}, {k.aux}"
    if f == "load": return f"{name} {R(k.rd)}, [{R(k.ra)} + {k.imm}]"
    if f == "store": return f"{name} {R(k.rb)}, [{R(k.ra)} + {k.imm}]"
    if f == "branch": return f"{name} {R(k.ra)}, {R(k.rb)}, {k.imm}"
    if f == "jal": return f"{name} {R(k.rd)}, {k.imm}"
    raise ValueError(f)


def disassemble(text: bytes, base=TEXT_BASE) -> str:
    out = []
    for i in range(0, len(text), WORD):
        w = int.from_bytes(text[i:i + WORD], "little")
        try:
            out.append(f"{base + i:#08x}: {format_keth(decode(w))}")
        except IllegalKeth as e:
            out.append(f"{base + i:#08x}: .illegal {w:#018x}  ; {e}")
    return "\n".join(out)
