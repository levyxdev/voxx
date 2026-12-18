"""Word Timing: an aligner's words, made safe to cut a Line's audio by. Lightweight: the CLI imports it."""

import math
import unicodedata
import wave


def word_timings(text, aligned, path):
    """The aligner's [word, start, end] list as a Line's `words`: in milliseconds, in order, never overlapping, and
    within the audio at path. None if the words do not spell out the text, ignoring punctuation and spacing."""
    if _letters("".join(word for word, _, _ in aligned)) != _letters(text):
        return None
    with wave.open(str(path)) as audio:
        # Rounded down, so no word ends after the audio does.
        duration = math.floor(audio.getnframes() / audio.getframerate() * 1000) / 1000
    words, previous_end = [], 0.0
    for word, start, end in aligned:
        start = min(max(round(start, 3), previous_end), duration)
        end = min(max(round(end, 3), start), duration)
        words.append({"text": word, "start": start, "end": end})
        previous_end = end
    return words


def _letters(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c)[0] in "LN")


def split_words(text, language):
    """The words of text as Qwen3-ForcedAligner splits them, without punctuation: each Chinese character is a word of
    its own, and letters, digits and apostrophes run together into one. In Chinese a run ends at any other character;
    in other languages only at a space, so "built-in" is the one word "builtin"."""
    # In other languages, a stretch between spaces keeps only its letters, digits and apostrophes, and is one run.
    pieces = [text] if language == "zh" else ["".join(c for c in s if _kept(c)) for s in text.split()]
    words = []
    for piece in pieces:
        run = ""
        for c in piece:
            if _is_cjk(c) or not _kept(c):
                if run:
                    words.append(run)
                run = ""
                if _is_cjk(c):
                    words.append(c)
            else:
                run += c
        if run:
            words.append(run)
    return words


def regroup(words, pieces):
    """Time each of words from an aligner's [piece, start, end] list that cuts the same letters up differently, as
    Cohere Transcribe 2 does: a word starts where the piece holding its first letter does, and ends where the piece
    holding its last does; a piece holding several words shares its time evenly among its letters. Raises ValueError
    if the pieces do not spell out the words."""
    letters = []
    for piece, start, end in pieces:
        own = _letters(piece).casefold()
        step = (end - start) / len(own) if own else 0.0
        letters += [(c, start + i * step, start + (i + 1) * step) for i, c in enumerate(own)]
    if "".join(c for c, _, _ in letters) != _letters("".join(words)).casefold():
        raise ValueError("The aligner's pieces do not spell out the text.")
    timed, at = [], 0
    for word in words:
        count = len(_letters(word).casefold())
        if count == 0:
            continue
        timed.append((word, letters[at][1], letters[at + count - 1][2]))
        at += count
    return timed


def _is_cjk(c):
    return unicodedata.category(c) == "Lo" and "CJK" in unicodedata.name(c, "")


def _kept(c):
    return c == "'" or unicodedata.category(c)[0] in "LN"
