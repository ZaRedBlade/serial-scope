# serial-scope

Point it at a log of sensor readings from a microcontroller and find out what is actually in
the signal: which frequencies are there, how strong they are, and whether the wobble you are
trying to fix is your sensor or the room.

```
$ python3 -m serialscope log.csv
log.csv: 1024 samples at 200.0 Hz (100.0 Hz usable, padded to 1024)
mean 2000.19   stdev 214.0
strongest component 50 Hz at amplitude 299.707
noise floor 3.8e-05   137.89 dB above it
other peaks: 11.914 Hz, 12.305 Hz, 11.523 Hz, 12.695 Hz
  note: a peak at 50 Hz sits on the 50 Hz mains frequency; that is usually the room, not your sensor
```

That log is a 2000-count offset with a 300-count 50 Hz hum and a 40-count 12 Hz signal. The
tool reports the hum as the dominant component and says out loud what a 50 Hz peak usually
means, which is the answer most people are actually looking for.

Standard library only. Python 3.10+, no numpy, no scipy.

## Why this exists

ADC readings from an ESP32 wander, and the first question is always whether that is noise, a
real signal, or something in the room. A spreadsheet cannot answer it, an oscilloscope answers
it if you own one, and this answers it from the log you already have. It also catches the two
mistakes that make a whole measurement meaningless: sampling too slowly for what you are
looking at, and reporting a mains harmonic as a sensor behaviour.

## Input

One sample per line:

```
2000
2003
1998
```

or a time column first, in seconds, which is better because then the sample rate is measured
rather than assumed:

```
0.00000,2000
0.00500,2003
0.01000,1998
```

The rate is the median of the intervals, so a log with an occasional long gap still measures
correctly instead of being dragged by one outlier. Comments starting with `#` and blank lines
are skipped. With no time column, pass `--rate`.

## What it does

The mean is removed, a **Hann window** is applied, and the record is zero-padded to the next
power of two before a radix-2 **FFT** written out in Python. Peaks are the strongest bins that
are at least 1.5 bins apart, amplitudes are scaled back to the units of the input samples, and
the noise floor is the median bin magnitude, which is a robust estimate when a few strong
peaks are present.

The tool flags three things on its own: a peak sitting on 50 Hz or 60 Hz mains (and its second
and third harmonics), and a dominant frequency close to half the sample rate, which is where
aliasing lives.

`--json` gives the same numbers for scripting, `--peaks` sets how many peaks are listed.

## What it cannot do, and what it does not pretend to

- **Zero padding does not add resolution.** It interpolates the spectrum, which makes peak
  frequencies easier to read, but the real resolution is still the sample rate divided by the
  number of samples you actually have. A 100-sample log tells you very little about a 2 Hz
  signal no matter how it is padded.
- **The Hann window costs resolution.** It is on by default because leakage from a strong tone
  otherwise hides weaker ones, and the amplitudes are corrected for it, but a rectangular
  window would separate closer frequencies.
- **No anti-alias filter, no reconstruction, no filter design.** This reads a log; it does not
  process a stream and it does not design the filter you need next.
- **No phase, no spectrogram, no averaging.** One record, one spectrum.
- **A short record and a low sample rate can both lie.** The tool can only flag the second.

## Tests

```bash
python3 -m unittest discover -v
```

18 tests: FFT length validation, a DC-only signal, a single tone landing in exactly the
expected bin with the expected amplitude, amplitude scaling, Parseval's identity on a two-tone
record, the Hann window's endpoints and peak, the next-power-of-two helper, all three log
formats plus the empty-file refusal, a tone recovered from a large DC offset, the mains warning,
both input validations, and the CLI in JSON and in the no-rate error path.

## Next

1. A spectrum plot written to a PNG, so a log can be shown rather than described.
2. A spectrogram for logs that change over time, which is what a motor ramping up looks like.
3. An IIR low-pass design step: pick a cutoff and a rate, get the coefficients and the filtered
   log back, so the tool closes the loop instead of only diagnosing.

MIT licensed.
