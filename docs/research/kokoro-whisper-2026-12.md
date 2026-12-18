# Kokoro and Whisper against voxx's Models (2026-12)

## 1. Scope

Question: are Kokoro (TTS) and Whisper (speech-to-text) better than the Models voxx registers now, and can this machine run them? The Models they would compete with are Qwen3-TTS-1.7B (CustomVoice, Base, VoiceDesign), VoxCPM2 and Ming-3.0-tts-0.5B for reading, Qwen3-ASR-1.7B and -0.6B for transcribing, and Qwen3-ForcedAligner-0.6B for Word Timings. Background is in [tts-models-2026-10.md](tts-models-2026-10.md), which ruled Kokoro out in §3.10 (no cloning, Chinese voices graded D) and compared WhisperX alignment with Qwen3-ForcedAligner in §5. This report holds only what is new, re-checked or measured.

Checked on 2026-12-18. Method:
- Licenses, HEAD shas, dates and sizes read from the HF API (`https://huggingface.co/api/models/<repo>?blobs=true`, `.../tree/<sha>?recursive=true`); GitHub licenses from `gh api repos/<owner>/<repo>` (`license.spdx_id`); PyPI licenses from `https://pypi.org/pypi/<package>/json`.
- mlx-audio read from the v0.6.3 source that voxx pins (the installed wheel, with line numbers checked against the [v0.6.3 tag](https://github.com/Neywa-Labs/mlx-audio/tree/v0.6.3)) and from `main` through `gh api`. The latest release is v0.6.12 (2026-12-15).
- Papers and model cards read in full where cited. The arenas were read from the JSON behind each page.
- **Measured on this machine**: Apple M4 (10 cores), 16 GB, macOS 27.2.1. A fresh scratch venv (Python 3.12, `mlx-audio==0.6.3` from PyPI, outside the repo; the repo's `.venv` and `uv.lock` were not touched). Downloads only from PyPI and huggingface.co. The Qwen Models were run from the copies `voxx install` had already put under `~/.voxx/models`, read only. Wall times exclude loading unless stated; peak memory is MLX's own `mx.get_peak_memory()` and `/usr/bin/time -l`'s maximum resident set size; TTS runs use voxx's MLX cache limit of 512 MB, as its Engine does.

Labels follow the previous surveys:
- **Self-reported**: numbers a project reports about itself.
- **Third-party**: numbers measured by someone else. Most "third-party" Whisper numbers here come from its competitors (Qwen, Fun-ASR, BELLE), who measured Whisper in their own model cards.
- **Unverified**: no primary source found.
- **Measured**: measured on this machine for this report. The test sets are small (73 LibriSpeech utterances, 36 synthetic Chinese clips, 10 synthetic English sentences), so they show direction, not a benchmark.

---

## 2. Summary

| Question | Answer |
|---|---|
| Is Kokoro better than voxx's TTS Models? | **No.** It is much smaller and faster, and that is all. It cannot clone or design, takes no style or emotion, its Chinese voices are graded D by its own author, and English words inside Chinese text come out garbled (measured). In English, listeners rank it well below Ming-3.0 (Artificial Analysis Elo 1060 vs 1174). |
| Is Whisper better than Qwen3-ASR for `voxx transcribe`? | **No.** English is a tie; Chinese is about twice as bad on every published table and in our own test (CER 4.2% vs 1.5%). On silence, noise and tones it hallucinated a sentence every time (measured), where Qwen3-ASR returned nothing. |
| Is Whisper better as an aligner? | **No.** It can only time the words it heard, not a Line's known text, and its word boundaries were about twice as far off as Qwen3-ForcedAligner's (mean 74 ms vs 42 ms, p90 250 ms vs 75 ms; measured). |
| Can this M4 with 16 GB run them? | **Yes, both, easily.** Kokoro peaked at 1.8–2.0 GB MLX memory and read at 14× real time; Whisper large-v3-turbo peaked at 2.1 GB. Whisper runs on the pinned mlx-audio 0.6.3 with no new dependency. Kokoro needs the `misaki` G2P package and a spaCy model, and that stack does not install cleanly today (§4.6). |
| Does either deserve an audition? | **No, not now.** Kokoro would only be worth registering as an English-only draft voice if voxx ever wants a fast preview tier. For Chinese transcription, FireRedASR2-AED is the one lead in mlx-audio that claims to beat Qwen3-ASR (§5.7), and Whisper is not. |

---

## 3. Comparison tables

### 3.1 Reading (TTS)

| | Kokoro-82M v1.0 | Qwen3-TTS-1.7B CustomVoice (default) | Ming-3.0-tts-0.5B |
|---|---|---|---|
| Weight license | Apache-2.0 | Apache-2.0 | MIT |
| Clone / design | no / no | no (Base and VoiceDesign are separate Models) / no | yes / yes |
| Preset Voices, zh / en | 8 (all graded D) / 28 (1 A, 1 A-, 2 B-) | 5 / 2 (both male) | 100+ / 3–5 |
| Style, Delivery Controls | none; `speed` only | style by instruct | speed, emotion, pitch, volume |
| Artificial Analysis, Provider Voice (English only) | Elo 1060, rank 72 of 111 | "Qwen3 TTS" 928, rank 99 (open checkpoint or API: unverified) | Elo 1174, rank 29 |
| TTS Arena V2 (English only) | Elo 1476, rank 28 of 48 | not listed | not listed |
| mlx download | 0.36 GB (bf16, safetensors only) | 3.08 GB (8-bit) | 1.62 GB (8-bit) |
| Warm RTF, M4 (**measured**) | 0.07 en / 0.07 zh | 0.57–0.59 en / 0.56–0.59 zh | not measured here; about 1.0 on an M4 Pro (third-party, [mlx-audio README](https://github.com/Blaizzy/mlx-audio/tree/main/mlx_audio/tts/models/dense)) |
| Peak MLX memory (**measured**) | 1.78 GB en / 2.04 GB zh | 6.47 GB en / 6.49 GB zh | not measured here; about 4.4 GB (third-party, same source) |

### 3.2 Transcription (ASR)

WER for English, CER for Chinese, %, lower is better. Every Whisper row was measured by a competitor of Whisper, as noted.

| Test set | Whisper large-v3 | Qwen3-ASR-1.7B | Qwen3-ASR-0.6B | Who measured |
|---|---|---|---|---|
| LibriSpeech clean / other | 1.51 / 3.97 | 1.63 / 3.38 | 2.11 / 4.55 | Qwen ([Qwen3-ASR README](https://github.com/QwenLM/Qwen3-ASR#evaluation)) |
| Fleurs-en | 4.08 | 3.35 | 4.39 | Qwen |
| AISHELL-2 test | 5.06 | 2.71 | 3.15 | Qwen |
| WenetSpeech net / meeting | 9.86 / 19.11 | 4.97 / 5.88 | 5.97 / 6.88 | Qwen |
| Fleurs-zh | 4.09 | 2.41 | 2.88 | Qwen |
| CommonVoice-zh | 12.91 | 5.35 | 6.89 | Qwen |
| Language ID accuracy, 4-set average | 94.1 | 97.9 | 96.8 | Qwen |
| AISHELL-1 / AISHELL-2 / Fleurs-zh | 4.72 / 4.68 / 5.18 | – | – | Fun-ASR ([Fun-ASR-Nano-2512 card](https://huggingface.co/FunAudioLLM/Fun-ASR-Nano-2512)) |
| WenetSpeech net / meeting | 11.89 / 18.39 | – | – | Fun-ASR |
| AISHELL-1 / AISHELL-2 / WenetSpeech meeting | 8.09 / 5.48 / 20.15 | – | – | BELLE ([Belle-whisper-large-v3-zh card](https://huggingface.co/BELLE-2/Belle-whisper-large-v3-zh)) |
| 73 LibriSpeech utterances, one call each (**measured**) | 3.91 (turbo) | 3.48 | 4.00 | this report |
| Same audio cut into 19 Passages of ≤ 29.5 s (**measured**) | 3.48 (turbo) | 3.57 | 4.26 | this report |
| 36 synthetic Chinese clips, 3 voices (**measured**) | 4.23 (turbo) | 1.50 | 1.09 | this report |

The three outside measurements of Whisper on Chinese disagree by up to 1.7× (AISHELL-2 from 4.68 to 5.48, WenetSpeech meeting from 18.4 to 20.2), but every one puts Whisper at roughly twice Qwen3-ASR's error. Whisper's own paper reports only large-v2 on Chinese (§5.2), so there is no self-reported large-v3 Chinese number on a shared test set.

---

## 4. Kokoro

### 4.1 What is new since October

Nothing. The newest checkpoints are still [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) v1.0 (published 2025-01-27, repo last modified 2025-04-10) and [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) (2025-02-26, last modified 2025-03-04); the author's HF account has no newer model ([HF API](https://huggingface.co/api/models?author=hexgrad)). The `kokoro` package's last PyPI release is 0.9.4 (2025-04-05, [PyPI](https://pypi.org/project/kokoro/)), and [hexgrad/kokoro](https://github.com/hexgrad/kokoro) was last pushed on 2025-08-06. New HF repos named Kokoro this month are third-party conversions (ONNX, Core ML, OpenVINO and so on), not new weights.

### 4.2 License

Weights and code are Apache-2.0: `cardData.license` `apache-2.0` for both [v1.0](https://huggingface.co/hexgrad/Kokoro-82M) and [v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh), and `Apache-2.0` for [hexgrad/kokoro](https://github.com/hexgrad/kokoro). The mlx build [mlx-community/Kokoro-82M-bf16](https://huggingface.co/mlx-community/Kokoro-82M-bf16) (HEAD `a71e4d38b236d968966a2002c4c895dbd12b1c3c`) is `apache-2.0` too, though its card names `yl4579/StyleTTS2-LJSpeech` as `base_model` rather than hexgrad's repo. The v1.0 card says the training data included "synthetic audio generated by closed TTS models from large providers"; the v1.1-zh card adds crowdsourced synthetic English and argues the trainer is "not bound by any Terms of Service". That is the author's reading, not a license term; it passes ADR 0003 as written.

The G2P it needs is another matter: see §4.6.

### 4.3 Languages and Chinese

- **v1.0** ([VOICES.md](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md), self-reported grades): 54 voices in 8 languages. American English 20 (only `af_heart` A and `af_bella` A-; `af_nicole` B-; most C or D), British English 8 (`bf_emma` B-, rest C or D), Mandarin 8 (all D, "MM minutes" of training data each). The same page warns of "weakness on short utterances, especially less than 10-20 tokens" and "rushing on long utterances, especially over 400 tokens".
- **v1.1-zh** ([model card](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)): 103 voices, Chinese and English only, from "100 Chinese speakers from a professional dataset" (LongMaoData). The author calls it "not a strict upgrade over its predecessor since it drops many voices". Its repo has voices prefixed `zf`, `zm`, `af` and `bf` only (HF API). No grades are published for these voices.
- **v1.1-zh does not work through mlx-audio.** v1.1-zh reads Zhuyin symbols: its `config.json` vocab adds 66 symbols (ㄅ, ㄆ, … and tone digits) and drops the 9 tone arrows and IPA symbols v1.0 uses for Chinese (`→ ↓ ↗ ↘ ɚ ɤ ɥ ɻ ꭧ`; compared from the two `config.json` files). misaki produces Zhuyin only with `ZHG2P(version='1.1')` ([misaki/zh.py](https://github.com/hexgrad/misaki/blob/main/misaki/zh.py)), but mlx-audio builds `zh.ZHG2P()` with no version, at v0.6.3 ([pipeline.py L163](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.3/mlx_audio/tts/models/kokoro/pipeline.py#L163)) and still on `main`. mlx-community has no v1.1-zh conversion. Running v1.1-zh would mean a G2P of voxx's own inside the Engine.
- **Mixed Chinese and English is broken on v1.0.** In misaki's v1.0 path (`legacy_call`), only runs of Han characters become phonemes; Latin words pass through as raw letters ([misaki/zh.py](https://github.com/hexgrad/misaki/blob/main/misaki/zh.py)). **Measured**: `在 GitHub 上打开 Pull Request，然后点击 Merge 按钮。` read by `zf_xiaoxiao` was heard by Qwen3-ASR-1.7B as `在一度上打开物类HUIS，然后点击页按钮。`; the same Line from Qwen3-TTS `vivian` was heard word for word. CueTake narration is full of product names, so this matters.
- **Pure Chinese is intelligible.** **Measured**: 12 narration-style Chinese sentences read by `zf_xiaoxiao` were transcribed by Qwen3-ASR-1.7B and -0.6B with no character errors. That says nothing about naturalness, which this report could not judge by ear.
- **Long Chinese Lines are cut.** In v0.6.3 the Chinese path truncates a chunk's phonemes at 510 with only a log warning ([pipeline.py L522](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.3/mlx_audio/tts/models/kokoro/pipeline.py#L522)). misaki emits about 4.5 phoneme symbols per Han character (**measured** on the 12 sentences: 1,097 symbols for 244 characters), so a Line beyond roughly 110 characters would lose its end silently. Long English Lines are instead split into several parts ([pipeline.py, `en_tokenize`](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.3/mlx_audio/tts/models/kokoro/pipeline.py)), which voxx's Engine rejects as `engine_split_line`.

### 4.4 Cloning and controls

- **Still no cloning.** The v1.1-zh card's Model Facts: "Decoder only: no diffusion, no encoder release". With no style encoder, a voice can only be one of the shipped style vectors. mlx-audio can average several (`voice="af_bella,af_jessica"`, [pipeline.py `load_voice`](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.3/mlx_audio/tts/models/kokoro/pipeline.py)), which is a blend, not a Designed Voice.
- **Speed only.** `generate(text, voice, speed=1.0, lang_code=…)` divides the predicted durations by `speed` ([kokoro.py L142](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.3/mlx_audio/tts/models/kokoro/kokoro.py#L142)). No emotion, pitch, volume or style input exists. voxx's Rate already time-stretches every Model's audio, so `speed` would add little beyond the speed Delivery Control.
- **Its own word timings, English only.** The English path returns each token's start and end from the predicted durations ([pipeline.py `join_timestamps`](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.3/mlx_audio/tts/models/kokoro/pipeline.py)). voxx aligns every Line anyway, so this is a convenience, not a gain. It was used as ground truth in §5.4.

### 4.5 Arenas

All **third-party** and all **English only**, read on 2026-12-18:
- [Artificial Analysis, Provider Voice](https://artificialanalysis.ai/text-to-speech/leaderboard/provider-voice): "Kokoro 82M v1.0" Elo 1059.75 ±10 over 5,798 appearances, rank 72 of 111. For comparison: Ming-3.0-tts 1174.2 (rank 29), Fish Audio Drama 3 1280.5 (rank 10, top open-weight), Chatterbox 1021.2, "Qwen3 TTS" 928.5 (rank 99). VoxCPM2 is not listed. Kokoro is not on the [Controlled Voice](https://artificialanalysis.ai/text-to-speech/leaderboard/controlled-voice) board, where Ming is rank 22 at 1073.4.
- [TTS Arena V2](https://tts-agi-tts-arena-v2.hf.space/leaderboard) (from `/api/leaderboard`): "Kokoro v1.0" Elo 1476 ±21 over 1,850 votes, rank 28 of 48, the highest open model listed. Qwen3-TTS, VoxCPM2 and Ming are not listed, so the board cannot rank Kokoro against them.
- Since October Kokoro has moved from 1062 to 1060 on AA and from 1464 to 1476 on TTS Arena; Ming has slipped from 1187 to 1174. The gap between them is unchanged at about 115 Elo.

So in English Kokoro sits well above "Qwen3 TTS" (if that row is the open checkpoint, still **unverified**) and well below Ming-3.0, which voxx already registers. Nothing ranks it in Chinese.

### 4.6 Running it with mlx-audio 0.6.3

- **Support**: `mlx_audio/tts/models/kokoro` is in v0.6.3. Since then, `main` has fixed the PL-BERT activation to match the reference (`gelu_new`; 92 → 97 of 100 sentences with identical durations on GPU, per [commit d2dab5d](https://github.com/Neywa-Labs/mlx-audio/commit/d2dab5d)), stopped truncating long unpunctuated sentences ([c88f980](https://github.com/Neywa-Labs/mlx-audio/commit/c88f980)) and sped up the vocoder. voxx would want at least the first, which means moving off 0.6.3.
- **Loading**: mlx-audio infers the model type from the directory name, and the mlx repo's `config.json` has no `model_type`. **Measured**: loading the HF snapshot directory by its sha failed with "Model type a71e4d38… not supported"; a directory named `kokoro-82m` loaded. voxx's install directories are named by Model id, so this would work if the id contains "kokoro".
- **Repo contents**: the mlx repo carries every voice twice, as `.safetensors` and as pickled `.pt` (28 MB of `.pt`). voxx's `files` filter should take only `*.safetensors` and `*.json`: 355,322,783 B.
- **Dependencies** (none ship with mlx-audio; the pipeline imports them on first use, [pipeline.py L19–58](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.3/mlx_audio/tts/models/kokoro/pipeline.py#L19)):
  - `misaki` 0.9.4 (Apache-2.0, [PyPI](https://pypi.org/project/misaki/)), with extras `[en]` and `[zh]`.
  - `misaki[zh]`: `jieba`, `pypinyin`, `pypinyin-dict`, `cn2an`, `ordered-set`, all MIT and pip-installable.
  - `misaki[en]`: `spacy`, `spacy-curated-transformers`, `num2words`, `phonemizer-fork` and `espeakng-loader`. Three problems:
    1. **A model fetched outside `voxx install`.** misaki's English G2P calls `spacy.cli.download("en_core_web_sm")` when the package is missing ([misaki/en.py](https://github.com/hexgrad/misaki/blob/main/misaki/en.py), `G2P.__init__`). That downloads from spaCy's GitHub releases at first use, which breaks [ADR 0003](../adr/0003-models-are-installed-only-by-an-explicit-command.md). An official copy exists on HF as a wheel ([spacy/en_core_web_sm](https://huggingface.co/spacy/en_core_web_sm), MIT, 12.8 MB, version 3.7.1, which spaCy 3.8 accepts with a compatibility warning; measured), but it has to be pip-installed, not loaded from a path.
    2. **It breaks today.** **Measured**: `pip install misaki[en,zh]` resolved `torch` 2.16.0 (537 MB) through `spacy-curated-transformers`, and loading `en_core_web_sm` then failed inside `curated_transformers` with `module 'torch.jit' has no attribute 'script'`. Uninstalling `spacy-curated-transformers`, `curated-transformers`, `curated-tokenizers` and `torch` fixed it; Kokoro needs none of them (they serve only misaki's `trf` mode).
    3. **GPL.** `phonemizer-fork` is GPLv3+ ([PyPI](https://pypi.org/project/phonemizer-fork/)) and `espeakng-loader` (MIT itself, [GitHub](https://github.com/thewh1teagle/espeakng-loader)) bundles `libespeak-ng`, which is GPL-3.0 ([espeak-ng](https://github.com/espeak-ng/espeak-ng)). voxx is Apache-2.0. espeak is only the fallback for out-of-vocabulary English words; mlx-audio catches its absence and skips such words ([pipeline.py L149–154](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.3/mlx_audio/tts/models/kokoro/pipeline.py#L149)), so voxx could leave it out at the cost of silently dropped words. Whether depending on it is acceptable is a decision for the maintainer, not something this report settles.
  - Nothing needs Homebrew: `espeakng-loader` ships the dylib in its wheel (measured: 21 MB).

### 4.7 Measured on this machine

Model `mlx-community/Kokoro-82M-bf16` at `a71e4d38`, three runs each, the same text for both Models. RTF is wall time over audio duration (below 1 is faster than real time).

| Model, Line | Audio | First run | Warm runs | Peak MLX | Max RSS |
|---|---|---|---|---|---|
| Kokoro `af_heart`, 99-character English sentence | 6.9 s | 4.03 s (RTF 0.58; loads spaCy and the G2P) | 0.48–0.51 s (RTF 0.07) | 1.78 GB | 0.64 GB |
| Kokoro `zf_xiaobei`, 42-character Chinese sentence | 10.1 s | 1.07 s (RTF 0.11) | 0.71 s (RTF 0.07) | 2.04 GB | 0.58 GB |
| Qwen3-TTS-1.7B CustomVoice `ryan`, same English | 7.4 s | 4.37 s | 4.27–4.43 s (RTF 0.57–0.60) | 6.47 GB | 3.31 GB |
| Qwen3-TTS-1.7B CustomVoice `vivian`, same Chinese | 10.2 s | 5.95 s | 5.70–5.75 s (RTF 0.56–0.57) | 6.49 GB | 3.31 GB |

Kokoro loads in 0.1 s against Qwen3-TTS's 2 s (warm disk cache; 47 s cold). For a Narration of many short Lines it would finish about eight times sooner.

### 4.8 Where it could fit, and where it falls short

- **Could fit**: a fast, light, English-only `preset_voice` Model, for drafts or previews where turnaround matters more than voice quality: about 14× real time, 0.36 GB, and a usable English female voice (`af_heart`, `af_bella`), which Qwen3-TTS CustomVoice lacks. A Model registered for `en` alone is allowed by the registry's per-Model `languages`.
- **Falls short**:
  - No clone, design, style or emotion: it covers one of voxx's five Capabilities.
  - Chinese is graded D, English inside Chinese is garbled, and v1.1-zh cannot be used through mlx-audio.
  - Listeners rank it about 115 Elo below Ming-3.0, which already gives voxx English female Preset Voices plus Delivery Controls.
  - Its Engine would need misaki, a spaCy model installed by pip, pins to avoid the broken torch chain, a decision on GPL espeak-ng, and handling for Lines that split (English) or get truncated (Chinese).

---

## 5. Whisper

### 5.1 Checkpoints and license

- **No new open Whisper since large-v3-turbo.** The `openai` HF account's newest speech model is [whisper-large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) (created 2024-10-01); later uploads are gpt-oss and others ([HF API](https://huggingface.co/api/models?author=openai&sort=createdAt&direction=-1)). The GitHub repo's latest release is v20250625 ([openai/whisper releases](https://github.com/openai/whisper/releases)).
- **large-v3** (1.55B, 2023-11): 32 decoder layers, 128 mel bins, a new Cantonese token, trained on 1M hours weakly labelled plus 4M hours pseudo-labelled by large-v2 ([announcement, discussion #1762](https://github.com/openai/whisper/discussions/1762); [model card](https://huggingface.co/openai/whisper-large-v3)).
- **large-v3-turbo** (809M, 2024-10): large-v3 with 4 decoder layers, fine-tuned two more epochs; "performs similarly to large-v2", with "larger degradation on some languages like Thai and Cantonese" ([discussion #2363](https://github.com/openai/whisper/discussions/2363)). The README lists about 6 GB of VRAM against about 10 GB for large, and about 8× its speed on an A100 ([README](https://github.com/openai/whisper#available-models-and-languages)).
- **Distil-Whisper**: [distil-large-v3.5](https://huggingface.co/distil-whisper/distil-large-v3.5) is English only (`language: en`), so it cannot transcribe Chinese.
- **License**: code and weights MIT per the [README](https://github.com/openai/whisper#license) and repo license. On HF, large-v3-turbo's `cardData.license` is `mit` but large-v3's is `apache-2.0`; either allows commercial use. The mlx builds tested here ([mlx-community/whisper-large-v3-turbo-asr-fp16](https://huggingface.co/mlx-community/whisper-large-v3-turbo-asr-fp16), HEAD `624c19c9af5603fa73b83bce14d4aeea96156d18`, 1.62 GB) declare **no license** in `cardData`, and their card points to a broken `./whisper-large-v3-turbo` link. voxx would record the upstream license, as it does for other mlx-community builds.

### 5.2 Accuracy as published

- **Self-reported, Whisper paper** ([arXiv 2212.04356](https://arxiv.org/abs/2212.04356); large-v2 only, as large-v3 has no paper):
  - LibriSpeech test-clean / test-other: 2.5 / 4.9 WER with beam search and temperature fallback (Table 9).
  - Chinese: 14.7 on Fleurs (Table 13) and 26.8 on Common Voice 9 (Table 11). For Chinese the paper puts a space between every character, "effectively measuring the character error rate" (Appendix C).
  - These numbers cannot be put next to Qwen's: Qwen measures large-v3, with its own normalisation, on different splits.
- **Self-reported, large-v3**: "10% to 20% reduction of errors compared to large-v2", shown only as a chart over Common Voice 15 and Fleurs ([discussion #1762](https://github.com/openai/whisper/discussions/1762)). OpenAI converted all Chinese to Simplified before scoring "to measure the speech recognition performance without being penalized for outputting in Traditional Chinese".
- **Qwen3-ASR's numbers are self-reported too.** The [README](https://github.com/QwenLM/Qwen3-ASR#evaluation) (paper [arXiv 2601.21337](https://arxiv.org/abs/2601.21337)) ran every model in bf16 with greedy decoding, `max_new_tokens=1024` and no language given. The test sets are shared, but the harness is Qwen's. [FireRedASR2](https://huggingface.co/FireRedTeam/FireRedASR2-AED) measured Qwen3-ASR at 3.76 average CER over 4 Mandarin sets, the only outside number on Qwen3-ASR found.
- **Reading §3.2**: on English, Whisper large-v3 and Qwen3-ASR-1.7B trade places (Whisper better on LibriSpeech clean, Qwen on other, Fleurs and CommonVoice). On Chinese, Qwen3-ASR-1.7B has about half Whisper's error on every set, and a third or less on WenetSpeech meeting (5.88 vs 19.11). BELLE's Chinese fine-tune of large-v3 (Apache-2.0) cuts Whisper's AISHELL-1 CER from 8.09 to 2.78, but its WenetSpeech meeting CER (11.25) is still about twice Qwen3-ASR's (self-reported, [Belle card](https://huggingface.co/BELLE-2/Belle-whisper-large-v3-zh)).

### 5.3 Known issues

- **Hallucination on non-speech.** The model card warns that predictions "may include texts that are not actually spoken" and that the seq2seq architecture is "prone to generating repetitive texts" ([large-v3 card, Limitations](https://huggingface.co/openai/whisper-large-v3)). The paper lists "getting stuck in repeat loops" and "complete hallucination" among long-form failures (§6) and mitigates them with beam search, temperature fallback when the gzip compression ratio exceeds 2.4 or the mean log-probability falls below −1, and a no-speech threshold of 0.6 (§4.5, Table 7). An outside study found "roughly 1% of audio transcriptions contained entire hallucinated phrases or sentences", more often for speakers with long non-vocal stretches (**third-party**, [Careless Whisper, arXiv 2402.08021](https://arxiv.org/abs/2402.08021); it tested OpenAI's API in 2023). Users collect examples in [discussion #1606](https://github.com/openai/whisper/discussions/1606) and [#1873](https://github.com/openai/whisper/discussions/1873).
  - **Measured**, with mlx-audio 0.6.3's defaults (which match the paper's thresholds, [whisper.py L809–830](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.3/mlx_audio/stt/models/whisper/whisper.py#L809)): 30 s of digital silence, 30 s of pink noise, and 30 s of three sine tones over brown noise.

    | Input | Whisper turbo, language detected | Whisper turbo, `language="zh"` | Qwen3-ASR-1.7B, detected | Qwen3-ASR-1.7B, Chinese | Qwen3-ASR-0.6B, detected |
    |---|---|---|---|---|---|
    | Silence | `Thank you.` | `请不吝点赞 订阅 转发 打赏支持明镜与点点栏目` | empty | `嗯。` | empty |
    | Pink noise | `Thank you.` | same sentence | empty | `嗯。` | empty |
    | Tones | `Thank you.` | same sentence | empty | empty | empty |

    The Chinese sentence ("please like, subscribe, share and tip to support the Mingjing and Diandian channels") is a video-channel credit, which suggests it was learned from subtitled video (inferred, not documented by OpenAI). voxx cuts quiet stretches into Passages of their own (ADR 0015), so a Passage of music or silence is exactly where this would show up in a Transcript, and it would not trip voxx's runaway flag: it is short and fluent. With speech followed by 22 s of silence, both models transcribed only the speech (measured).
- **Traditional vs Simplified.** Whisper uses one `zh` token for all varieties of Chinese; OpenAI's answer is to steer it with an initial prompt in Simplified characters ([discussion #277](https://github.com/openai/whisper/discussions/277); still asked about in 2025, [#2544](https://github.com/openai/whisper/discussions/2544)). In our 36 Mandarin clips turbo wrote no Traditional characters (measured: 0 of 722 Han characters changed under OpenCC `t2s`). The risk is real but did not show here.
- **Output style.** **Measured**: turbo wrote half-width commas in Chinese, often dropped all punctuation for Kokoro's voice, wrote `30秒` and `8点` for spoken 三十秒 and 八点, and sometimes returned English in lower case with no punctuation. Qwen3-ASR kept full-width punctuation and spoken numerals. For a self-check that compares the heard text with the Line, Whisper would need numeral normalisation that Qwen3-ASR does not.
- **30-second window.** Whisper hears exactly 30 s at a time and pads shorter audio to 30 s ([model card](https://huggingface.co/openai/whisper-large-v3)). voxx already cuts Media Files into Passages of at most 30 s (ADR 0015), so the window fits voxx. But each short Line checked costs a full 30-second encode, which shows in §5.6.

### 5.4 Word timestamps vs forced alignment

- **How Whisper times words**: dynamic time warping over the cross-attention of chosen alignment heads, on the tokens it decoded ([mlx-audio whisper README](https://github.com/Neywa-Labs/mlx-audio/tree/v0.6.3/mlx_audio/stt/models/whisper), `timing.py`; the same method as [openai/whisper](https://github.com/openai/whisper/blob/main/whisper/timing.py)). It times what it heard, not a given text, so it cannot replace Qwen3-ForcedAligner for a Line whose text is known. For Chinese, words are split on token boundaries ([whisper.py L206](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.3/mlx_audio/stt/models/whisper/whisper.py#L206)), not per character as voxx's Word Timings are.
- **Published**: WhisperX's authors note Whisper's "timestamps … are prone to inaccuracies" ([arXiv 2303.00747](https://arxiv.org/abs/2303.00747)). Qwen's table gives WhisperX (wav2vec2 forced alignment, not Whisper's DTW) an English AAS of 92.1 ms against 37.5 ms for Qwen3-ForcedAligner (**self-reported** by Qwen, [README](https://github.com/QwenLM/Qwen3-ASR#evaluation); already in tts-models-2026-10.md §5.1).
- **Measured**: 10 English sentences read by Kokoro `af_heart`, with Kokoro's own predicted word boundaries as ground truth (§4.4; good to about one 12.5 ms frame, though its pause handling is approximate). Qwen3-ForcedAligner-0.6B (8-bit) was given the text; Whisper turbo transcribed with `word_timestamps=True`.

  | | Sentences usable | Words | Mean start error | Mean end error | Mean boundary error | p90 boundary error |
  |---|---|---|---|---|---|---|
  | Qwen3-ForcedAligner-0.6B | 10 of 10 | 155 | 33.6 ms | 49.9 ms | 41.7 ms | 75 ms |
  | Whisper turbo DTW | 8 of 10 (2 misheard, so no word-for-word match) | 124 | 66.7 ms | 80.7 ms | 73.7 ms | 250 ms |

  Whisper also started the first word at 0.00 s when speech began at about 0.28 s. Qwen3-ForcedAligner's 41.7 ms is close to its self-reported 37.5 ms.

### 5.5 Runtimes on a Mac

- **mlx-audio 0.6.3** (voxx's Engine): `mlx_audio/stt/models/whisper` ports openai/whisper's long-form loop with temperature fallback, compression-ratio and no-speech thresholds, `condition_on_previous_text`, `initial_prompt`, `hallucination_silence_threshold`, `clip_timestamps` and DTW word timestamps ([whisper.py L809–906](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.3/mlx_audio/stt/models/whisper/whisper.py#L809)). It needs no new dependency (measured: it ran in a venv with only mlx-audio's own). `main` has since added a preallocated KV cache, cached cross-attention keys and faster DTW (commits 488aa43, b0bd566, cedd985, 2026-11). It returns no `generation_tokens`, which voxx's Engine uses to flag a runaway Passage, so the Engine would need another runaway test for Whisper.
- **mlx-whisper** ([PyPI](https://pypi.org/project/mlx-whisper/) 0.4.3, MIT, last release 2025-08-29) from ml-explore/mlx-examples: a second MLX port that requires `torch` and `numba`. It offers nothing for voxx that mlx-audio lacks.
- **whisper.cpp** ([ggml-org/whisper.cpp](https://github.com/ggml-org/whisper.cpp), MIT, v1.9.6 of 2026-11-23): full Metal GPU inference on Apple Silicon, an optional Core ML encoder on the Neural Engine ("more than x3 faster compared with CPU-only"), and large needing about 3.9 GB of memory. It is a C++ binary, not an mlx-audio Model, so it would be a new Engine for voxx.
- **mlx builds**: mlx-community has large-v3-turbo in fp16 (1.62 GB), 8-bit (0.87 GB), 6/5/4-bit, and large-v3 in fp16 (3.09 GB) and 8/6/5/4-bit ([HF API](https://huggingface.co/api/models?author=mlx-community&search=whisper-large-v3)), plus BELLE's Chinese fine-tunes.

### 5.6 Measured on this machine

Whisper turbo fp16 against the two Qwen3-ASR 8-bit Models voxx installs. English is wall time for all 481 s of audio; Chinese for all 182 s.

| Workload | Whisper turbo | Qwen3-ASR-1.7B | Qwen3-ASR-0.6B |
|---|---|---|---|
| 73 English utterances, 2–29 s, one call each | 77.7 s (RTF 0.16) | 47.4 s (RTF 0.10) | 43.4 s (RTF 0.09) |
| The same audio as 19 Passages of ≤ 29.5 s | **54.2 s (RTF 0.11)** | 84.5 s (RTF 0.18) | 35.8 s (RTF 0.07) |
| 36 Chinese clips of about 5 s, language given | 40.0 s (RTF 0.22) | – | – |
| The same, language detected | 70.3 s (RTF 0.39) | 20.4 s (RTF 0.11) | 11.9 s (RTF 0.07) |
| Peak MLX memory | 2.14 GB | 3.61 GB | 2.00 GB |
| Max RSS | 1.79 GB | 2.65 GB | 1.00 GB |
| Load (warm) | 1.0–2.5 s | 1.3–2.7 s | 1.3–2.0 s |

Whisper turbo is faster than Qwen3-ASR-1.7B on full 30-second Passages and slower on the short clips a self-check sees, because it encodes 30 s of audio whatever the clip's length. Detecting the language costs it another forward pass per window.

The Chinese clips are synthetic: the 12 sentences of the test read by Qwen3-TTS `vivian`, Kokoro `zf_xiaoxiao` and macOS `say` ("Flo", zh_CN). Per voice, CER (with Arabic numerals mapped to Chinese ones on both sides) was:

| Voice | Whisper turbo | Qwen3-ASR-1.7B | Qwen3-ASR-0.6B |
|---|---|---|---|
| Qwen3-TTS `vivian` | 0.41% | 0.00% | 0.00% |
| Kokoro `zf_xiaoxiao` | 0.41% | 0.00% | 0.00% |
| macOS `say` Flo | 11.89% | 4.51% | 3.28% |

Synthetic speech flatters every model, so these numbers fit the self-check (which hears TTS output) better than real recordings. The direction matches every published table.

### 5.7 Others in the same slot that mlx-audio 0.6.3 already runs

One line each; none was run.
- **FireRedASR2-AED** (1.18B, Apache-2.0, zh + en + dialects): self-reported 3.05 average Mandarin CER vs 3.76 for Qwen3-ASR as FireRed measured it ([card](https://huggingface.co/FireRedTeam/FireRedASR2-AED)); [mlx build](https://huggingface.co/mlx-community/FireRedASR2-AED-mlx) 4.57 GB and declares no license. The one lead worth a look for Chinese; English numbers and timestamps unverified.
- **Fun-ASR-Nano-2512** (0.8B, Apache-2.0, zh/en/ja): self-reported AISHELL-2 2.75, Fleurs-zh 2.56, Fleurs-en 5.96 ([card](https://huggingface.co/FunAudioLLM/Fun-ASR-Nano-2512)), about Qwen3-ASR-0.6B's level; mlx 1.68 GB.
- **SenseVoiceSmall** (234M, non-autoregressive, zh/en/ja/ko/yue): custom "model-license" ([FunASR MODEL_LICENSE](https://github.com/modelscope/FunASR/blob/main/MODEL_LICENSE)), not a standard permissive license, so ADR 0003 would need a reading first.
- **Parakeet TDT v3 / Canary-1B-v2** (CC-BY-4.0): no Chinese ([parakeet card](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3), [canary card](https://huggingface.co/nvidia/canary-1b-v2)). Out.

---

## 6. Can this machine run them

| Candidate | Download | Peak memory on M4 16 GB | Works with mlx-audio 0.6.3 | New dependencies | Verdict |
|---|---|---|---|---|---|
| Kokoro-82M v1.0, mlx bf16 | 0.36 GB (safetensors + json) | 1.8–2.0 GB MLX, 0.6 GB RSS (**measured**) | yes, from a directory named for kokoro | `misaki[en,zh]`, spaCy + `en_core_web_sm` (pip, not by path), and dropping the torch chain; optional GPL espeak-ng | runs; installing it cleanly is the work |
| Kokoro-82M v1.1-zh | 0.39 GB (torch `.pth`, no mlx build) | not tried | **no**: mlx-audio's Chinese G2P emits v1.0 symbols | a G2P of voxx's own | not usable as is |
| Whisper large-v3-turbo, mlx fp16 | 1.62 GB | 2.1 GB MLX, 1.8 GB RSS (**measured**) | yes | none | runs |
| Whisper large-v3-turbo, mlx 8-bit | 0.87 GB | not tried | yes (same code) | none | should run; quality not checked |
| Whisper large-v3, mlx fp16 | 3.09 GB | not tried (over the 2 GB download limit set for this report) | yes (same code) | none | should fit: its weights are 3.1 GB; the README's "~10 GB" of VRAM is for the PyTorch package on a GPU, and its MLX peak is **unverified** |

Alongside them, voxx's worker can hold a reader, an aligner and a transcriber at once (see the cache-limit comment in [`engines/mlx_audio.py`](../../src/voxx/engines/mlx_audio.py)). Swapping in Kokoro or Whisper would lower that total, not raise it. Disk is no concern with about 124 GB free.

---

## 7. Recommendation

1. **Kokoro is not better than voxx's TTS Models for voxx's use.** It wins only on speed (about 8× faster than Qwen3-TTS-1.7B CustomVoice here: RTF 0.07 vs 0.57) and size (0.36 GB vs 3.08 GB, peak 2 GB vs 6.5 GB). It loses on what voxx is for:
   - It cannot clone or design, and it takes no style, emotion, pitch or volume.
   - Its Chinese voices are graded D by their author, and English names inside Chinese Lines come out garbled (measured).
   - In English, listeners rank it about 115 Elo below Ming-3.0, which voxx already ships with English female voices and Delivery Controls.

   The one place it could fit is an English-only `preset_voice` Model for fast drafts. voxx has no draft tier today, and the Engine work (§4.6: misaki, spaCy by pip, a broken torch chain, GPL espeak-ng, split or truncated long Lines) is not worth paying for one. **No audition.** Revisit if voxx adds a preview or draft mode, or if a Kokoro release adds cloning or a Chinese G2P that mlx-audio supports.
2. **Whisper is not better than Qwen3-ASR for transcription.** In English they tie: Qwen's own table splits LibriSpeech between them, and on our 19 Passages Whisper scored 3.48% WER and Qwen3-ASR-1.7B 3.57%. In Chinese Whisper has about twice the error in every published table (Qwen, Fun-ASR and BELLE all measured it) and in our test (4.2% vs 1.5% CER). Language detection is weaker (94.1% vs 97.9%, Qwen-measured). On silence, noise and tones it made up a sentence every time, including a Chinese video-channel credit, while Qwen3-ASR returned nothing (measured). It is faster on full 30-second Passages (RTF 0.11 vs 0.18 for the 1.7B) but slower on short self-check clips, and Qwen3-ASR-0.6B was faster than it on both. **No audition.**
3. **Whisper is not better as an aligner.** It times only the words it heard, so it cannot align a Line's known text. Its word boundaries were about twice as far off as Qwen3-ForcedAligner's (73.7 ms vs 41.7 ms mean, 250 ms vs 75 ms p90, measured). Keep Qwen3-ForcedAligner-0.6B.
4. **This M4 with 16 GB runs both comfortably**: about 2 GB of MLX memory each, measured. Whisper needs nothing beyond the pinned mlx-audio 0.6.3; Kokoro needs the G2P stack of §4.6.
5. **If transcription quality in Chinese is the goal**, the candidate to research next is FireRedASR2-AED, not Whisper. It is Apache-2.0, already in mlx-audio 0.6.3, and the only Model found that claims (self-reported) a lower Mandarin CER than Qwen3-ASR. Its English, its timestamps and its 4.57 GB mlx build are unchecked.

---

## 8. Open and unverified

1. **Kokoro's Chinese naturalness**: graded D by its author, intelligible to Qwen3-ASR in our test, but nobody (us included) has rated how it sounds. No arena tests Chinese.
2. **Kokoro v1.1-zh quality**: no published grades, no mlx build, and unusable through mlx-audio's G2P. Not heard.
3. **Whisper large-v3 (not turbo) on this machine**: not downloaded (3.09 GB). Qwen's table is for large-v3; our measurements are for turbo, which OpenAI says performs "similarly to large-v2".
4. **Whether "Qwen3 TTS" on Artificial Analysis is the open checkpoint** (Elo 928): still unverified, as in October.
5. **Traditional Chinese output**: reported by users, not reproduced in our 36 clips. A real Mandarin recording set would test it better than synthetic speech.
6. **Real Chinese speech**: every Chinese clip here was synthetic. A small real-recording test would firm up §5.6, though the published tables already point the same way.
7. **GPL in Kokoro's English G2P**: whether an Apache-2.0 voxx may depend on `phonemizer-fork` and bundled `libespeak-ng` is a maintainer's decision, not settled here.
8. **FireRedASR2-AED**: license of its mlx build (none declared), English accuracy and timestamps, all unchecked.
