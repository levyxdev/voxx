# Transcription and alignment Models against voxx's (2026-12)

## 1. Scope

Question: is there a transcription (ASR) Model or a forced-alignment Model that is better than the ones voxx uses now, and can this machine run it? There are three slots:
- **`voxx transcribe`**: Qwen3-ASR-1.7B (mlx-community 8-bit).
- **The per-Line self-check, and filling in a Reference Recording's text**: Qwen3-ASR-0.6B (8-bit). Speed matters here.
- **Word Timings**: Qwen3-ForcedAligner-0.6B (8-bit). Its main job is timing a Line's known text after TTS. It also times transcribed Passages under `--words`.

The hard requirements are those of [ADR 0003](../adr/0003-models-are-installed-only-by-an-explicit-command.md) and [tts-models-2026-10.md](tts-models-2026-10.md) §1:
- a weight license that allows commercial use;
- Simplified Chinese and English, both at publishable quality;
- runs on Apple Silicon through mlx-audio, with no torch.

Background is in [kokoro-whisper-2026-12.md](kokoro-whisper-2026-12.md) (Whisper rejected; FireRedASR2-AED named as the one lead) and [tts-models-2026-10.md](tts-models-2026-10.md) §5 (aligners surveyed in October). This report reuses their test clips and method, so its numbers can be read next to theirs.

Checked on 2026-12-18. Method:
- **Candidates**: every speech-to-text family in mlx-audio [v0.6.12](https://github.com/Neywa-Labs/mlx-audio/tree/v0.6.12) (2026-12-15; the repo moved from Blaizzy to Neywa-Labs). The checkpoints come from each family's README, from the [main README's STT table](https://github.com/Neywa-Labs/mlx-audio/tree/v0.6.12#speech-to-text-stt), and from the HF search API.
- **Licenses**: read from `cardData.license` at `https://huggingface.co/api/models/<repo>`, for both the upstream checkpoint and the mlx build. Custom licenses were read in full where they decide the verdict. GitHub licenses come from `gh api repos/<owner>/<repo>`.
- **Published numbers**: read from model cards, GitHub READMEs and two public timing leaderboards, cited at each claim. The Open ASR Leaderboard's own result files need a login, so its numbers are quoted from Cohere's card, which says they are the leaderboard's.
- **Measured on this machine**: Apple M4 (10 cores), 16 GB, macOS 27.2.1, about 120 GB free.
  - A fresh scratch venv: Python 3.12, `mlx-audio==0.6.12` from PyPI, plus `opencc-python-reimplemented` and `cn2an` for scoring. No torch was installed. The venv was outside the repo; the repo's `.venv` and `uv.lock` were not touched.
  - Downloads came only from huggingface.co (official and mlx-community repos) and PyPI.
  - The Qwen Models ran from the copies under `~/.voxx/models`, read only.
  - Every run used voxx's MLX cache limit of 512 MB.
  - Peak memory is MLX's `mx.get_peak_memory()` and `/usr/bin/time -l`'s "peak memory footprint".
  - Speed (§4.4) was measured warm, one Model at a time, best of two passes.
  - The machine was under memory pressure from other apps throughout: 9–11 GB of swap in use. This hurt the 4.6 GB fp32 FireRed build most (§5.3).

Labels follow the previous surveys:
- **Self-reported**: numbers a project reports about itself.
- **Third-party**: numbers measured by someone else. Several "third-party" numbers for Qwen3-ASR come from its competitors (Cohere, FireRed, Fun-ASR), measured in their own model cards.
- **Unverified**: no primary source found.
- **Measured**: measured on this machine for this report. The test sets are small (§4.3), so they show direction, not a benchmark.

---

## 2. Summary

| Slot | Better than the incumbent? | Why |
|---|---|---|
| `voxx transcribe` (Qwen3-ASR-1.7B) | **No.** Cohere Transcribe 2 (2B) is better in English and slightly worse in Chinese. | English WER 2.96% vs 3.48% (measured); Open ASR Leaderboard 4.97 vs 6.15 (third-party). Real Mandarin CER 2.21% vs 1.87% (measured). Code-switched speech 10.8% vs 8.9% (measured). Qwen keeps the lead where voxx needs it most: Chinese and mixed Chinese-English. |
| Per-Line self-check (Qwen3-ASR-0.6B) | **No.** Cohere Transcribe 2 Nano is faster and better in English, but clearly worse in Chinese. | Chinese CER 4.0% vs 2.0% on real speech and 6.3% vs 1.1% on synthetic speech, which is what the self-check hears (measured). It is 2.5× faster on a short Line (0.16 s vs 0.40 s) and peaks at 0.7 GB vs 2.0 GB, but that does not make up for the Chinese errors. |
| Word Timings (Qwen3-ForcedAligner-0.6B) | **Yes, probably: Cohere Transcribe 2 (Nano or 2B) as a forced aligner.** | It aligns a given text. It is ahead on two third-party English timing benchmarks (Buckeye MAE 20–21 ms vs 39 ms; FA-Bench F1@20 ms 0.71 vs 0.40). Here it was ahead in English (36.6 vs 41.7 ms mean, 88.7% vs 73.5% of boundaries within 50 ms) and at Chinese clause edges (25–27 vs 32 ms) (measured). No published Chinese timing numbers exist for it. |
| FireRedASR2-AED (the lead from the last report) | **No.** | Best on synthetic Chinese (0.55% CER), but worse than Qwen3-ASR-1.7B on real Mandarin (3.08% vs 1.87%) and code-switched speech (10.2% vs 8.9%). It writes no punctuation. It dropped a whole Chinese sentence that was followed by silence. Its mlx build is fp32 4.6 GB, declares no license, and ran at about real time here (measured). |
| Anything newer from Qwen? | **No new weights.** | The only new Qwen speech repos are `-hf` Transformers-format copies of the same three Models (2026-06-26). "Qwen3.1 ASR Flash" exists only as an API (§5.1). |
| Can this M4 with 16 GB run the survivors? | **Yes.** | Cohere 2B 8-bit peaked at 2.7 GB MLX and Nano 8-bit at 0.7 GB. Both run on mlx-audio 0.6.12 with no new dependency (measured). |

**Worth an audition: Cohere Transcribe 2 Nano 8-bit as the aligner.** It needs mlx-audio ≥ 0.6.11 (0.6.12 recommended) and a 0.56 GB download. Details are in §6.

---

## 3. Screening: every STT family in mlx-audio 0.6.12

One row per family. "Size" is parameters from the HF API's safetensors count, and the download size of the build mlx-audio would load. The rest of the report covers the rows marked "survivor".

| Family in mlx-audio 0.6.12 | Upstream checkpoint(s) | Weight license (upstream / mlx build) | zh + en | Size | Timestamps / forced alignment | Verdict |
|---|---|---|---|---|---|---|
| `qwen3_asr` | [Qwen/Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B), [-0.6B](https://huggingface.co/Qwen/Qwen3-ASR-0.6B) | apache-2.0 / apache-2.0 | yes | 2.35B / 0.94B params; mlx 8-bit 2.46 / 0.96 GB | through the aligner | **incumbent** |
| `qwen3_forced_aligner` | [Qwen/Qwen3-ForcedAligner-0.6B](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B) | apache-2.0 / apache-2.0 | yes | 0.92B; mlx 8-bit 1.2 GB | forced alignment of known text | **incumbent** |
| `cohere_asr_v2` | [CohereLabs/cohere-transcribe-2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0), [-nano](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano) (released 2026-12-04) | apache-2.0 / apache-2.0 ([mlx-community 8-bit](https://huggingface.co/mlx-community/cohere-transcribe-2.0-8bit), [Nano 8-bit](https://huggingface.co/mlx-community/cohere-transcribe-2.0-nano-8bit)) | yes (14 languages) | 2.15B / 0.46B; mlx 8-bit 2.57 / 0.56 GB | word times for its own transcript **and** forced alignment of a given text (CTC head plus word-boundary head) | **survivor, measured** |
| `fireredasr2` | [FireRedTeam/FireRedASR2-AED](https://huggingface.co/FireRedTeam/FireRedASR2-AED) | apache-2.0 / **none declared** ([mlx build](https://huggingface.co/mlx-community/FireRedASR2-AED-mlx) has no model card) | yes (zh, dialects, en) | 1.14B; mlx fp32 4.57 GB | upstream has token timestamps; the mlx port has none | **survivor, measured** |
| `cohere_asr` | [CohereLabs/cohere-transcribe-03-2026](https://huggingface.co/CohereLabs/cohere-transcribe-03-2026) | apache-2.0 (gated) | yes | 2.07B | none | superseded by `cohere_asr_v2` |
| `fun_asr_nano` | [FunAudioLLM/Fun-ASR-Nano-2512](https://huggingface.co/FunAudioLLM/Fun-ASR-Nano-2512) | apache-2.0 / apache-2.0 | yes (and ja) | 0.8B; mlx 1.66 GB | upstream restored CTC timestamps on 2026-12-15; the mlx build (2026-06-01) and the port have none | not better: about Qwen3-ASR-0.6B's level (§5.5) |
| `glmasr` | [zai-org/GLM-ASR-Nano-2512](https://huggingface.co/zai-org/GLM-ASR-Nano-2512) | mit | yes | 2.26B (the card says 1.5B) | none | not better: behind Qwen3-ASR-1.7B on every shared set (§5.5) |
| `mega_asr` | [zhifeixie/Mega-ASR](https://huggingface.co/zhifeixie/Mega-ASR) | apache-2.0 / apache-2.0 | yes | Qwen3-ASR-1.7B plus a LoRA; mlx bf16 only, 4.17 GB | none | not better on clean audio, by design: it sends clean audio to plain Qwen3-ASR-1.7B (§5.5) |
| `ming_v3_asr` | [inclusionAI/Ming-3.0-asr-tiny](https://huggingface.co/inclusionAI/Ming-3.0-asr-tiny) | mit / none declared on the 4-bit build | yes | 8.87B MoE; mlx 4-bit 5.74 GB | none | not measured: over the 5 GB download cap, and results are published only as charts |
| `mimo_v2_asr` | [XiaomiMiMo/MiMo-V2.5-ASR](https://huggingface.co/XiaomiMiMo/MiMo-V2.5-ASR) | mit / apache-2.0 ([mlx-community](https://huggingface.co/mlx-community/MiMo-V2.5-ASR-MLX)) | yes | 7.6B; mlx 4.51 GB plus the MiMo-Audio-Tokenizer | none | not measured: 8B for a transcriber, and results are published only as charts |
| `vibevoice_asr` | [microsoft/VibeVoice-ASR](https://huggingface.co/microsoft/VibeVoice-ASR) (8.7B), [-Streaming-1.5B](https://huggingface.co/microsoft/VibeVoice-ASR-Streaming-1.5B) | mit | yes | 17.4 GB / 5.6 GB in bf16 | segment timestamps (long-form model only) | not measured: both over 5 GB, and no shared-test-set numbers on the cards |
| `voxtral_realtime` | [mistralai/Voxtral-Mini-4B-Realtime-2602](https://huggingface.co/mistralai/Voxtral-Mini-4B-Realtime-2602) | apache-2.0 | yes | 4.4B | streaming | not better: FLEURS zh 10.45% CER at 480 ms delay (self-reported, [card](https://huggingface.co/mistralai/Voxtral-Mini-4B-Realtime-2602)), against Qwen3-ASR-1.7B's 2.41% (self-reported) |
| `moss_transcribe_diarize` | [OpenMOSS-Team/MOSS-Transcribe-Diarize](https://huggingface.co/OpenMOSS-Team/MOSS-Transcribe-Diarize) | apache-2.0 | yes | 0.91B | segment timestamps plus speaker labels | out of scope: built for multi-speaker diarization; its card reports no single-speaker CER or WER on shared sets |
| `nemotron_asr` | [nvidia/nemotron-3.5-asr-streaming-0.6b](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b) | openmdw-1.1 / "nvidia-open-model-license" on the mlx build | Mandarin only in the "broad-coverage" tier | 0.64B | RNNT token times | fails quality: FLEURS Mandarin CER about 20% (self-reported, card) |
| `nemotron_transcribe` | [nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B) | openmdw-1.1 | yes | 33.7B; the smallest mlx export is 19.3 GB | word timestamps | fails memory: does not fit in 16 GB |
| `sensevoice` | [FunAudioLLM/SenseVoiceSmall](https://huggingface.co/FunAudioLLM/SenseVoiceSmall) | FunASR "model-license" v1.1 ([text](https://github.com/modelscope/FunASR/blob/main/MODEL_LICENSE)) | yes | 0.23B | none | fails the license reading: non-standard terms ("for reference and learning purposes only", automatic termination); also older and weaker than Qwen3-ASR |
| `fish_omni` | [fishaudio/realtime1-mini-thinker](https://huggingface.co/fishaudio/realtime1-mini-thinker) | fish-audio-community-license-1.1 | yes | 36.2B | none | fails license and memory |
| `qwen2_audio` | [Qwen/Qwen2-Audio-7B-Instruct](https://huggingface.co/Qwen/Qwen2-Audio-7B-Instruct) | apache-2.0 | yes | 8.4B | none | not better: an older Qwen audio LLM, superseded by Qwen3-ASR |
| `moss_music` | [OpenMOSS-Team/MOSS-Music-8B-Instruct](https://huggingface.co/OpenMOSS-Team/MOSS-Music-8B-Instruct) | apache-2.0 | yes | 9.1B | lyrics timing | out of scope: music understanding and lyrics |
| `whisper` | [openai/whisper-large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) | mit | yes | 0.81B | DTW word times for its own transcript | already rejected in [kokoro-whisper-2026-12.md](kokoro-whisper-2026-12.md) |
| `voxtral` | [mistralai/Voxtral-Mini-3B-2507](https://huggingface.co/mistralai/Voxtral-Mini-3B-2507) | apache-2.0 | **no zh** | 4.7B | none | fails language |
| `granite_speech`, `granite_speech5_ctc`, `granite_speech_nar` | [granite-speech-5.0-2b](https://huggingface.co/ibm-granite/granite-speech-5.0-2b), [-4.1-2b-plus](https://huggingface.co/ibm-granite/granite-speech-4.1-2b-plus), [-5.0-470m-turboctc](https://huggingface.co/ibm-granite/granite-speech-5.0-470m-turboctc), [-4.1-2b-nar](https://huggingface.co/ibm-granite/granite-speech-4.1-2b-nar) | apache-2.0 | **no zh** transcription (5.0 only translates into Mandarin) | 0.47–2.3B | word timestamps on the plus checkpoint | fails language |
| `higgs_audio_3` | [bosonai/higgs-audio-v3-stt](https://huggingface.co/bosonai/higgs-audio-v3-stt) | apache-2.0 | **en only** | 2.68B | none | fails language |
| `parakeet`, `fluid_speech`, `phonon2`, `canary`, `nemotron_asr` (Unified) | [parakeet-tdt-0.6b-v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3), [fluid-speech-pro](https://huggingface.co/FluidVoice-Labs/fluid-speech-pro), [Phonon-2.5](https://huggingface.co/FermionResearch/Phonon-2.5), [canary-1b-v2](https://huggingface.co/nvidia/canary-1b-v2), [nemotron-labs-unified-asr-0.6b](https://huggingface.co/nvidia/nemotron-labs-unified-asr-0.6b) | cc-by-4.0 or openmdw-1.1 | **no zh** (25 European languages) | 0.6–1B | token times | fails language |
| `phonon` | [FermionResearch/Phonon-1](https://huggingface.co/FermionResearch/Phonon-1) | apache-2.0 | **en only** (a Qwen3-ASR-0.6B fine-tune) | – | segment times | fails language |
| `sovereignai_transcribe` | [salesforce-sovereign-intelligence/SOV-Transcribe-1](https://huggingface.co/salesforce-sovereign-intelligence/SOV-Transcribe-1) | apache-2.0 | **no zh** | 26.6B | none | fails language and memory |
| `moonshine` | UsefulSensors moonshine-tiny and -base ([mlx-audio README](https://github.com/Neywa-Labs/mlx-audio/tree/v0.6.12#speech-to-text-stt): "EN") | – | **en only** in mlx-audio | 27–61M | none | fails language |
| `lasr_ctc` | [google/medasr](https://huggingface.co/google/medasr) | Health AI Developer Foundations terms | **en only**, medical | 0.1B | none | fails license and language |
| `mms` | [facebook/mms-1b-all](https://huggingface.co/facebook/mms-1b-all) | cc-by-nc-4.0 | yes | 0.96B | none | fails license (non-commercial) |
| `wav2vec`, `nemo` | (architecture and helper code, no checkpoint of their own) | – | – | – | `nemo/alignment.py` holds token-time helpers for the NeMo models | not a Model |

**Aligners from outside mlx-audio.** The best English forced aligner on the Nyra benchmark is `nyra_fa` (nyra labs). Zyphra's FuseAlign also ranks high (§4.2). Neither has an mlx-audio port, so both fail the "runs through mlx-audio" requirement. Neither was screened further.

---

## 4. Comparison of the survivors

### 4.1 Transcription, published

WER for English, CER for Chinese, %, lower is better. Each block comes from a different table, with its own text normalization. Compare numbers across columns within a row, never across rows.

| Test set | Qwen3-ASR-1.7B | Qwen3-ASR-0.6B | Cohere 2 (2B) | Cohere 2 Nano | FireRedASR2-AED | Who measured |
|---|---|---|---|---|---|---|
| LibriSpeech clean / other | 1.63 / 3.38 | 2.11 / 4.55 | – | – | – | Qwen, self-reported ([README](https://github.com/QwenLM/Qwen3-ASR#evaluation)) |
| FLEURS en | 3.35 | 4.39 | – | – | – | Qwen |
| AISHELL-2 / WenetSpeech net / meeting | 2.71 / 4.97 / 5.88 | 3.15 / 5.97 / 6.88 | – | – | – | Qwen |
| FLEURS zh | 2.41 | 2.88 | – | – | – | Qwen |
| Open ASR Leaderboard, 9-set English average | 6.15 | 7.07 | **4.97** | 5.77 | – | leaderboard v1.18.0 as quoted in [Cohere's card](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) (third-party for every row) |
| FLEURS en | 3.06 | 4.11 | **2.98** | 3.95 | – | Cohere (self-reported for Cohere, third-party for Qwen) |
| FLEURS zh | 7.39 | 7.73 | **6.84** | 8.83 | – | Cohere |
| HushBench, share of non-speech clips with any output | – | – | 0.00 | 0.61 | – | Cohere |
| AISHELL-1 / AISHELL-2 | 1.48 / 2.71 | – | – | – | **0.57 / 2.51** | FireRed ([GitHub README](https://github.com/FireRedTeam/FireRedASR2S)) |
| WenetSpeech net / meeting | 4.97 / 5.88 | – | – | – | **4.57 / 4.53** | FireRed |
| Mandarin average (4 sets) | 3.76 | – | – | – | **3.05** | FireRed |
| English | – | – | – | – | none published | – |

How to read this:
- **Cohere vs Qwen**: Cohere's own table puts Cohere 2 ahead of Qwen3-ASR-1.7B on both FLEURS English and Chinese. Nano is behind Qwen3-ASR-0.6B on FLEURS Chinese (8.83 vs 7.73).
- **The two FLEURS-zh numbers for Qwen3-ASR-1.7B disagree threefold** (2.41 self-reported, 7.39 measured by Cohere). The test set is the same, so the scoring must differ. FLEURS Mandarin transcripts contain English names in parentheses and Arabic numerals, and each scorer treats them differently. Our own run (§4.3) used only utterances without Latin letters or digits.
- **FireRed vs Qwen**: FireRed measured Qwen3-ASR-1.7B itself and beat it on all four Mandarin sets. The largest gaps are on AISHELL-1 (0.57 vs 1.48) and WenetSpeech meeting (4.53 vs 5.88). No English numbers are published for FireRed.

### 4.2 Alignment, published

| Benchmark | Qwen3-ForcedAligner-0.6B | Cohere 2 (forced alignment) | Cohere 2 Nano (forced alignment) | Who measured |
|---|---|---|---|---|
| Qwen's MFA-labelled set, accumulated average shift (AAS), zh / en | 33.1 / 37.5 ms | – | – | Qwen, self-reported ([model card](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B)) |
| Nyra Speech Timing Benchmark, Buckeye (conversational English, 80,507 words): MAE / share of words within 50 ms | 39.4 ms / 75.0% | **20.2 ms / 88.0%** | 20.9 ms / 87.3% | third-party ([nyrahealth/nyra_speech_timing_benchmark](https://github.com/nyrahealth/nyra_speech_timing_benchmark), 2026-12-07) |
| FA-Bench forced-alignment board (TIMIT, Buckeye): F1 at 20 ms / mean error | 0.402 / 38.8 ms (rank 15) | 0.710 / 20.9 ms | **0.714 / 20.8 ms** (rank 2) | third-party ([Olewave FA-Bench](https://www.olewave.com/en/leaderboard/fa-bench); Olewave scored Cohere on a pre-release and checked the public release against it) |
| Languages evaluated for word timing | 11 | en, fr, nl only | same | Cohere's card ("Word timing has been evaluated on English, French, and Dutch only") |

Both outside benchmarks are English. Cohere times words on a 10 ms grid and Qwen3-ForcedAligner on an 80 ms grid (seen in every output here), which accounts for part of the gap. No published number compares the two in Chinese. Cohere's card adds that Chinese and Japanese "are timed token by token".

### 4.3 Measured on this machine: accuracy

Each test set:
- **LibriSpeech**: the 73 test-clean utterances from the last report, 481 s in all.
- **Passages**: the same audio cut into 19 Passages of at most 29.5 s.
- **Synthetic zh**: the last report's 36 TTS clips, 12 narration sentences read by Qwen3-TTS `vivian`, Kokoro `zf_xiaoxiao` and macOS `say` Flo.
- **FLEURS zh (new, real speech)**: 100 utterances from [google/fleurs](https://huggingface.co/datasets/google/fleurs) `cmn_hans_cn` test (CC-BY-4.0), one per sentence, 1,156 s in all (4–21 s each). Only sentences whose transcript has no Latin letters or digits were used. The 525 MB archive arrived truncated after two network stalls; 848 of 945 files extracted, and the 100 were drawn at random (seed 18) from the 238 eligible.
- **ASCEND mixed (new, code-switched)**: 60 utterances of at least 3 s labelled `mixed` from [CAiRE/ASCEND](https://huggingface.co/datasets/CAiRE/ASCEND) test (CC-BY-SA-4.0). This is conversational Mandarin-English from Hong Kong, 291 s in all. It is scored as mixed error rate: Han characters plus English words.

Scoring: NFKC; Traditional to Simplified (OpenCC t2s); Arabic numerals to Chinese numerals on both sides (cn2an); punctuation and case ignored. Every Model ran with the language detected (`auto`).

| Test set | Qwen3-ASR-1.7B 8-bit | Qwen3-ASR-0.6B 8-bit | Cohere 2 8-bit | Cohere 2 Nano 8-bit | FireRedASR2-AED fp32 | Whisper turbo (last report) |
|---|---|---|---|---|---|---|
| LibriSpeech, 73 utterances, WER | 3.48 | 4.09 | **2.96** | 3.04 | 3.65 | 3.91 |
| Passages, 19 of ≤ 29.5 s, WER | 3.57 | 4.26 | **3.04** | 3.13 | – | 3.48 |
| Synthetic zh, 36 clips, CER | 1.91 | 1.09 | 2.05 | 6.28 | **0.55** | 4.23 |
| FLEURS zh, 100 real utterances, CER | **1.87** | 2.04 | 2.21 | 3.99 | 3.08 | – |
| ASCEND mixed, 60 utterances, MER | **8.85** | 9.05 | 10.76 | 14.29 | 10.16 | – |

Further notes:
- **Precision**: Cohere Nano in the original bf16 weights scored within 0.15 point of its 8-bit build on every set (LibriSpeech 3.04, FLEURS 4.05, synthetic zh 6.15, ASCEND 14.29). 8-bit costs nothing measurable.
- **Runtime version**: Qwen3-ASR under mlx-audio 0.6.12 gave the same LibriSpeech and Passage WER as under 0.6.3 in the last report. One of the 36 synthetic clips changed, which moved Qwen3-ASR-1.7B's synthetic-zh CER from 1.50% to 1.91%.
- **What the Models get wrong** (read from the outputs):
  - Nano's Chinese errors are homophones (`高稳度` for 高纬度, `群局` for 群居, `桶里` for 同理), much like Whisper's last time.
  - FireRed's FLEURS errors are real misrecognitions (`复活节首宴` for 复活节守夜, `会众` heard as `贵族`).
  - Qwen3-ASR-1.7B made few errors on the same utterances.
- **Output style**:
  - Cohere writes Arabic numerals (`30秒`, `8点`) and half-width commas, where Qwen3-ASR writes `三十秒` and full-width punctuation.
  - FireRed's mlx port returns no punctuation at all and lower-case English; punctuation is a separate FireRedPunc Model upstream.
  - For voxx's self-check, which compares the heard text with the Line, Cohere would need numeral normalization, as Whisper would.

**Silence, noise and music** (measured; the last report's 30 s clips, plus a new 30 s synthetic music clip of notes, chords and drum hits):

| Input | Qwen3-ASR-1.7B | Qwen3-ASR-0.6B | Cohere 2 | Cohere 2 Nano | FireRedASR2-AED |
|---|---|---|---|---|---|
| 30 s silence / pink noise / tones / music | empty | empty | empty | empty | empty, but **225 s** on the tones clip |
| English sentence, then 22 s of silence | the sentence | the sentence | the sentence | the sentence | the sentence |
| Chinese sentence, then silence | the sentence | the sentence | the sentence (`30秒`) | the sentence (`30秒`) | **empty: the sentence was dropped** |

None of them hallucinated or ran away. Cohere stopped after one token on every non-speech clip; Qwen3-ASR stopped after three. FireRed's two failures are in §5.3.

### 4.4 Measured on this machine: speed and memory

Warm, one Model at a time, best of two passes:
- **Passage**: 5 Passages of 24–29 s.
- **Short Line**: 10 clips of 3.8–5.9 s (5 LibriSpeech, 5 synthetic Chinese).
- **Aligner rows**: forced alignment of the same clips with their known text.

RTF is wall time over audio duration; below 1 is faster than real time.

| Model | Short Line: RTF / mean wall time | Passage: RTF / mean wall time | Load (warm disk) | Peak MLX memory |
|---|---|---|---|---|
| Qwen3-ASR-1.7B 8-bit | 0.153 / 0.79 s | 0.118 / 3.30 s | 1.6 s | 3.61 GB |
| Qwen3-ASR-0.6B 8-bit | 0.078 / 0.40 s | 0.060 / 1.68 s | 1.7 s | 2.00 GB |
| Cohere 2 8-bit | 0.105 / 0.54 s | 0.072 / 2.02 s | 0.9 s | 2.73 GB |
| Cohere 2 Nano 8-bit | **0.031 / 0.16 s** | **0.018 / 0.52 s** | 0.3 s | **0.70 GB** |
| FireRedASR2-AED fp32 (beam 3) | 0.374 / 1.93 s | 0.974 / 27.2 s | 1.7 s | 5.83 GB |
| *Aligners, known text* | | | | |
| Qwen3-ForcedAligner-0.6B 8-bit | 0.053 / 0.27 s | 0.026 / 0.71 s | 1.9 s | 2.42 GB |
| Cohere 2 8-bit, forced alignment | 0.074 / 0.38 s | 0.039 / 1.10 s | 0.9 s | 2.73 GB |
| Cohere 2 Nano 8-bit, forced alignment | **0.021 / 0.11 s** | **0.010 / 0.28 s** | 0.3 s | **0.70 GB** |

Speed differences:
- Cohere's encoder-decoder transcribes faster than Qwen3-ASR's audio-LLM decoder at the same size class. Nano is about 2.5× faster than Qwen3-ASR-0.6B on short Lines.
- As an aligner, Nano took 0.11 s per short Line against Qwen3-ForcedAligner's 0.27 s, with less than a third of the memory.
- The first forced alignment after loading took 3–5 s extra (numpy and kernel warm-up); later calls did not.

Memory over a whole accuracy run (all sets in one process):

| | Qwen3-ASR-1.7B | Qwen3-ASR-0.6B | Cohere 2 8-bit | Cohere 2 Nano 8-bit | Cohere 2 Nano bf16 | FireRedASR2-AED fp32 |
|---|---|---|---|---|---|---|
| Peak MLX memory | 3.62 GB | 2.00 GB | 2.73 GB | 0.70 GB | 1.07 GB | 5.87 GB |
| Peak memory footprint (`time -l`) | 4.19 GB | 2.47 GB | 2.96 GB | 1.00 GB | 1.28 GB | 6.43 GB |
| Download | 2.46 GB | 0.96 GB | 2.57 GB | 0.56 GB | 0.91 GB | 4.57 GB |

### 4.5 Measured on this machine: word boundaries

**English.** The method is the last report's (§5.4 there):
- 10 English sentences read by Kokoro `af_heart`, with Kokoro's own predicted word boundaries as ground truth. These are good to about one 12.5 ms frame, but its pause handling is approximate.
- A sentence counts only if the aligner returned exactly the truth's words.
- Errors are absolute start and end differences.

| | Sentences used | Words | Mean start | Mean end | Mean boundary error | Median | p90 | Within 50 ms |
|---|---|---|---|---|---|---|---|---|
| Qwen3-ForcedAligner-0.6B 8-bit (0.6.12) | 10 of 10 | 155 | 33.6 ms | 49.9 ms | 41.7 ms | 30.0 ms | 75 ms | 73.5% |
| Cohere 2 8-bit, forced alignment | 10 of 10 | 155 | 28.4 ms | 44.9 ms | **36.6 ms** | 27.5 ms | **55 ms** | **88.7%** |
| Cohere 2 Nano 8-bit, forced alignment | 10 of 10 | 155 | 28.4 ms | 45.4 ms | 36.9 ms | 27.5 ms | 55 ms | 88.4% |
| Cohere 2 8-bit, timing its own transcript | 9 of 10 | 139 | 28.1 ms | 45.0 ms | 36.5 ms | 27.5 ms | 55 ms | 88.8% |
| Whisper turbo DTW (last report) | 8 of 10 | 124 | 66.7 ms | 80.7 ms | 73.7 ms | 35.0 ms | 250 ms | 65.3% |

Qwen3-ForcedAligner's numbers are unchanged from mlx-audio 0.6.3 (41.7 ms then too).

**Chinese.** No Chinese test set with hand-labelled word times was found under the download rules, so this test measures clause edges only:
- The ground truth is the onset and offset of each spoken clause, cut from clean synthetic speech by an energy detector (frames above −35 dB of peak, gaps ≥ 150 ms).
- A clip is used only where the clauses between punctuation marks match the detected speech runs one to one. 19 of the 36 synthetic clips qualified, giving 76 edges.
- The aligner's start of a clause's first character and end of its last character are compared with the truth.
- This tests where a Line and its clauses begin and end. It says nothing about boundaries inside a clause.

| | Edges | Mean error | Median | p90 | Within 50 ms |
|---|---|---|---|---|---|
| Qwen3-ForcedAligner-0.6B 8-bit | 76 | 32.2 ms | 27.0 ms | 72 ms | 77.6% |
| Cohere 2 8-bit, forced alignment | 76 | 26.6 ms | 18.0 ms | 62 ms | 86.8% |
| Cohere 2 Nano 8-bit, forced alignment | 76 | **25.3 ms** | **17.5 ms** | **53 ms** | **88.2%** |

In Chinese both aligners returned times on an 80 ms grid (every character `0.08, 0.16, 0.32, …`). In the mlx port, Cohere's 10 ms boundary head did not refine Chinese characters as it does English words. So inside a Chinese clause neither is finer than the other, and only the edges were better here.

---

## 5. Candidate by candidate

### 5.1 Qwen3-ASR and Qwen3-ForcedAligner: anything new?

- **No new weights.** Qwen's only speech repos since January are [Qwen3-ASR-1.7B-hf](https://huggingface.co/Qwen/Qwen3-ASR-1.7B-hf), [-0.6B-hf](https://huggingface.co/Qwen/Qwen3-ASR-0.6B-hf) and [Qwen3-ForcedAligner-0.6B-hf](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B-hf) (created 2026-06-26; [HF API](https://huggingface.co/api/models?author=Qwen&sort=createdAt&direction=-1)). The GitHub news line of that day announces "Native Transformers support" for them ([QwenLM/Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR)), so they are format conversions.
  - The original repos were last modified on 2026-01-30.
  - The GitHub repo has had no code change since then, only that README news.
  - Qwen4 (2026-12-03) is a vision-language family with no ASR release.
- **API only**: Cohere's table lists "Qwen3.1 ASR Flash", a hosted Qwen ASR that beats open Qwen3-ASR-1.7B on most FLEURS languages but has no open weights.
- **mlx-audio changes since 0.6.3** that touch the incumbents ([qwen3_asr history](https://github.com/Neywa-Labs/mlx-audio/commits/v0.6.12/mlx_audio/stt/models/qwen3_asr)):
  - `max_tokens` is now capped per chunk, not per file (v0.6.6, feb4f59f).
  - ISO language codes are accepted, and CJK chunks are joined without spaces (v0.6.8).
  - Mixed-language spacing and Cantonese tags are fixed (v0.6.8).
  - The official chat template is matched when a context is given.
  - The sampler normalizes logits in float32.
  - No change touched `qwen3_forced_aligner`.
  - Measured effect: identical English WER, one synthetic Chinese clip different (§4.3).

### 5.2 Cohere Transcribe 2 (2B)

- **What it is**: Cohere's second open ASR Model, released 2026-12-04 ([card](https://huggingface.co/CohereLabs/cohere-transcribe-2.0)).
  - Architecture: a FastConformer encoder with a light Transformer decoder, trained from scratch.
  - Two small encoder heads time the words: a Bayes-risk CTC head at 80 ms and a word-boundary head at 10 ms.
  - 14 languages, including Mandarin.
  - Verbatim or clean transcript modes. No prompting, hotwords or diarization.
  - License: Apache-2.0 (card, `cardData`, and the [mlx-community 8-bit build](https://huggingface.co/mlx-community/cohere-transcribe-2.0-8bit), HEAD `062c60e1cbad7fdb2591235b569fb8ba6b709f8b`, 2.57 GB).
  - The [technical report](https://cohere.com/research/papers/cohere-transcribe-2-0-robust-speech-recognition-with-timestamps-2026-12-07) page renders only in a browser and was not read.
- **It is a forced aligner too.** The card shows "Forced alignment: To time a transcript you already have, run the encoder without decoding" (self-reported). The mlx-audio port contains the official alignment driver, ported to numpy in v0.6.11 (`ReferenceAligner.align_across(text, …)` in [alignment.py](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.12/mlx_audio/stt/models/cohere_asr_v2/alignment.py)). The port's README says "a standalone forced-alignment API [is] not implemented" ([README](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.12/mlx_audio/stt/models/cohere_asr_v2/README.md)). This report reached it with a 25-line wrapper (encoder pass, alignment logits, `align_across` with the known text), which an Engine would have to carry too.
- **Transcription**:
  - English: better than Qwen3-ASR-1.7B on every source. Third-party: Open ASR Leaderboard 4.97 vs 6.15. Measured: 2.96% vs 3.48% WER.
  - Chinese and code-switched speech: slightly worse here (FLEURS 2.21% vs 1.87%; ASCEND 10.8% vs 8.9%). Cohere's own FLEURS-zh table says the opposite (6.84 vs 7.39), with a scoring that differs from ours (§4.1).
  - On silence and noise it produced nothing. Cohere reports 0.00% on HushBench (self-reported).
- **Alignment**: best or level-best in every comparison here, in English and at Chinese clause edges (§4.2, §4.5). Timing its own transcript is as good as timing a given text when the words match.
- **Cost**: 2.7 GB of MLX memory, about Qwen3-ASR-1.7B's size (§4.4).

### 5.3 Cohere Transcribe 2 Nano (0.45B)

- **What it is**: the same features at 0.46B parameters ([card](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano), Apache-2.0). The [mlx-community 8-bit build](https://huggingface.co/mlx-community/cohere-transcribe-2.0-nano-8bit) is 0.56 GB (HEAD `a672c2ff33b580749bd81473b4526a1a0b021e9f`).
- **English**: about as good as the 2B. Measured 3.04% vs 2.96% WER; Open ASR Leaderboard 5.77 (third-party). Both beat Qwen3-ASR-0.6B (4.09% measured, 7.07 on the leaderboard).
- **Chinese**: clearly weaker. Measured on FLEURS: 4.0% vs 2.0% for Qwen3-ASR-0.6B. On the synthetic clips, which are what the self-check hears: 6.3% vs 1.1%. Cohere's own FLEURS-zh table agrees in direction (8.83 vs 7.73).
  - For the self-check this is decisive. A homophone error on a correct Line would be reported as a reading mistake. Nano's speed does not make up for that.
- **As an aligner it is as good as the 2B**: 36.9 ms in English, 25.3 ms at Chinese clause edges. On Nyra and FA-Bench it also ties the 2B (third-party).
  - In voxx it would take Qwen3-ForcedAligner's slot. It is about 2.5× faster per Line (0.11 s vs 0.27 s) and needs less than a third of the memory (0.70 GB vs 2.42 GB peak MLX) (§4.4).
  - Aligning a known text does not depend on the decoder's Chinese accuracy: the decoder is never run.

### 5.4 FireRedASR2-AED (the lead from the last report)

- **What it is**: Xiaohongshu's Conformer encoder-decoder (1.14B), Mandarin, 20+ dialects and English ([card](https://huggingface.co/FireRedTeam/FireRedASR2-AED), [GitHub](https://github.com/FireRedTeam/FireRedASR2S), Apache-2.0). The [mlx build](https://huggingface.co/mlx-community/FireRedASR2-AED-mlx) (HEAD `f3212eacfa49b851130b97c63653c8e06ee09bdb`) holds only fp32 weights (4.57 GB) and no model card, so it declares no license. voxx would record the upstream Apache-2.0, as it does for other mlx-community builds.
- **Published**: the lowest Mandarin CER of any open Model found, measured against Qwen3-ASR-1.7B by FireRed itself (§4.1). No English numbers.
- **Measured** (beam size 3, the port's default):
  - Best on synthetic Chinese (0.55% CER).
  - Behind Qwen3-ASR-1.7B on real Mandarin (FLEURS 3.08% vs 1.87%) and code-switching (10.2% vs 8.9%).
  - Close in English (3.65% WER vs 3.48%).
  - So its self-reported lead (AISHELL, WenetSpeech) did not carry over to FLEURS read news speech.
- **Failures** (measured):
  - It dropped a whole Chinese sentence that was followed by about 22 s of silence, returning an empty transcript.
  - It spent 225 s on 30 s of tones before returning nothing.
  - Both failures reproduced when re-run on their own (208 s on the tones clip the second time).
- **No punctuation** (the upstream system adds it with FireRedPunc, which mlx-audio does not run). **No timestamps** in the mlx port.
- **Cost**: fp32 only, 5.9 GB of MLX memory, about real time on this machine under memory pressure (§4.4). voxx would at least need its own quantized conversion.
- **Verdict**: not better for voxx. Its advantage lies in sets voxx does not resemble (telephone and meeting Mandarin), and it lacks punctuation, which voxx's Transcripts show.

### 5.5 Others that pass the license and language rules but were not measured

- **Fun-ASR-Nano-2512** (0.8B, Apache-2.0). Self-reported ([card](https://huggingface.co/FunAudioLLM/Fun-ASR-Nano-2512)): AISHELL-2 2.75, FLEURS-zh 2.56, FLEURS-en 5.96, LibriSpeech 1.76 / 4.33, WenetSpeech meeting 6.60. That is Qwen3-ASR-0.6B's level by Qwen's own table: better on AISHELL-2 and FLEURS-zh, worse on FLEURS-en and WenetSpeech net, from different tables. FireRed measured it at 4.55 average Mandarin CER against 3.76 for Qwen3-ASR-1.7B. Its upstream checkpoint regained CTC timestamps on 2026-12-15; the mlx build and port predate that.
- **GLM-ASR-Nano-2512** (MIT). From the table in Fun-ASR's card, first column, apparently GLM's own figures: AISHELL-1 1.81, LibriSpeech 2.00 / 4.19, FLEURS-en 5.78, WenetSpeech meeting 6.73. That is behind Qwen3-ASR-1.7B on every set they share (FireRed measured Qwen at 1.48 on AISHELL-1).
- **Mega-ASR** (Apache-2.0). A LoRA and an audio-quality router over Qwen3-ASR-1.7B ([card](https://huggingface.co/zhifeixie/Mega-ASR)). Clean audio runs "the unmodified Qwen3-ASR base path" ([mlx-audio README](https://github.com/Neywa-Labs/mlx-audio/blob/v0.6.12/mlx_audio/stt/models/mega_asr/README.md)), so it cannot beat Qwen3-ASR on voxx's clean narration. Its bf16-only build (the base must stay dense for the LoRA) is 4.17 GB. It is worth remembering only if voxx starts transcribing noisy field recordings.
- **Ming-3.0-asr-tiny** (MIT, 8.87B MoE) and **MiMo-V2.5-ASR** (MIT, 7.6B). Both claim state-of-the-art Chinese, but only as charts. They are 4–6 GB even in 4-bit and have no timestamps. They were not downloaded.
- **VibeVoice-ASR** (MIT). Built for hour-long multi-speaker audio. 5.6 GB (1.5B streaming) or 17 GB (long-form) in bf16, and no numbers on shared sets on the cards.

---

## 6. Recommendation

1. **`voxx transcribe`: keep Qwen3-ASR-1.7B.**
   - Cohere Transcribe 2 is the better English transcriber: 15% fewer errors here (2.96% vs 3.48%) and the top open Model on the Open ASR Leaderboard.
   - In Chinese and in mixed Chinese-English it was slightly behind on real speech: 2.21% vs 1.87% on FLEURS, 10.8% vs 8.9% on ASCEND. It also writes numerals as digits.
   - voxx's Transcripts are mostly Chinese or mixed, so this is not a win.
   - A per-language route (Cohere for `en`, Qwen for the rest) would pay off only for English-only Media Files. It is not worth a second transcriber today.
2. **Per-Line self-check: keep Qwen3-ASR-0.6B.**
   - Cohere Transcribe 2 Nano is smaller and faster, and better in English.
   - Its Chinese CER on TTS output was about six times Qwen3-ASR-0.6B's (6.3% vs 1.1%), and about twice on real speech. For a check whose job is to flag misread Chinese Lines, that would be false alarms.
3. **Word Timings: audition Cohere Transcribe 2 Nano 8-bit as the forced aligner.**
   - It is the first aligner found that beats Qwen3-ForcedAligner-0.6B with outside evidence:
     - Buckeye MAE 20.9 vs 39.4 ms, and FA-Bench F1@20 ms 0.71 vs 0.40 (both third-party, English).
     - On this machine, English boundaries were within 50 ms 88% of the time against 74%.
     - Chinese clause edges were 25 vs 32 ms mean error.
   - It is Apache-2.0 and in mlx-audio. Its 8-bit build is 0.56 GB and peaks at 0.7 GB.
   - The 2B aligns no better (third-party and measured), so the Nano is the one to try.
   - What the audition needs:
     - **mlx-audio ≥ 0.6.11** (the alignment driver and its fixes landed there); 0.6.12 is what was measured. voxx pins 0.6.3, so this rides on the planned move to 0.6.12.
     - **An Engine wrapper for forced alignment.** The port exposes word times only through `generate(..., word_timestamps=True)`, which transcribes first. Timing a known Line needs the encoder-only path through `ReferenceAligner.align_across` (§5.2). That uses private names (`_frontend`, `_alignment_logits`, `_alignment_tokenizer`) that may change between mlx-audio releases. An upstream request for a public `align(audio, text, language)` would remove that risk.
     - **A Chinese check by ear or against hand labels**:
       - Inside a Chinese clause both aligners return 80 ms steps, and no one has published Chinese word-timing accuracy for Cohere.
       - The audition should time a few real screen recordings in Chinese and compare cue placement.
       - It should also check the 11 → 14 language change: Cohere lacks yue and ru, which voxx's aligner covers today (zh, yue, en, de, es, fr, it, pt, ru). A Cantonese or Russian Narration would have to keep Qwen3-ForcedAligner.
     - **Download**: [mlx-community/cohere-transcribe-2.0-nano-8bit](https://huggingface.co/mlx-community/cohere-transcribe-2.0-nano-8bit), files `model.safetensors`, `config.json`, `processor_config.json`, `tokenizer*.json`, `special_tokens_map.json` and `alignment_tokenizer/*`, 0.56 GB in all.
4. **FireRedASR2-AED: drop the lead.** Its Mandarin advantage did not show on real read speech here. It writes no punctuation, dropped a sentence before silence, and needs a 4.6 GB fp32 build of unknown license that ran at about real time.
5. **Nothing newer from Qwen** to move to. Re-check when Qwen publishes open weights for its "Qwen3.1 ASR" line.

---

## 7. Open and unverified

1. **Chinese word timing inside clauses**: no hand-labelled Chinese alignment set fit the download rules. §4.5 tests clause edges on synthetic speech only, and both aligners return 80 ms steps for Chinese characters. Cohere says its timing was evaluated on en, fr and nl only.
2. **Cantonese and Russian**: Qwen3-ForcedAligner covers them; Cohere Transcribe 2 does not (its 14 languages lack yue and ru). Not tested.
3. **The FLEURS-zh disagreement**: Qwen self-reports 2.41% for Qwen3-ASR-1.7B, Cohere measured 7.39%, and we measured 1.87% on a subset without Latin letters or digits. The scorers differ; neither outside number was reproduced.
4. **Open ASR Leaderboard values** were read from Cohere's card, because the leaderboard's result datasets need a login.
5. **FireRedASR2-AED's speed** was measured under 9–11 GB of swap from other apps. Its fp32 build suffered most, and a quantized build might run several times faster. Both failures reproduced when re-run alone: the dropped sentence, and 208 s on the tones clip.
6. **Ming-3.0-asr-tiny, MiMo-V2.5-ASR and VibeVoice-ASR**: not downloaded (5 GB cap or size). Their Chinese claims are charts only.
7. **Cohere's technical report** was not read; the page renders only in a browser.
8. **Test sizes**: 73 English utterances, 100 FLEURS and 60 ASCEND utterances, 10 English and 19 Chinese alignment clips. Differences under about half a point of WER or CER, or 5 ms of boundary error, are within noise.
