# 20 — Architecture decision register

**Codename:** Caelvyr

Statuses: Open, Proposed, Accepted, Superseded, Rejected.

### C256-001 — Project independence
**Status:** Accepted. SAND-256 is an independent architecture in the SAND family. Shared principles do not imply shared ISA or ABI.

### C256-002 — Scalar width
**Status:** Proposed; implemented. General-purpose scalar target is 256 bits.

### C256-003 — Subfield model
**Status:** Proposed; implemented in Latticefire profile 0. Subfields are operands, not views: an Aru is a high and a low 128-bit field, instructions name a lane width of 128, 64 or 32 bits, lane 0 is least significant, the whole register is always written, and nothing aliases. See [23](23-profile-0-specification.md) §4. Alternatives not yet evaluated: register views, register groups.

### C256-004 — Register inventory
**Status:** Proposed; implemented. 32 Aru (`a0`–`a31`), `a0` hardwired to zero, `ra` = a1, `sp` = a2, no condition flags, 64-bit `pc`. Reset values in [23](23-profile-0-specification.md) §1.

### C256-005 — Address widths
**Status:** Proposed; implemented. 48-bit virtual address in the low bits of an Aru (higher bits must be zero), physical memory equal to installed RAM, no translation.

### C256-006 — Instruction encoding
**Status:** Proposed; implemented. Fixed 64-bit word, 32-bit immediate, strict decoding of unused fields. Variable and hybrid formats have not been compared, so code density is unmeasured.

### C256-007 — Endianness and alignment
**Status:** Proposed; implemented. Little-endian; natural alignment required for 2- to 32-byte accesses; 8-byte-aligned instruction fetch.

### C256-008 — Privilege and events
**Status:** Open; partly addressed. Reset and precise synchronous faults are defined and tested; privilege domains, interrupts and trap return are Deferred.

### C256-009 — ABI
**Status:** Open. Only a provisional host-call stub exists (`ecall`, call number in a3). Calling convention, executable format and wide-value passing are not decided.

Every accepted decision must include context, alternatives, rationale, consequences, affected specifications, and conformance tests.
