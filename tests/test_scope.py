import io
import json
import math
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from serialscope import cli
from serialscope.analyse import analyse, load_values
from serialscope.fft import fft, hann, magnitudes, next_power_of_two


def tone(freq, rate, count, amplitude=1.0, offset=0.0):
    return [offset + amplitude * math.sin(2 * math.pi * freq * i / rate) for i in range(count)]


class FftTests(unittest.TestCase):
    def test_length_must_be_a_power_of_two(self):
        with self.assertRaises(ValueError):
            fft([1.0, 2.0, 3.0])

    def test_dc_only(self):
        spectrum = fft([3.0] * 8)
        self.assertAlmostEqual(spectrum[0].real, 24.0)
        for k in range(1, 8):
            self.assertAlmostEqual(abs(spectrum[k]), 0.0, places=9)

    def test_single_tone_lands_in_one_bin(self):
        rate, n = 8192.0, 1024
        mags = magnitudes(fft(tone(1000.0, rate, n)))
        peak = max(range(len(mags)), key=lambda k: mags[k])
        self.assertEqual(peak, 125)  # 1000 Hz / (8192/1024)
        self.assertAlmostEqual(mags[peak], 1.0, delta=0.02)

    def test_amplitude_scales_linearly(self):
        rate, n = 8000.0, 512
        small = max(magnitudes(fft(tone(500.0, rate, n, amplitude=0.5))))
        large = max(magnitudes(fft(tone(500.0, rate, n, amplitude=2.0))))
        self.assertAlmostEqual(large / small, 4.0, delta=0.05)

    def test_parseval_holds(self):
        rate, n = 4000.0, 256
        a = tone(250.0, rate, n)
        b = tone(700.0, rate, n, amplitude=0.3)
        values = [x + y for x, y in zip(a, b)]
        spectrum = fft(values)
        time_energy = sum(v * v for v in values)
        freq_energy = sum(abs(c) ** 2 for c in spectrum) / n
        self.assertAlmostEqual(time_energy, freq_energy, delta=1e-6 * max(1.0, time_energy))

    def test_hann_tapers_the_ends(self):
        windowed = hann([1.0] * 9)
        self.assertAlmostEqual(windowed[0], 0.0)
        self.assertAlmostEqual(windowed[-1], 0.0)
        self.assertAlmostEqual(windowed[4], 1.0)

    def test_next_power_of_two(self):
        self.assertEqual(next_power_of_two(1), 1)
        self.assertEqual(next_power_of_two(5), 8)
        self.assertEqual(next_power_of_two(512), 512)


class LoaderTests(unittest.TestCase):
    def write(self, text):
        path = os.path.join(tempfile.mkdtemp(), "log.csv")
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def test_bare_values(self):
        values, rate = load_values(self.write("1\n2\n3\n"))
        self.assertEqual(values, [1.0, 2.0, 3.0])
        self.assertIsNone(rate)

    def test_time_value_pairs_measure_the_rate(self):
        values, rate = load_values(self.write("0.0,10\n0.01,11\n0.02,12\n0.03,13\n"))
        self.assertEqual(values, [10.0, 11.0, 12.0, 13.0])
        self.assertAlmostEqual(rate, 100.0, delta=0.5)

    def test_comments_and_blank_lines_are_skipped(self):
        values, _ = load_values(self.write("# time,value\n\n1\n2\n"))
        self.assertEqual(values, [1.0, 2.0])

    def test_an_empty_file_is_refused(self):
        with self.assertRaises(ValueError):
            load_values(self.write("# nothing here\n"))


class AnalysisTests(unittest.TestCase):
    def test_finds_the_tone_in_a_noisy_sensor_log(self):
        values = tone(50.0, 200.0, 1024, amplitude=300.0, offset=2000.0)
        result = analyse(values, 200.0)
        self.assertAlmostEqual(result.dominant_hz, 50.0, delta=0.5)
        self.assertAlmostEqual(result.dominant_amplitude, 300.0, delta=10.0)
        self.assertGreater(result.snr_db, 40)

    def test_dc_offset_does_not_become_the_dominant_peak(self):
        values = tone(12.0, 200.0, 1024, amplitude=40.0, offset=5000.0)
        result = analyse(values, 200.0)
        self.assertAlmostEqual(result.dominant_hz, 12.0, delta=0.5)

    def test_mains_frequency_is_called_out(self):
        result = analyse(tone(50.0, 400.0, 1024, amplitude=100.0), 400.0)
        self.assertTrue(any("mains" in note for note in result.notes))

    def test_too_few_samples_is_refused(self):
        with self.assertRaises(ValueError):
            analyse([1.0, 2.0, 3.0], 100.0)

    def test_zero_rate_is_refused(self):
        with self.assertRaises(ValueError):
            analyse(tone(5.0, 100.0, 64), 0.0)


class CliTests(unittest.TestCase):
    def test_json_output(self):
        path = os.path.join(tempfile.mkdtemp(), "log.csv")
        with open(path, "w") as fh:
            for i in range(512):
                fh.write(f"{i / 200.0:.5f},{math.sin(2 * math.pi * 25 * i / 200.0):.4f}\n")
        buf = io.StringIO()
        with redirect_stdout(buf):
            status = cli.main([path, "--json"])
        data = json.loads(buf.getvalue())
        self.assertEqual(status, 0)
        self.assertAlmostEqual(data["dominant_hz"], 25.0, delta=0.5)

    def test_missing_rate_is_an_error_not_a_guess(self):
        path = os.path.join(tempfile.mkdtemp(), "log.csv")
        with open(path, "w") as fh:
            fh.write("1\n2\n3\n4\n5\n6\n7\n8\n")
        buf = io.StringIO()
        with redirect_stdout(buf):
            status = cli.main([path])
        self.assertEqual(status, 2)


if __name__ == "__main__":
    unittest.main()
