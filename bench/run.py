"""Run the suite, write docs/bench/results.json, and regenerate the tables in docs/24-evaluation-profile-0.md.

python3 -m bench.run          # rewrite results and tables
python3 -m bench.run --check  # fail if the committed results or tables are stale
"""
import json, os, sys, time
from .kernels import SUITE, run

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(root, "docs/bench/results.json")
DOC = os.path.join(root, "docs/24-evaluation-profile-0.md")
BEGIN, END = "<!-- BEGIN GENERATED TABLES -->", "<!-- END GENERATED TABLES -->"
NAMES = {"b64": "64-bit baseline", "a256": "256-bit", "w128": "256-bit, wmul (128-bit limbs)"}
# multiplier cost scenarios (cycles per mul/mulhu on 64 bits, per wmul 128x128, per mul/mulhu 256x256); every other instruction costs 1
SCENARIOS = [("equal cost", 3, 3, 3), ("slow growth", 3, 4, 5), ("quadratic latency (pessimistic bound)", 3, 12, 48)]


def measure():
    out = {}
    for name, build, variants in SUITE:
        out[name] = {v: run(build, v) for v in variants}
    return out


def weighted(r, kind, sc):
    _, m64, m128, m256 = sc
    mulc = {"b64": m64, "a256": m256, "w128": m256}[kind]
    return r["instructions"] - r["mul"] - r["mulhu"] - r["wmul"] + mulc * (r["mul"] + r["mulhu"]) + m128 * r["wmul"]


def tables(res):
    L = ["### Dynamic instruction counts", "", "| Kernel | Machine | Instructions | Static | Bytes read | Bytes written | Registers written | Ratio to baseline |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for name, rows in res.items():
        base = rows["b64"]["instructions"]
        for v, r in rows.items():
            L.append(f"| {name} | {NAMES[v]} | {r['instructions']:,} | {r['static']} | {r['read_bytes']:,} | {r['write_bytes']:,} | {r['regs_written']} | {base / r['instructions']:.2f}× fewer |" if v != "b64" else
                     f"| {name} | {NAMES[v]} | {r['instructions']:,} | {r['static']} | {r['read_bytes']:,} | {r['write_bytes']:,} | {r['regs_written']} | 1.00 |")
    L += ["", "### Multiplier-cost sensitivity (multiplication kernels)", "",
          "Cost = instructions, where `mul`/`mulhu` on 64 bits cost *m64*, `wmul` (128×128) costs *m128*, `mul`/`mulhu` on 256 bits cost *m256*, and everything else costs 1. "
          "Speed-up = baseline cost ÷ cost on the wide machine.", "", "| Scenario (m64, m128, m256) | Kernel | 256-bit mul/mulhu | wmul, 128-bit limbs |", "|---|---|---:|---:|"]
    for sc in SCENARIOS:
        for name, rows in res.items():
            if "bigmul" in name:
                b = weighted(rows["b64"], "b64", sc)
                L.append(f"| {sc[0]} ({sc[1]}, {sc[2]}, {sc[3]}) | {name} | {b / weighted(rows['a256'], 'a256', sc):.2f}× | {b / weighted(rows['w128'], 'w128', sc):.2f}× |")
    L += ["", "### State to save on a context switch (static)", "", "| Machine | Registers | Bits per register | Bytes |", "|---|---:|---:|---:|",
          "| 64-bit baseline | 32 | 64 | 256 |", "| Caelvyr profile 0 | 32 | 256 | 1,024 |", ""]
    return "\n".join(L)


def main(argv):
    t = time.time()
    res = measure()
    text = json.dumps(res, indent=1, sort_keys=True) + "\n"
    doc = open(DOC).read()
    i, j = doc.index(BEGIN), doc.index(END)
    newdoc = doc[:i + len(BEGIN)] + "\n\n" + tables(res) + "\n" + doc[j:]
    if "--check" in argv:
        ok = os.path.exists(RESULTS) and open(RESULTS).read() == text and newdoc == doc
        print("up to date" if ok else "STALE: run python3 -m bench.run"); return 0 if ok else 1
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    open(RESULTS, "w").write(text); open(DOC, "w").write(newdoc)
    print(f"wrote {RESULTS} and {DOC} in {time.time() - t:.1f}s"); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
