# A Passage is cut where its language changes

Qwen3-ASR writes one language for all it heard, `language English<asr_text>…`, then the text in that language. On a 67-second recording that says a Chinese paragraph, the same in English, then another Chinese paragraph, the 1.7B named its first 27-second Passage English with certainty and wrote the opening Chinese as an English translation, so the English appeared twice and the file's `language` came out `en`, though most of it is Chinese. Its other Passages, in one language each, were right. Cut shorter, the same audio showed the pattern: tagged English, the 1.7B wrote the Chinese verbatim over 0–18 s, translated it over 0–22 s, translated both Chinese paragraphs over 0–25 s, and dropped up to six seconds of Chinese before the English outright. The 0.6B tagged the same Passages Chinese and dropped the English stretch instead over 0–25 s. Forcing the language did not help in general: forced to Chinese the 1.7B wrote both languages verbatim, but forced to English it translated just the same. mlx-audio builds the official prompt, and the official toolkit names one language per call too and says nothing of recordings that mix languages; the 8-bit weights could not be compared with the full ones.

Each language on its own was always heard right, and a stretch of a second is enough for either Model to name its language. So unless `--language` names one, each Passage is now heard stretch by stretch first: a stretch ends in the middle of a pause, at least 0.3 seconds 30 dB below the Passage's loudest, and is at least a second long. The Model names the language of each stretch in four tokens; a stretch where it hears none joins the language before it. Where the language changes, the Passage is cut at that pause, and each part is transcribed, and with `--words` aligned, as a Passage of its own in its own language. On the recording above, both Models now write each paragraph in the language it was said in, and the file's `language` is `zh`.

## Considered options

- **Force the language heard most.** Rejected: forced to English, the 1.7B still translates Chinese, and which language a mixed Passage should be forced to is the question to begin with.
- **Spot a translation in the text and transcribe the Passage again.** Rejected: a Passage the 1.7B translated whole reads as fluent English, with nothing in the text to show it.
- **Shorter Passages.** Rejected: 18 seconds was already enough to drop Chinese, and any length can straddle a change of language.
- **Hear the stretches in one batch.** Rejected: mlx-audio's batching is private, and it saved a tenth of the time, since the audio, not the weights, is the cost.
- **Wait for a fix upstream.** The behaviour is the Model's, not mlx-audio's, so a fix would mean new weights; voxx needs to transcribe these recordings now.

## Consequences

- Hearing the stretches costs about a fifth of a second each with the 1.7B and a tenth with the 0.6B, a few per Passage: on the recording above, `voxx transcribe` took 21.5 s instead of 14.
- A Transcript can have more Passages than `transcription_started` counted; `passage_done` still marks each thirty-second Passage.
- A Passage with no such pause, such as speech over music, is still heard as one, and a change of language within a sentence, as in 我们用 GitHub Actions 跑 CI, is no change: those are heard as before.
- With `--language`, nothing is cut, and every Passage is transcribed in that language as asked.
- The self-check transcribes a Line in its Narration's language, and `voice add` transcribes a Reference Recording of a few seconds whose text should be passed with `--ref-text` anyway; neither cuts by language.
