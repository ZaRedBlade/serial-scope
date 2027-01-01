"""Command line: analyse one log file."""

from __future__ import annotations

import argparse
import json

from . import __version__
from .analyse import analyse, load_values
from .spectrogram import render_png, spectrogram


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="serialscope",
        description="Find the frequencies in a serial log of sensor readings.",
    )
    parser.add_argument("file", help="one sample per line, or time,value")
    parser.add_argument("--rate", type=float, default=None,
                        help="sample rate in Hz; measured from a time column when omitted")
    parser.add_argument("--peaks", type=int, default=5, help="how many peaks to list")
    parser.add_argument("--spectrogram", default=None,
                        help="write a spectrogram PNG to this path")
    parser.add_argument("--window", type=int, default=256, help="spectrogram window in samples")
    parser.add_argument("--hop", type=int, default=64, help="samples between windows")
    parser.add_argument("--width", type=int, default=720, help="spectrogram image width in pixels")
    parser.add_argument("--height", type=int, default=240, help="spectrogram image height in pixels")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--version", action="version", version=f"serialscope {__version__}")
    args = parser.parse_args(argv)

    values, measured = load_values(args.file)
    rate = args.rate or measured
    if not rate:
        print("no time column and no --rate: pass the sample rate the sketch actually uses")
        return 2
    if args.spectrogram:
        try:
            times, freqs, matrix = spectrogram(values, rate, args.window, args.hop)
        except ValueError as exc:
            print(f"cannot build a spectrogram: {exc}")
            return 2
        with open(args.spectrogram, "wb") as fh:
            fh.write(render_png(matrix, width=args.width, height=args.height))
        peak_frame = max(range(len(matrix)), key=lambda i: max(matrix[i]))
        strongest = max(range(len(matrix[peak_frame])),
                        key=lambda k: matrix[peak_frame][k])
        if not args.json:
            print(f"spectrogram: {len(times)} frames of {args.window} samples, "
                  f"{len(freqs)} bins to {freqs[-1]:.1f} Hz")
            print(f"  written to {args.spectrogram}")
            print(f"  loudest moment at {times[peak_frame]:.2f} s, "
                  f"{freqs[strongest]:.1f} Hz")
        if args.json:
            print(json.dumps({"frames": len(times), "bins": len(freqs),
                              "loudest_time_s": round(times[peak_frame], 3),
                              "loudest_hz": round(freqs[strongest], 2)}, indent=2))
        return 0

    result = analyse(values, rate, peak_count=args.peaks)

    if args.json:
        print(json.dumps({
            "samples": result.samples,
            "sample_rate_hz": round(result.sample_rate, 3),
            "padded_to": result.padded_to,
            "dominant_hz": result.dominant_hz,
            "dominant_amplitude": result.dominant_amplitude,
            "peaks": result.peaks,
            "noise_floor": result.noise_floor,
            "snr_db": result.snr_db,
            "mean": result.mean,
            "stdev": result.stdev,
            "notes": result.notes,
        }, indent=2))
        return 0

    print(f"{args.file}: {result.samples} samples at {result.sample_rate:.1f} Hz "
          f"({result.sample_rate / 2:.1f} Hz usable, padded to {result.padded_to})")
    print(f"mean {result.mean}   stdev {result.stdev}")
    print(f"strongest component {result.dominant_hz:g} Hz at amplitude {result.dominant_amplitude:g}")
    print(f"noise floor {result.noise_floor:g}   {result.snr_db:g} dB above it")
    if len(result.peaks) > 1:
        print("other peaks: " + ", ".join(f"{hz:g} Hz" for hz, _ in result.peaks[1:]))
    for note in result.notes:
        print(f"  note: {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
