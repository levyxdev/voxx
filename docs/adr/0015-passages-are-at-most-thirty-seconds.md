# Passages are at most thirty seconds, and a Passage that runs away is flagged

2026-12-18: A Passage is also cut where its language changes, since in one language Qwen3-ASR can translate or drop what was said in another ([ADR 0016](0016-a-passage-is-cut-where-its-language-changes.md)).

ADR 0011 cut a Media File into Passages of at most five minutes. On a 232-second song with heavy accompaniment, Qwen3-ASR heard the first twenty seconds and then repeated one phrase until mlx-audio's cap of 8,192 tokens stopped it: one Passage of 8,732 characters, and no warning (levyxdev/voxx#53). The same file cut into 30-second pieces was heard correctly, so the long stretch decoded at once was the cause, not the Model. Now a Passage is at most thirty seconds, cut at the quietest tenth of a second in its last ten, and each Passage may decode only as many tokens as its duration allows, well above the fastest speech. A Passage that uses them all ran away: it keeps the text decoded so far, gets a `runaway_transcript` warning and is not aligned, since its words would not be what was said.

## Considered options

- **Keep five-minute Passages and transcribe only a runaway one again in shorter pieces.** Rejected: it adds a second way to cut a Media File for the rare case, and the pieces can run away too, so the flag is needed anyway.
- **A repetition penalty while decoding.** Rejected: lyrics, numbers and slogans really do repeat, and a penalty would change those words in correct transcripts.
- **Look for a repeated phrase in the text afterwards.** Rejected for the same reason, and it lets the loop decode thousands of tokens first.
- **Register a Model for lyrics, such as MOSS-Music.** Not now: at 5.6 GB and more it is an Audition of its own, and Qwen3-ASR hears this song once its Passages are short.

## Consequences

- A Transcript has many more Passages: about two a minute.
- The language is detected per thirty seconds. A stretch in another language within a Passage was not always kept as that language: ADR 0016 cuts the Passage there.
- The token budget also bounds the transcriptions that check a Line or a Reference Recording, which are shorter than a Passage.
