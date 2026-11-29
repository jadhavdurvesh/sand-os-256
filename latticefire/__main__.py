"""python3 -m latticefire opcodes | run FILE.kl [--trace]"""
import json, sys
from .isa import OPS, FORMATS


def opcodes():
    return json.dumps([{"mnemonic": n, "opcode": f"0x{o:02X}", "format": f, "operands": sorted(FORMATS[f][0]), "immediate": FORMATS[f][1]} for n, o, f in OPS], indent=1) + "\n"


def main(argv):
    if argv[:1] == ["opcodes"]:
        sys.stdout.write(opcodes()); return 0
    if argv[:1] == ["run"] and len(argv) >= 2:
        from veyrforge import assemble
        from .machine import Machine
        m = Machine(trace="--trace" in argv).load(assemble(open(argv[1]).read())).run()
        sys.stdout.write("".join(m.output))
        if m.trace:
            for t in m.trace:
                print(t, file=sys.stderr)
        print(f"[{m.stop_reason}] {m.count} instructions" + (f" fault={m.fault}" if m.fault else ""), file=sys.stderr)
        return 0 if m.stop_reason in ("halt", "exit") else 1
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
