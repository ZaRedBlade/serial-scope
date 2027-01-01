import io
import math
import os
import tempfile
import unittest
import zlib
from contextlib import redirect_stdout

from serialscope import cli
from serialscope.spectrogram import frames, render_png, spectrogram


def tone(freq, rate, count, amplitude=1.0, offset=0.0):
    return [offset + amplitude * math.sin(2 * math.pi * freq * i / rate) for i in range(count)]


def chirp(start, end, rate, seconds):
    out = []
    total = int(rate * seconds)
    for i in range(total):
        t = i / rate
        f = start + (end - start) * (t / seconds)
        out.append(math.sin(2 * math.pi * (start * t + (end - start) * t * t / (2 * seconds))))
    return out


class FrameTests(unittest.TestCase):
    def test_windows_and_hop(self):
        chunks = frames(list(range(20)), window=8, hop=4)
        self.assertEqual(len(chunks), 4)          # starts at 0,4,8,12
        self.assertEqual(chunks[0], list(range(8)))
        self.assertEqual(chunks[1], list(range(4, 12)))

    def test_short_tail_is_dropped(self):
        self.assertEqual(len(frames(list(range(19)), window=8, hop=8)), 2)

    def test_window_too_small(self):
        with self.assertRaises(ValueError):
            frames(list(range(20)), window=4, hop=1)

    def test_hop_outside_the_window(self):
        with self.assertRaises(ValueError):
            frames(list(range(20)), window=8, hop=9)

    def test_record_shorter_than_one_window(self):
        with self.assertRaises(ValueError):
            frames([1.0, 2.0, 3.0], window=16, hop=4)


class SpectrogramTests(unittest.TestCase):
    def test_constant_tone_stays_in_one_bin(self):
        times, freqs, matrix = spectrogram(tone(25.0, 200.0, 800), 200.0, window=64, hop=16)
        peaks = [max(range(len(row)), key=lambda k: row[k]) for row in matrix]
        self.assertEqual(len(set(peaks)), 1)
        self.assertAlmostEqual(freqs[peaks[0]], 25.0, delta=3.2)

    def test_a_chirp_moves_upwards(self):
        times, freqs, matrix = spectrogram(chirp(10.0, 40.0, 200.0, 4.0), 200.0,
                                           window=64, hop=16)
        peaks = [max(range(len(row)), key=lambda k: row[k]) for row in matrix]
        self.assertLess(peaks[0], peaks[-1])
        # monotone apart from the odd wobble where two bins trade places
        rises = sum(1 for a, b in zip(peaks, peaks[1:]) if b >= a)
        self.assertGreater(rises / (len(peaks) - 1), 0.8)

    def test_times_are_centred_on_their_window(self):
        times, _, _ = spectrogram(tone(10.0, 100.0, 400), 100.0, window=100, hop=50)
        self.assertAlmostEqual(times[0], 0.5)
        self.assertAlmostEqual(times[1], 1.0)

    def test_zero_rate_is_refused(self):
        with self.assertRaises(ValueError):
            spectrogram(tone(10.0, 100.0, 400), 0.0)


class RenderTests(unittest.TestCase):
    def test_png_dimensions_follow_the_arguments(self):
        _, _, matrix = spectrogram(tone(20.0, 200.0, 400), 200.0, window=64, hop=32)
        data = render_png(matrix, width=300, height=120)
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(int.from_bytes(data[16:20], "big"), 300)
        self.assertEqual(int.from_bytes(data[20:24], "big"), 120)

    def test_the_loudest_bin_is_white(self):
        _, _, matrix = spectrogram(tone(20.0, 200.0, 400), 200.0, window=64, hop=64)
        data = render_png(matrix, width=8, height=16)
        idx = data.index(b"IDAT")
        length = int.from_bytes(data[idx - 4:idx], "big")
        raw = zlib.decompress(data[idx + 4:idx + 4 + length])
        pixels = [b for b in raw if b != 0]
        self.assertEqual(max(pixels), 255)

    def test_empty_matrix_is_refused(self):
        with self.assertRaises(ValueError):
            render_png([])


class CliTests(unittest.TestCase):
    def write(self, text):
        path = os.path.join(tempfile.mkdtemp(), "log.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_spectrogram_is_written(self):
        rows = "\n".join(f"{i / 200.0:.5f},{v:.4f}"
                         for i, v in enumerate(tone(20.0, 200.0, 400)))
        path = self.write(rows + "\n")
        out = os.path.join(tempfile.mkdtemp(), "spec.png")
        buf = io.StringIO()
        with redirect_stdout(buf):
            status = cli.main([path, "--spectrogram", out, "--window", "64", "--hop", "16"])
        self.assertEqual(status, 0)
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")

    def test_a_record_too_short_for_the_window_is_refused(self):
        rows = "\n".join(f"{i / 200.0:.5f},1.0" for i in range(20))
        path = self.write(rows + "\n")
        out = os.path.join(tempfile.mkdtemp(), "spec.png")
        buf = io.StringIO()
        with redirect_stdout(buf):
            status = cli.main([path, "--spectrogram", out, "--window", "256"])
        self.assertEqual(status, 2)


if __name__ == "__main__":
    unittest.main()
