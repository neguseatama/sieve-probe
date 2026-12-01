"""Deterministic arithmetic for the distances.

The engine never uses floating point. Every probability is an exact
fraction, and the base-2 logarithm of a fraction comes from its own atanh
series carried out in exact fraction arithmetic, kept as a fixed-point
integer with a scale of 2^64. The same code path runs on every operating
system, so identical inputs give identical output bytes. Rounding to six
decimals happens once, right before the output, half-up, on integers.
"""

from fractions import Fraction

SCALE = 2 ** 64
SERIES_TERMS = 40
TIE = Fraction(1, 10 ** 9)  # distances closer than this share a rank


def _atanh_series(value):
    """atanh(value) = sum of value^(2k+1) / (2k+1), exact fractions.

    The engine only calls this for values below one third, where the series
    converges geometrically; the fixed number of terms keeps the error far
    below the fixed-point scale.
    """
    total = Fraction(0)
    power = value
    for term in range(SERIES_TERMS):
        total += power / (2 * term + 1)
        power *= value * value
    return total


_HALF_LN2 = _atanh_series(Fraction(1, 3))  # ln(2) = 2 * atanh(1/3)


def log2_fixed(value):
    """floor(log2(value) * SCALE) for an exact fraction value > 0."""
    if value <= 0:
        raise ValueError("log2 needs a positive fraction")
    shift = value.numerator.bit_length() - value.denominator.bit_length()
    unit = None
    for candidate in range(shift - 2, shift + 2):
        reduced = value / (Fraction(2) ** candidate)
        if 1 <= reduced < 2:
            unit = reduced
            break
    if unit is None:
        raise ValueError("the normalization window failed")
    ratio = (unit - 1) / (unit + 1)
    total = _atanh_series(ratio)
    return candidate * SCALE + (total * SCALE) // _HALF_LN2


def lg(value):
    """The fixed-point logarithm as an exact fraction (scale 2^-64)."""
    return Fraction(log2_fixed(value), SCALE)


def format6(value):
    """Six decimals, round half up, computed on integers only.

    `value` is an exact fraction; the only place where anything is rounded
    is this function, and it runs just before the output is written.
    """
    scaled = value * 10 ** 6
    whole, rest = divmod(scaled.numerator, scaled.denominator)
    if 2 * rest >= scaled.denominator:
        whole += 1
    return "%d.%06d" % divmod(whole, 10 ** 6)
