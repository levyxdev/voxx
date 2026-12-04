# A Voice reads with its own seed

A Line that named no seed was read with a seed drawn at random once per run (levyxdev/voxx#44), so one Voice sounded the same across a Narration but a little different in every Narration, and an agent voicing a series of videos in one Voice had to name a `seed` in each Narration to keep it steady (levyxdev/voxx#52). Now every Voice has a Voice Seed: a Line that names no seed, nor its Narration, is read with the seed the user set for its Voice with `voxx voice seed`, else with one worked out from the Voice's name. A seed the user set is kept beside the Default Voices under `$VOXX_HOME` (ADR 0010), in one table by Voice name, since a Preset Voice has no directory of its own to keep it in. So a Voice reads the same way in every Narration and every run on the machine, and a Voice with no seed set reads the same way on every machine.

## Considered options

- **Draw a seed at random when the Voice is stored and keep it in the Voice.** Rejected: a Preset Voice is not stored, so it would have nowhere to keep one, and every Voice stored before this would need one added.
- **Use the seed of the chosen Design Take.** Rejected: that seed was used in design mode, while every Line of a Designed Voice is read in cloning mode (ADR 0007), so it does not bring back what the user heard; and a Cloned Voice or Preset Voice has none.
- **Keep the Voice Seed with the Default Voice of a language.** Rejected: the same Voice would sound different named in a Narration and read as the default.

## Consequences

- Reading the same Narration twice gives the same audio, as reading its completed Narration again already did.
- A Line read again with `--line` is read with its Voice Seed when something it is read from changed; when nothing did, it takes a new seed, since the same seed would give the same audio.
- Storing a Voice with `voice add` drops any seed the user set under its name, as with `--overwrite`, since that seed was chosen for another recording.
- Copying `$VOXX_HOME/voices/<name>/` to another machine, as ADR 0010 says, moves the Voice but not a seed set for it: set it there again with `voxx voice seed`.
- Renaming a Voice changes the seed worked out from its name; a Voice whose sound matters should have its seed set.
