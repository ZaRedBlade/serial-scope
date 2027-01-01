"""A spectrogram: the same FFT, run down a sliding window, so time is an axis too.

One spectrum answers "what is in this log". A spectrogram answers "what changed", which is the
question a motor ramping up, a pump starting, or a sensor that only misbehaves sometimes
actually asks.
"""

from __future__ import annotations

import math
import struct
import zlib

from .fft import fft, hann, magnitudes, next_power_of_two


def frames(values: list[float], window: int, hop: int) -> list[list[float]]:
    """Cut the record into overlapping windows, dropping a short tail."""
    if window < 8:
        raise ValueError("a window needs at least 8 samples")
    if hop < 1 or hop > window:
        raise ValueError("hop must be between 1 and the window length")
    out = []
    start = 0
    while start + window <= len(values):
        out.append(values[start:start + window])
        start += hop
    if not out:
        raise ValueError("the record is shorter than one window")
    return out


def spectrogram(values: list[float], sample_rate: float, window: int = 256,
                hop: int = 64) -> tuple[list[float], list[float], list[list[float]]]:
    """Return (frame times in seconds, bin frequencies in Hz, magnitude matrix).

    The matrix is indexed `[frame][bin]`, magnitudes in the units of the samples. The mean is
    removed per frame rather than globally, because a slow drift across the record is exactly
    the thing a spectrogram is meant to show and subtracting one global mean hides it.
    """
    if sample_rate <= 0:
        raise ValueError("sample rate must be positive")
    chunks = frames(values, window, hop)
    size = next_power_of_two(window)
    times = [(i * hop + window / 2.0) / sample_rate for i in range(len(chunks))]
    freqs = [k * sample_rate / size for k in range(size // 2 + 1)]

    matrix: list[list[float]] = []
    for chunk in chunks:
        mean = sum(chunk) / len(chunk)
        centred = [v - mean for v in chunk]
        windowed = hann(centred) + [0.0] * (size - len(centred))
        spectrum = magnitudes(fft(windowed))
        matrix.append([a * 2.0 for a in spectrum])
    return times, freqs, matrix


def render_png(matrix: list[list[float]], width: int | None = None,
               height: int | None = None) -> bytes:
    """Render the matrix as an 8-bit greyscale PNG: time to the right, frequency upwards.

    The scale is decibels relative to the strongest bin in the whole image, clamped to 60 dB of
    range, because a linear scale hides everything that is not the loudest tone. That is the
    same reason every spectrum analyser on a bench has a dB button. `width` and `height`
    stretch the image by nearest neighbour, because a 33-bin image is a stripe, not a plot.
    """
    if not matrix or not matrix[0]:
        raise ValueError("nothing to render")
    peak = max(max(row) for row in matrix)
    if peak <= 0:
        peak = 1.0
    floor_db = -60.0
    rows = len(matrix[0])
    columns = len(matrix)
    image_rows = []
    for bin_index in range(rows - 1, -1, -1):  # low frequency at the bottom
        row = bytearray()
        for frame_index in range(columns):
            value = matrix[frame_index][bin_index] / peak
            db = 20.0 * math.log10(value) if value > 0 else floor_db
            level = 0.0 if db <= floor_db else (db - floor_db) / -floor_db
            row.append(int(round(level * 255)))
        if width and width != columns:
            row = _stretch(row, width)
        image_rows.append(bytes(row))
    if height and height != len(image_rows):
        image_rows = _stretch_rows(image_rows, height)
    return encode_grey_png(width or columns, len(image_rows), image_rows)


def _stretch(row: bytearray, width: int) -> bytearray:
    """Nearest-neighbour stretch of one row, so a short record is still readable."""
    source = len(row)
    out = bytearray()
    for x in range(width):
        out.append(row[min(source - 1, x * source // width)])
    return out


def _stretch_rows(rows: list[bytes], height: int) -> list[bytes]:
    source = len(rows)
    return [rows[min(source - 1, y * source // height)] for y in range(height)]


def encode_grey_png(width: int, height: int, rows: list[bytes]) -> bytes:
    def chunk(tag: bytes, body: bytes) -> bytes:
        return (struct.pack(">I", len(body)) + tag + body
                + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    raw = b"".join(b"\x00" + row for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
