"""Test-only Engine: deterministic tones and no model files. Registered only when VOXX_TEST_FAKE_ENGINE=1."""

import json
import os
import signal
import time
import unicodedata
import wave
import zlib
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import numpy as np

from voxx.engines import Heard
from voxx.models import find_model

SAMPLE_RATE = 24_000
SECONDS_PER_CHAR = 0.06
# "load", "synthesize", "transcribe" or "align": the worker is killed at that step, as the OS does when memory runs out.
# "synthesize:2" kills it the second time it reaches that step, such as at the second Line it reads.
CRASH_ENV = "VOXX_TEST_FAKE_CRASH"
# A JSON object from a Line's text to what the fake Engine transcribes instead; any other Line is transcribed as written.
HEARD_ENV = "VOXX_TEST_FAKE_HEARD"
# What the fake Engine hears in a recording it did not read itself, such as a Reference Recording; HEARD_ENV can map it
# to something else too.
REFERENCE_HEARD = "这是我自己的声音。"
# A JSON list of what the fake Engine hears, as [text, language], in each recording it did not read itself, in the
# order this worker transcribes them, such as the Passages of a Media File; after the last, it hears REFERENCE_HEARD.
SPOKEN_ENV = "VOXX_TEST_FAKE_SPOKEN"
# A JSON object from a tone's pitch in Hz to the language, as a BCP 47 tag, the fake Engine hears a stretch of that tone
# in, as if each pitch were a voice speaking one language; it hears no language in a stretch of any other pitch or of
# silence.
LANGUAGES_ENV = "VOXX_TEST_FAKE_LANGUAGES"
# A JSON object from a Line's text to the [word, start, end] list the fake Engine aligns it to instead, or to the
# error it fails with; any other Line's words are spread evenly over the sound in its WAV.
ALIGNED_ENV = "VOXX_TEST_FAKE_ALIGNED"
# A directory: loading a Model there marks `loaded-<pid of the voxx command>` and waits until the test creates `go`, so
# a test can hold a run in the middle of using a Model. After a minute without `go` the load fails instead.
PAUSE_ENV = "VOXX_TEST_FAKE_PAUSE"


class Shape(NamedTuple):
    amplitude: float
    lead: float  # seconds of silence before the tone
    tail: float  # seconds of silence after it
    spike: float = 0  # height of one-sample spikes spread evenly through the tone
    spikes: int = 1


# Seeds 0-6 read in these shapes, so tests can hand the postprocessing different audio; every other seed reads in the first.
SHAPES = [Shape(0.2, 0.25, 0.35), Shape(0.01, 0.0, 0.8), Shape(0.7, 0.6, 0.0), Shape(0.05, 1.2, 0.02),
          Shape(0.01, 0.1, 0.1, spike=0.1), Shape(1e-5, 0.1, 0.1), Shape(0.01, 0.1, 0.1, spike=0.9, spikes=60)]


class FakeEngine:
    # A tone carries no words, so the fake Engine transcribes the text it last read in this worker.
    last_read = None
    # How many of SPOKEN_ENV's recordings it has transcribed.
    spoken = 0

    def load(self, path, capability, *, extra_repos):
        _crash_if("load")
        _pause()
        # As an Engine loads a tokenizer: by repo name, from the Hugging Face cache, with no revision. That must find
        # the files the Engine is given by path.
        for repo, installed in extra_repos.items():
            from huggingface_hub import snapshot_download

            found = Path(snapshot_download(repo))
            if found != installed:
                raise RuntimeError(f"Hugging Face's loader finds {repo} at {found}, not at {installed}.")

    def synthesize(self, text, *, model, voice, style, controls, language, seed):
        return _tone(text, seed, SAMPLE_RATE, voice.encode(), (style or "").encode(), *_controls(controls))

    def clone(self, text, *, model, reference, reference_text, style, controls, language, seed):
        # The pitch follows the Reference Recording, and its words or the style, as the real Engine reads one or the
        # other; the sample rate follows the Model's registry entry.
        read_from = f"style: {style}" if style else f"reference_text: {reference_text}"
        return _tone(text, seed, find_model(model).sample_rate or SAMPLE_RATE, reference.read_bytes(), read_from.encode(),
                     *_controls(controls))

    def design(self, text, *, model, description, language, seed):
        return _tone(text, seed, find_model(model).sample_rate or SAMPLE_RATE, f"description: {description}".encode())

    def transcribe(self, path, *, model, language, max_tokens):
        # Each character is a token, as Qwen3-ASR hears Chinese.
        _crash_if("transcribe")
        with wave.open(str(path)) as audio:
            if not any(audio.readframes(audio.getnframes())):
                return Heard("", None)
        heard, heard_language = (REFERENCE_HEARD, "zh") if FakeEngine.last_read is None else (FakeEngine.last_read, None)
        spoken = json.loads(os.environ.get(SPOKEN_ENV, "[]"))
        if FakeEngine.last_read is None and FakeEngine.spoken < len(spoken):
            heard, heard_language = spoken[FakeEngine.spoken]
            FakeEngine.spoken += 1
        heard = json.loads(os.environ.get(HEARD_ENV, "{}")).get(heard, heard)
        return Heard(heard[:max_tokens], language or heard_language, len(heard) >= max_tokens)

    def languages(self, path, *, model, stretches):
        by_pitch = {float(pitch): tag for pitch, tag in json.loads(os.environ.get(LANGUAGES_ENV, "{}")).items()}
        with wave.open(str(path)) as audio:
            rate = audio.getframerate()
            samples = np.frombuffer(audio.readframes(audio.getnframes()), "<i2").astype(np.float64)
        heard = []
        for start, end in stretches:
            piece = samples[round(start * rate):round(end * rate)]
            spectrum = np.abs(np.fft.rfft(piece))
            pitch = np.fft.rfftfreq(len(piece), 1 / rate)[np.argmax(spectrum)] if spectrum.any() else None
            heard.append(next((tag for p, tag in by_pitch.items() if pitch and abs(pitch - p) < p / 10), None))
        return heard

    def align(self, path, *, model, text, language):
        _crash_if("align")
        aligned = json.loads(os.environ.get(ALIGNED_ENV, "{}")).get(text)
        if isinstance(aligned, str):
            raise RuntimeError(aligned)
        if aligned is not None:
            return [tuple(word) for word in aligned]
        with wave.open(str(path)) as audio:
            rate = audio.getframerate()
            samples = np.frombuffer(audio.readframes(audio.getnframes()), "<i2")
        sound = np.flatnonzero(samples)
        start, end = (sound[0], sound[-1] + 1) if len(sound) else (0, len(samples))
        words = _words(text)
        step = (end - start) / rate / max(len(words), 1)
        return [(word, start / rate + i * step, start / rate + (i + 1) * step) for i, word in enumerate(words)]


def _tone(text, seed, sample_rate, *voice):
    """A Line read as a tone whose pitch follows the seed and every part of `voice`, so tests can tell what reached
    the Engine."""
    _crash_if("synthesize")
    FakeEngine.last_read = text
    frequency = 200 + np.random.default_rng([seed, *map(zlib.crc32, voice)]).integers(0, 2000)
    shape = SHAPES[seed] if seed < len(SHAPES) else SHAPES[0]
    t = np.arange(int(sample_rate * len(text) * SECONDS_PER_CHAR)) / sample_rate
    tone = shape.amplitude * np.sin(2 * np.pi * frequency * t)
    if shape.spike:
        tone[(2 * np.arange(shape.spikes) + 1) * len(tone) // (2 * shape.spikes)] = shape.spike
    lead, tail = np.zeros(int(sample_rate * shape.lead)), np.zeros(int(sample_rate * shape.tail))
    return np.concatenate([lead, tone, tail]).astype(np.float32), sample_rate


def _controls(controls):
    """Delivery Controls as parts of a tone's voice; none leaves the tone as it was before they existed."""
    return [f"{field}: {value}".encode() for field, value in sorted(controls.items())]


def _words(text):
    """As the real aligner splits a Chinese Line: each Chinese character, and each run of other letters, digits and
    apostrophes."""
    words, word = [], ""
    for c in text:
        if unicodedata.name(c, "").startswith("CJK UNIFIED"):
            words += [word, c] if word else [c]
            word = ""
        elif c == "'" or unicodedata.category(c)[0] in "LN":
            word += c
        elif word:
            words.append(word)
            word = ""
    return words + [word] if word else words


# How many times this worker has reached each step.
_reached = Counter()


def _crash_if(step):
    _reached[step] += 1
    crash_step, _, nth = os.environ.get(CRASH_ENV, "").partition(":")
    if crash_step == step and _reached[step] == int(nth or 1):
        os.kill(os.getpid(), signal.SIGKILL)


def _pause():
    if PAUSE_ENV not in os.environ:
        return
    paused = Path(os.environ[PAUSE_ENV])
    # The worker's parent is the voxx command that started it.
    (paused / f"loaded-{os.getppid()}").touch()
    deadline = time.monotonic() + 60
    while not (paused / "go").exists():
        if time.monotonic() > deadline:
            raise RuntimeError(f"No {paused / 'go'} after a minute.")
        time.sleep(0.05)
