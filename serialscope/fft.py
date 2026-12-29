"""A radix-2 FFT, written out because the point is to be able to read it.

No numpy: a 4096-point sweep takes a few milliseconds in pure Python, which is fast enough
for a log file and slow enough that nobody mistakes this for a real-time DSP library.
"""

from __future__ import annotations

import cmath
import math


def _is_power_of_two(n: int) -> bool:
    return n > 0 and (n & (n - 1)) == 0


def next_power_of_two(n: int) -> int:
    p = 1
    while p < n:
        p <<= 1
    return p


def fft(values: list[float]) -> list[complex]:
    """Iterative Cooley-Tukey FFT. The input length must be a power of two.

    Bit-reversal permutation first, then log2(n) stages of butterflies. Using the recurrence
    for the twiddle factors per stage instead of calling cmath.exp n times is what keeps this
    quick enough to be useful.
    """
    n = len(values)
    if not _is_power_of_two(n):
        raise ValueError(f"FFT length must be a power of two, got {n}")
    data = [complex(v) for v in values]

    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            data[i], data[j] = data[j], data[i]

    length = 2
    while length <= n:
        angle = -2.0 * math.pi / length
        wlen = complex(math.cos(angle), math.sin(angle))
        for start in range(0, n, length):
            w = 1.0 + 0.0j
            half = length // 2
            for k in range(half):
                u = data[start + k]
                v = data[start + k + half] * w
                data[start + k] = u + v
                data[start + k + half] = u - v
                w *= wlen
        length <<= 1
    return data


def magnitudes(spectrum: list[complex]) -> list[float]:
    """One-sided amplitude spectrum in the same units as the input samples.

    The factor of 2/n is what makes a sine of amplitude A come back as A rather than as n/2
    times something; the DC and Nyquist bins are not doubled because they have no mirror.
    """
    n = len(spectrum)
    out = [abs(spectrum[0]) / n]
    for k in range(1, n // 2):
        out.append(2.0 * abs(spectrum[k]) / n)
    if n > 1:
        out.append(abs(spectrum[n // 2]) / n)
    return out


def hann(values: list[float]) -> list[float]:
    """Hann window, which trades frequency resolution for far less spectral leakage.

    Without it a tone that does not land exactly on a bin smears across its neighbours and a
    small real signal can hide under a big one's skirt. The 2/n scaling keeps amplitudes
    readable after windowing.
    """
    n = len(values)
    if n == 1:
        return list(values)
    return [v * (0.5 - 0.5 * math.cos(2.0 * math.pi * i / (n - 1))) for i, v in enumerate(values)]
