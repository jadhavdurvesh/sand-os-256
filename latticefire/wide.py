"""256-bit arithmetic helpers (Latticefire).

Two independent implementations of the 256-bit arithmetic contract (docs/05):
  * integer helpers (`u`, `s`, ...): host integers with explicit masking;
  * limb helpers (`L*` functions): four 64-bit limbs, least-significant first, with explicit carry and borrow,
    never relying on host integer width. Tests require the two to agree on boundary and random vectors.
"""
WIDTH = 256
MASK = (1 << WIDTH) - 1
SIGN = 1 << (WIDTH - 1)
LIMB = 64
LMASK = (1 << LIMB) - 1
NLIMBS = 4


def u(x):
    return x & MASK


def s(x):
    x &= MASK
    return x - (1 << WIDTH) if x & SIGN else x


def sext(x, bits):
    """Sign-extend a `bits`-wide value to 256 bits."""
    x &= (1 << bits) - 1
    return u(x - (1 << bits)) if x >> (bits - 1) else x


# ---- limb reference implementation -----------------------------------------------------------------------------
def to_limbs(x):
    x &= MASK
    return [(x >> (LIMB * i)) & LMASK for i in range(NLIMBS)]


def from_limbs(l):
    return sum(v << (LIMB * i) for i, v in enumerate(l))


def Ladd(a, b):
    out, c = [], 0
    for x, y in zip(a, b):
        t = x + y + c
        out.append(t & LMASK); c = t >> LIMB
    return out, c


def Lsub(a, b):
    out, br = [], 0
    for x, y in zip(a, b):
        t = x - y - br
        out.append(t & LMASK); br = 1 if t < 0 else 0
    return out, br


def Lcmp(a, b):
    for x, y in zip(reversed(a), reversed(b)):
        if x != y:
            return -1 if x < y else 1
    return 0


def Lmul_full(a, b):
    """Schoolbook product: 8 limbs."""
    out = [0] * (2 * NLIMBS)
    for i, x in enumerate(a):
        carry = 0
        for j, y in enumerate(b):
            t = out[i + j] + x * y + carry
            out[i + j] = t & LMASK; carry = t >> LIMB
        out[i + NLIMBS] += carry
    return out


def Lshl(a, n):
    if n >= WIDTH:
        return [0] * NLIMBS
    q, r = divmod(n, LIMB)
    out = [0] * NLIMBS
    for i in range(NLIMBS - 1, q - 1, -1):
        v = (a[i - q] << r) & LMASK
        if r and i - q - 1 >= 0:
            v |= a[i - q - 1] >> (LIMB - r)
        out[i] = v
    return out


def Lshr(a, n, fill=0):
    if n >= WIDTH:
        return [LMASK if fill else 0] * NLIMBS
    q, r = divmod(n, LIMB)
    out = [LMASK if fill else 0] * NLIMBS
    for i in range(NLIMBS - q):
        v = a[i + q] >> r
        hi = a[i + q + 1] if i + q + 1 < NLIMBS else (LMASK if fill else 0)
        if r:
            v |= (hi << (LIMB - r)) & LMASK
        out[i] = v
    return out


def Ldivmod(a, b):
    """Restoring long division, one bit per step; b must be non-zero."""
    q, r = [0] * NLIMBS, [0] * NLIMBS
    for bit in range(WIDTH - 1, -1, -1):
        r = Lshl(r, 1)
        r[0] |= (a[bit // LIMB] >> (bit % LIMB)) & 1
        if Lcmp(r, b) >= 0:
            r, _ = Lsub(r, b)
            q[bit // LIMB] |= 1 << (bit % LIMB)
    return q, r


def to_bytes(x):
    return u(x).to_bytes(32, "little")


def from_bytes(b):
    return int.from_bytes(b, "little")
