"""Read a serial log, find out what is actually in it."""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass

from .fft import fft, hann, magnitudes, next_power_of_two


@dataclass
class Analysis:
    samples: int
    sample_rate: float
    padded_to: int
    dominant_hz: float
    dominant_amplitude: float
    peaks: list[tuple[float, float]]
    noise_floor: float
    snr_db: float
    mean: float
    stdev: float
    notes: list[str]


def load_values(path: str) -> tuple[list[float], float | None]:
    """Read numbers from a log file, one sample per line.

    Accepts a bare value per line, or `time,value` where the first column is seconds. When a
    time column is present the sample rate is measured from it instead of being guessed, which
    matters because a serial log with a `delay()` in the loop rarely runs at the rate you
    think it does.
    """
    values: list[float] = []
    times: list[float] = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p for p in line.replace(";", ",").split(",") if p.strip()]
            if len(parts) == 1:
                values.append(float(parts[0]))
            elif len(parts) >= 2:
                times.append(float(parts[0]))
                values.append(float(parts[1]))
    if not values:
        raise ValueError(f"{path} holds no numbers")
    rate = None
    if len(times) >= 3:
        deltas = [b - a for a, b in zip(times, times[1:]) if b > a]
        if deltas:
            rate = 1.0 / statistics.median(deltas)
    return values, rate


def analyse(values: list[float], sample_rate: float, peak_count: int = 5) -> Analysis:
    """Spectrum of a record, with the peaks that are worth telling a person about.

    The mean is removed first: a sensor sitting at 2000 counts would otherwise put all of its
    energy in the DC bin and swamp everything else. The record is padded with zeros to the next
    power of two, which is a real limitation rather than a trick: zero padding interpolates the
    spectrum, it does not add resolution, and the README says so.
    """
    if len(values) < 8:
        raise ValueError("need at least 8 samples to say anything about a spectrum")
    if sample_rate <= 0:
        raise ValueError("sample rate must be positive")

    mean = statistics.fmean(values)
    stdev = statistics.pstdev(values)
    centred = [v - mean for v in values]
    padded_to = next_power_of_two(len(centred))
    windowed = hann(centred) + [0.0] * (padded_to - len(centred))
    spectrum = magnitudes(fft(windowed))
    bin_hz = sample_rate / padded_to

    # the Hann window costs a factor of 2 in amplitude, which is put back here
    amplitudes = [a * 2.0 for a in spectrum]

    floor = statistics.median(spectrum[1:]) if len(spectrum) > 1 else 0.0
    candidates = [(k * bin_hz, amplitudes[k]) for k in range(1, len(spectrum))]
    candidates.sort(key=lambda pair: -pair[1])
    peaks: list[tuple[float, float]] = []
    for hz, amp in candidates:
        if len(peaks) >= peak_count:
            break
        if any(abs(hz - other) < bin_hz * 1.5 for other, _ in peaks):
            continue
        peaks.append((round(hz, 3), round(amp, 4)))

    dominant_hz, dominant_amp = peaks[0] if peaks else (0.0, 0.0)
    snr = 20.0 * math.log10(dominant_amp / floor) if floor > 0 and dominant_amp > 0 else 0.0

    notes: list[str] = []
    for hz, _ in peaks[:3]:
        for mains in (50.0, 60.0):
            if abs(hz - mains) < bin_hz * 1.5:
                notes.append(f"a peak at {hz:g} Hz sits on the {mains:g} Hz mains frequency; "
                             "that is usually the room, not your sensor")
            for harmonic in (2, 3):
                if abs(hz - mains * harmonic) < bin_hz * 1.5:
                    notes.append(f"a peak at {hz:g} Hz is the {harmonic}x harmonic of {mains:g} Hz mains")
    if sample_rate < 4 * dominant_hz and dominant_hz > 0:
        notes.append("the dominant frequency is close to half the sample rate, so check for aliasing")

    return Analysis(
        samples=len(values),
        sample_rate=sample_rate,
        padded_to=padded_to,
        dominant_hz=dominant_hz,
        dominant_amplitude=dominant_amp,
        peaks=peaks,
        noise_floor=round(floor, 6),
        snr_db=round(snr, 2),
        mean=round(mean, 3),
        stdev=round(stdev, 3),
        notes=notes,
    )
