# SPDX-License-Identifier: Apache-2.0
"""Independent check of bf16_model.mul / add, written without reusing its code.

Every pass/fail in the cocotb benches compares the chip against bf16_model, so
the model itself has to be right. Here each BF16 input is decoded to float64
(subnormal inputs read as zero), the exact result is formed in float64, and it
is rounded back to BF16 with round-to-nearest-even, overflow to inf and flush
to signed zero below the normal range. float64 is exact for a BF16 x BF16
product (16-bit significand). For a BF16 + BF16 sum it is exact when the
exponents differ by 45 or less; beyond that the smaller operand is below half
an ulp of the larger, so both roundings give the larger operand.

Run: cd test && python -m pytest -q test_model_xcheck.py
"""
import os, sys
import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bf16_model as M  # noqa: E402

QNAN = 0x7FC0
def dec(h):
    h = np.asarray(h, dtype=np.uint32)
    s = (h >> 15) & 1; e = (h >> 7) & 0xFF; m = h & 0x7F
    v = np.where(e == 0, 0.0, (1 + m / 128.0) * np.exp2(e.astype(np.float64) - 127))
    v = np.where(e == 255, np.where(m == 0, np.inf, np.nan), v)
    return np.where(s == 1, -v, v), s, e, m

def enc(x, zero_sign):
    """float64 -> bf16, RNE with unbounded exponent, then overflow->inf, E<=0 -> signed 0."""
    out = np.zeros(x.shape, dtype=np.uint32)
    s = np.signbit(x).astype(np.uint32)
    ax = np.abs(x)
    fin = np.isfinite(ax) & (ax != 0)
    mf, ef = np.frexp(np.where(fin, ax, 1.0))
    q = np.rint(mf * 256.0).astype(np.int64)
    carry = q == 256
    q = np.where(carry, 128, q); ef = ef + carry
    E = ef - 1 + 127
    r = (s << 15) | (np.clip(E, 0, 255).astype(np.uint32) << 7) | (q.astype(np.uint32) & 0x7F)
    r = np.where(E >= 255, (s << 15) | 0x7F80, r)
    r = np.where(E <= 0, s << 15, r)
    out = np.where(fin, r, out)
    out = np.where(np.isinf(ax), (s << 15) | 0x7F80, out)
    out = np.where(np.isnan(x), QNAN, out)
    out = np.where(ax == 0, zero_sign << 15, out)
    return out

def ref_mul(a, b):
    va, sa, ea, _ = dec(a); vb, sb, eb, _ = dec(b)
    with np.errstate(invalid='ignore', over='ignore'):
        p = va * vb
    return enc(p, sa ^ sb)

def ref_add(a, b):
    va, sa, ea, _ = dec(a); vb, sb, eb, _ = dec(b)
    with np.errstate(invalid='ignore'):
        r = va + vb
    zs = np.where((va == 0) & (vb == 0), sa & sb, 0)   # exact cancel -> +0
    return enc(r, zs)

def mismatches(f_model, f_ref, a, b):
    ref = f_ref(a, b)
    return sum(f_model(int(x), int(y)) != int(r) for x, y, r in zip(a, b, ref))


def compare(f_model, f_ref, a, b):
    ref = f_ref(a, b)
    bad = [(int(x), int(y), f_model(int(x), int(y)), int(r))
           for x, y, r in zip(a, b, ref) if f_model(int(x), int(y)) != int(r)]
    msg = "\n".join("a=%04x b=%04x model=%04x ref=%04x" % t for t in bad[:10])
    assert not bad, f"{len(bad)} of {len(a)} mismatch:\n{msg}"


rng = np.random.default_rng(12345)
OPS = {"mul": (M.mul, ref_mul), "add": (M.add, ref_add)}


def pats(n):
    s = rng.integers(0, 2, n); e = rng.integers(0, 256, n); m = rng.integers(0, 128, n)
    return ((s << 15) | (e << 7) | m).astype(np.uint32)


MA, MB = (g.ravel() for g in np.meshgrid(np.arange(128), np.arange(128)))
SPECIALS = np.array([0x0000, 0x8000, 0x0001, 0x807f, 0x0080, 0x3f80, 0xbf80, 0x4000,
                     0x7f7f, 0xff7f, 0x7f80, 0xff80, 0x7fc0, 0x7f81, 0xffff, 0x3f81,
                     0x3fff, 0x0100, 0x7f00, 0x00ff], dtype=np.uint32)


def sweep(ea, eb, sgn):
    a = ((ea << 7) | MA).astype(np.uint32)
    b = ((sgn << 15) | (eb << 7) | MB).astype(np.uint32)
    return a, b


@pytest.mark.parametrize("op", ["mul", "add"])
def test_random_bit_patterns(op):
    compare(*OPS[op], pats(1_000_000), pats(1_000_000))


def test_add_close_exponents():
    n = 1_000_000
    e0 = rng.integers(1, 255, n)
    e1 = np.clip(e0 + rng.integers(-12, 13, n), 1, 254)
    s = rng.integers(0, 2, (2, n)); m = rng.integers(0, 128, (2, n))
    a = ((s[0] << 15) | (e0 << 7) | m[0]).astype(np.uint32)
    b = ((s[1] << 15) | (e1 << 7) | m[1]).astype(np.uint32)
    compare(M.add, ref_add, a, b)


@pytest.mark.parametrize("sgn", [0, 1])
@pytest.mark.parametrize("ea,eb", [(127, 127), (63, 64), (63, 65), (190, 191), (1, 127)])
def test_mul_all_mantissas(ea, eb, sgn):
    compare(M.mul, ref_mul, *sweep(ea, eb, sgn))


@pytest.mark.parametrize("sgn", [0, 1])
@pytest.mark.parametrize("ea,eb", [(130, 130 - d) for d in range(13)] +
                         [(1, 1), (2, 1), (254, 254), (254, 253)])
def test_add_all_mantissas(ea, eb, sgn):
    compare(M.add, ref_add, *sweep(ea, eb, sgn))


@pytest.mark.parametrize("op", ["mul", "add"])
def test_specials_grid(op):
    a, b = (g.ravel() for g in np.meshgrid(SPECIALS, SPECIALS))
    compare(*OPS[op], a, b)


@pytest.mark.parametrize("op", ["mul", "add"])
def test_catches_round_half_up(op, monkeypatch):
    """The check must fail a model that rounds ties up instead of to even."""
    rne = M._round
    def half_up(mant, g, sticky, e):
        return rne(mant, g, 1, e)        # sticky forced on: every tie rounds up
    a, b = sweep(127, 127, 0)
    f_model, f_ref = OPS[op]
    monkeypatch.setattr(M, "_round", half_up)
    assert mismatches(f_model, f_ref, a, b) > 0
