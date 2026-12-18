"""Runs Models through mlx-audio on Apple Silicon. Imported only inside the worker (ADR 0002)."""

from typing import Any

import mlx.core as mx
import numpy as np
from mlx_audio.stt.models.cohere_asr_v2.alignment import (QUIET_EDGE_MIN_DURATION, ReferenceAligner,
                                                          _detect_quiet_spans, _frame_rms)
from mlx_audio.stt.utils import load as load_stt
from mlx_audio.stt.utils import load_audio
from mlx_audio.tts.models.bailingmm.bailingmm import ming3_instruction
from mlx_audio.tts.utils import load as load_tts

from voxx.engines import Heard
from voxx.output import BUG_HINT, VoxxError
from voxx.words import regroup, split_words

# MLX keeps freed Metal buffers for reuse, by default up to the whole memory limit, and the worker holds a reader, an
# aligner and a transcriber at once: on a 16 GB Mac that ran the machine out of memory. Keep at most this much cached.
mx.set_cache_limit(512 * 1024**2)

# Narrations name languages by BCP 47 tag; mlx-audio names them in English.
LANGUAGE_NAMES = {"zh": "chinese", "en": "english", "ja": "japanese", "ko": "korean", "fr": "french", "de": "german",
                  "it": "italian", "pt": "portuguese", "ru": "russian", "es": "spanish", "ar": "arabic", "id": "indonesian",
                  "th": "thai", "vi": "vietnamese", "tr": "turkish", "hi": "hindi", "ms": "malay", "nl": "dutch",
                  "sv": "swedish", "da": "danish", "fi": "finnish", "pl": "polish", "cs": "czech", "fa": "persian",
                  "el": "greek", "ro": "romanian", "hu": "hungarian", "mk": "macedonian", "yue": "cantonese",
                  "fil": "filipino", "my": "burmese", "he": "hebrew", "km": "khmer", "lo": "lao", "no": "norwegian",
                  "sw": "swahili", "tl": "tagalog"}
# Qwen3-ASR names the language it heard in English too.
LANGUAGE_TAGS = {name: tag for tag, name in LANGUAGE_NAMES.items()}
# Qwen3-ASR writes "language <name><asr_text>" before what it heard: at most four tokens, for "Macedonian".
LANGUAGE_TOKENS = 4


# Ming-3.0-tts's words for the values of each Delivery Control (its cookbook's "Speech Control").
MING_CONTROLS = {
    "emotion": {"happy": "高兴", "sad": "悲伤", "angry": "愤怒", "fearful": "恐惧", "disgusted": "厌恶", "surprised": "惊讶",
                "neutral": "中性"},
    "speed": {"slow": "慢速", "medium": "中速", "fast": "快速"},
    "pitch": {"low": "低", "medium": "中", "high": "高"},
    "volume": {"low": "低", "medium": "中", "high": "高"},
}


def _ming_caption(*, ip=None, style=None, controls=None):
    """Ming-3.0-tts's control caption, a JSON object it reads before the text: a Preset Voice (ip), a voice design
    (style) and the Delivery Controls in Ming's words."""
    translated = {field: MING_CONTROLS[field][value] for field, value in (controls or {}).items()}
    return ming3_instruction(ip=ip, style=style, **translated)


class _Architecture:
    """The arguments besides its text that a Line is read with, as Qwen3-TTS and VoxCPM2 take them. Each architecture
    that takes them otherwise is a subclass; `_architecture` picks one when the Model loads."""

    def lang_code(self, language):
        return LANGUAGE_NAMES[language]

    def synthesize(self, *, voice, style, controls, language):
        return {"voice": voice, "instruct": style, "lang_code": self.lang_code(language)}

    def clone(self, *, reference, reference_text, style, controls, language):
        if style:
            # Only VoxCPM2 is given a style. Continuing a recording, it would read the style out as part of the text,
            # so a styled Line takes ref_audio alone for the voice and the style as its instruct.
            return {"ref_audio": str(reference), "instruct": style, "lang_code": self.lang_code(language)}
        # Qwen3-TTS Base clones from ref_audio and ref_text. VoxCPM2 takes ref_audio for the voice and continues
        # prompt_audio, read as prompt_text, for its closest likeness (upstream's "ultimate cloning"). Each Model's
        # generate ignores the other's arguments.
        return {"ref_audio": str(reference), "ref_text": reference_text, "prompt_audio": str(reference),
                "prompt_text": reference_text, "lang_code": self.lang_code(language)}

    def design(self, *, description, language):
        # Without reference audio, VoxCPM2 reads "({instruct}){text}": a voice that fits the description.
        return {"instruct": description, "lang_code": self.lang_code(language)}


class _Ming(_Architecture):
    def synthesize(self, *, voice, style, controls, language):
        # Ming is never given a style. It takes its Voice as one more field of the caption: mlx-audio's own voice
        # argument would refuse Delivery Controls beside it, and silently drop a Voice whose name has a space or
        # parentheses.
        return {"instruct": _ming_caption(ip=voice, controls=controls), "use_zero_spk_emb": True,
                "lang_code": self.lang_code(language)}

    def clone(self, *, reference, reference_text, style, controls, language):
        # Ming ignores ref_audio without ref_text, so it always takes both. With Delivery Controls it also needs a
        # speaker slot, if an empty one: without it, a short Line often comes back as a fraction of a second of noise.
        arguments = {"ref_audio": str(reference), "ref_text": reference_text, "lang_code": self.lang_code(language)}
        if controls:
            arguments.update(instruct=_ming_caption(controls=controls), use_zero_spk_emb=True)
        return arguments

    def design(self, *, description, language):
        # Ming designs a voice from the caption's style field and an empty speaker slot, as its README does.
        return {"instruct": _ming_caption(style=description), "use_zero_spk_emb": True,
                "lang_code": self.lang_code(language)}


def _architecture(model):
    """How the Model mlx-audio loaded takes a Line's arguments. Ming-3.0's config names its architecture "dense", as
    Ming Omni's does, so mlx-audio marks it with `ming3` instead."""
    return _Ming if getattr(model, "ming3", False) else _Architecture


class MlxAudioEngine:
    # mlx-audio's Models share no typed interface.
    model: Any
    architecture: _Architecture

    def load(self, path, capability, *, extra_repos):
        # No mlx-audio Model voxx registers loads an extra repo.
        # mlx-audio loads Models that speak and Models that listen through different loaders.
        if capability in ("transcribe", "align"):
            self.model = load_stt(path)
        else:
            self.model = load_tts(path)
            self.architecture = _architecture(self.model)()

    def synthesize(self, text, *, model, voice, style, controls, language, seed):
        return self._read(model, seed, text=text, **self.architecture.synthesize(voice=voice, style=style,
                                                                                 controls=controls, language=language))

    def clone(self, text, *, model, reference, reference_text, style, controls, language, seed):
        return self._read(model, seed, text=text, **self.architecture.clone(
            reference=reference, reference_text=reference_text, style=style, controls=controls, language=language))

    def design(self, text, *, model, description, language, seed):
        return self._read(model, seed, text=text, **self.architecture.design(description=description, language=language))

    def _read(self, model, seed, **arguments):
        # mlx samples from one global generator, so seeding it before each Line makes the Line independent of the others.
        mx.random.seed(seed)
        # CustomVoice Models never split a Line; an empty split_pattern keeps the Base ones from splitting it at newlines.
        results = list(self.model.generate(**arguments, split_pattern="", verbose=False))
        mx.clear_cache()
        if len(results) != 1:
            raise VoxxError("engine_split_line", f"mlx-audio read the Line in {len(results)} parts instead of one.",
                            BUG_HINT, {"model": model, "parts": len(results)})
        return np.asarray(results[0].audio, dtype=np.float32), results[0].sample_rate

    def transcribe(self, path, *, model, language, max_tokens):
        # Greedy decoding, so the same Line is always heard the same way; the path lets mlx-audio resample to 16 kHz.
        # No language lets Qwen3-ASR detect it.
        result = self.model.generate(str(path), language=language and LANGUAGE_NAMES[language], max_tokens=max_tokens,
                                     verbose=False)
        mx.clear_cache()
        # mlx-audio stops at the end-of-text token without counting it, so only a run that never reached it uses them all.
        ran_away = result.generation_tokens >= max_tokens
        if language is not None:
            return Heard(result.text, language, ran_away)
        return Heard(result.text, _tag(result.language), ran_away)

    def languages(self, path, *, model, stretches):
        samples = np.asarray(load_audio(str(path), sr=self.model.sample_rate))
        heard = []
        for start, end in stretches:
            piece = samples[round(start * self.model.sample_rate):round(end * self.model.sample_rate)]
            heard.append(_tag(self.model.generate(piece, max_tokens=LANGUAGE_TOKENS, verbose=False).language))
        mx.clear_cache()
        return heard

    def align(self, path, *, model, text, language):
        if hasattr(self.model, "word_boundary_head"):
            # Cohere Transcribe 2 cuts the text into its own tokens, splitting English words and joining some Chinese
            # characters, so its times are given back word by word as Qwen3-ForcedAligner splits them.
            pieces = _cohere_pieces(self.model, path, text, language)
            mx.clear_cache()
            return regroup(split_words(text, language), pieces)
        # Qwen3-ForcedAligner splits the text into words itself: by character for Chinese, by space for English.
        result = self.model.generate(str(path), text=text, language=LANGUAGE_NAMES[language])
        mx.clear_cache()
        return [(item.text, item.start_time, item.end_time) for item in result]


def _cohere_pieces(model, path, text, language):
    """Cohere Transcribe 2's forced alignment of text with the WAV at path, as [piece, start, end]: its encoder alone,
    with no decoding, as `generate(word_timestamps=True)` times the transcript it decodes. mlx-audio reaches this path
    only through private names, so a new mlx-audio may move them; the real-Model tests would then fail."""
    wav = load_audio(str(path), sr=model.sample_rate)
    features, lengths = model._frontend([wav])
    features = features.astype(model.model["encoder"].subsampler.layers[0].weight.dtype)
    _, _, states = model.encode(features, lengths, timestamps=True)
    length = int(lengths[0].item())
    ctc, boundary = model._alignment_logits(states, features, length)
    samples = np.asarray(wav)
    chunk = {"ctc": ctc, "boundary": boundary, "length": length, "offset": 0.0, "text": text,
             "silence_spans": _detect_quiet_spans(samples, model.sample_rate),
             "edge_silence_spans": _detect_quiet_spans(samples, model.sample_rate, min_duration=QUIET_EDGE_MIN_DURATION),
             "frame_rms": _frame_rms(samples, model.sample_rate)}
    config, frontend = model.config, model._frontend.config
    aligner = ReferenceAligner(model._tokenizer, window=config.word_boundary_window_frames,
                               penalty=config.word_boundary_penalty,
                               min_duration=config.word_boundary_min_duration_frames,
                               subsampling_factor=config.encoder_config["subsampling_factor"],
                               alignment_tokenizer=model._alignment_tokenizer,
                               hop_duration=frontend.hop_length / frontend.sample_rate)
    timed, missed, error = aligner.align_across(text, language, [chunk])
    if missed:
        raise ValueError(f"{len(missed)} words were not aligned: {error}")
    return [(piece, float(start), float(end)) for piece, start, end in timed]


def _tag(heard):
    """The BCP 47 tag of the language Qwen3-ASR named, or None. mlx-audio gives one name per stretch it cut the audio
    into, the first of which speaks for it."""
    heard = heard[0] if isinstance(heard, list) and heard else heard
    return None if heard is None else LANGUAGE_TAGS.get(str(heard).lower())
