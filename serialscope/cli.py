"""Command line: analyse one log file."""

from __future__ import annotations

import argparse
import json

from . import __version__
from .analyse import analyse, load_values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="serialscope",
        description="Find the frequencies in a serial log of sensor readings.",
    )
    parser.add_argument("file", help="one sample per line, or time,value")
    parser.add_argument("--rate", type=float, default=None,
                        help="sample rate in Hz; measured from a time column when omitted")
    parser.add_argument("--peaks", type=int, default=5, help="how many peaks to list")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--version", action="version", version=f"serialscope {__version__}")
    args = parser.parse_args(argv)

    values, measured = load_values(args.file)
    rate = args.rate or measured
    if not rate:
        print("no time column and no --rate: pass the sample rate the sketch actually uses")
        return 2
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
