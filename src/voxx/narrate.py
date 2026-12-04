"""`voxx narrate`: read every Line of a Narration in one worker, then write the completed Narration.

The output directory changes only once every Line has been read: until then the new audio waits in a staging directory
inside it, so a run that fails leaves the earlier output exactly as it was."""

import json
import secrets
from pathlib import Path

from voxx.files import replacing, staging, writable_out
from voxx.models import aligner_for, find_model, is_installed, model_dir, models, require_installed, transcriber_for
from voxx.narration import (AS_READ, CONTROLS, MAX_SEED, check_narration, line_setting, load_narration,
                             respelled_pinyin, respelled_text)
from voxx.output import UNSUPPORTED, USAGE, VoxxError, progress
from voxx.self_check import error_rate
from voxx.voices import default_voices, resolve_voice, voice_seed, voice_seeds
from voxx.words import word_timings
from voxx.worker.client import WorkerProcess

OUTPUT_NAME = "narration.json"
# The settings besides its text, language and Voice that change how a Line sounds, so changing one leaves it stale.
SOUND_SETTINGS = ("style", *CONTROLS, "rate")
READ_ALL_HINT = "Read the whole Narration first: run `voxx narrate` without --line."


def narrate(narration_path, out_dir, model_id=None, line_ids=(), check=False):
    """Read every Line, or with `line_ids` only those Lines, keeping every other Line of the earlier output as it is.
    With `check`, each Line read is transcribed back (ADR 0008)."""
    narration = load_narration(narration_path)
    out = Path(out_dir).resolve()
    chosen = find_model(model_id) if model_id is not None else None
    to_read, kept, used_seeds = narration["lines"], {}, {}
    if line_ids:
        to_read = _lines_to_read_again(narration, list(dict.fromkeys(line_ids)))
        earlier = _earlier_output(out)
        kept = _lines_to_keep(narration, earlier, to_read, chosen)
        used_seeds = _used_seeds(narration, earlier, to_read, chosen)
    # Plan every Line before starting the worker, so a bad Voice fails fast. Only the Models that read are required
    # (ADR 0006): a Line whose aligner or transcriber is not installed is read without it.
    # Read only when some Line needs a Voice Seed, so a Narration that names every seed does without it.
    seeds = voice_seeds() if any(line_setting(narration, line, "seed") is None for line in to_read) else {}
    plans = [_plan_line(narration, line, chosen, check, seeds, used_seeds.get(line["id"])) for line in to_read]
    _refuse_misread_pinyin(narration, to_read, plans)
    require_installed(dict.fromkeys(plan["model"] for plan in plans))
    writable_out(out)

    progress("narration_started", lines=len(plans))
    path = out / OUTPUT_NAME
    with staging(out) as stage:
        with WorkerProcess("narrate") as worker:
            for index, (line, plan) in enumerate(zip(to_read, plans), start=1):
                progress("line_started", id=line["id"], index=index, total=len(plans))
                _read_line(worker, narration, line, plan, stage)
                progress("line_done", id=line["id"], index=index, total=len(plans))
        narration["lines"] = [kept.get(line["id"], line) for line in narration["lines"]]
        with replacing(path) as partial:
            partial.write_text(json.dumps(narration, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # Only renames from here on, so the audio and the Narration disagree for as short a time as can be.
        for line in to_read:
            (stage / line["audio"]).replace(out / line["audio"])
    progress("narration_done", path=str(path))
    return {"path": str(path), "narration": narration}


def _plan_line(narration, line, chosen, check, seeds, used_seed=None):
    """How a Line will be read: its Model, Voice (and the Cloned Voice or Designed Voice it names, if any), the text the
    Model reads (its text with its Respellings applied; everything else keeps the text as written), style,
    Delivery Controls, rate and seed, the Model that times its words, and with `check` the Model that transcribes it back.

    A Line that names no seed, nor its Narration, is read with its Voice Seed, from `seeds` as the user set them, so a
    Voice sounds the same in every Narration (ADR 0014). It is never read with `used_seed`, the seed it was read with
    before, unchanged, since that would give the same audio again.
    """
    model, voice, stored = _resolve_voice_of(narration, line, chosen)
    style, warnings = line_setting(narration, line, "style"), []
    if style is not None and not model.reads_style:
        style = None
        warnings.append({"code": "style_ignored", "message": f"Model {model.id} cannot follow style; read the Line without it."})
    elif style is not None and stored is not None and "style" not in line:
        # A cloning Model reads a Line with style from the Reference Recording alone, so it sounds less like the voice.
        warnings.append({"code": "style_weakens_clone",
                         "message": f"The Narration's style makes Model {model.id} read {voice!r} less like itself, so "
                                    "its Lines may sound like different speakers. Leave style off the top of the "
                                    "Narration and give it only to the Lines that need a different delivery."})
    controls = {f: v for f in CONTROLS if (v := line_setting(narration, line, f)) is not None}
    if controls and not model.reads_controls:
        warnings.append({"code": "controls_ignored", "message": f"Model {model.id} cannot follow {', '.join(controls)}; "
                                                                "read the Line without them."})
        controls = {}
    aligner = aligner_for(model, narration["language"])
    if aligner is None:
        warnings.append({"code": "not_aligned", "message": f"No Model can align {narration['language']!r}, "
                                                           "so the Line has no words."})
    elif not is_installed(aligner):
        warnings.append(_not_installed("aligner_not_installed", aligner, "words"))
        aligner = None
    # The self-check, only when asked for: a Line is transcribed back, unless no Model can transcribe its language.
    transcriber = transcriber_for(model, narration["language"]) if check else None
    if check and transcriber is None:
        warnings.append({"code": "not_checked", "message": f"No Model can transcribe {narration['language']!r}, "
                                                           "so the Line has no transcript or error_rate."})
    elif transcriber is not None and not is_installed(transcriber):
        warnings.append(_not_installed("checker_not_installed", transcriber, "transcript or error_rate", "--line and --check"))
        transcriber = None
    seed = line_setting(narration, line, "seed")
    if seed is None:
        seed = voice_seed(voice, seeds)
    while seed == used_seed:
        seed = secrets.randbelow(MAX_SEED + 1)
    return {"model": model, "voice": voice, "stored": stored, "respelled": respelled_text(narration, line),
            "style": style, "controls": controls, "rate": _sound_setting(narration, line, "rate") or AS_READ, "warnings": warnings,
            "aligner": aligner, "transcriber": transcriber, "seed": seed}


def _refuse_misread_pinyin(narration, to_read, plans):
    """Fail before reading anything when a Line's Respellings give pinyin to a Model that would misread it: Ming reads
    the marks aloud, Qwen3-TTS garbles them (levyxdev/voxx#49)."""
    misread = [(line, plan) for line, plan in zip(to_read, plans)
               if not plan["model"].reads_pinyin and respelled_pinyin(narration, line)]
    if not misread:
        return
    ids = [line["id"] for line, _ in misread]
    unable = list(dict.fromkeys(plan["model"].id for _, plan in misread))
    hint = ("Respell each with a homophone that has only the reading meant, or, once the user agrees, reword its text "
            "so the reading is clear; then take the pinyin out of say.")
    # Another Model changes how every Line sounds, so it is offered only as the user's call, and only one that follows
    # pinyin and reads every such Line's Voice; the Model a Voice was added with first, as it keeps the voice as heard.
    own = [p["stored"].model for _, p in misread if p["stored"] is not None]
    able = sorted((m.id for m in models()
                   if m.reads_pinyin and all(_reads_voice(m, narration, p["voice"]) for _, p in misread)),
                  key=lambda m: m not in own)
    if able:
        hint += (f" Or, if the user agrees to every Line sounding different, read the Narration with --model {able[0]}, "
                 "which follows pinyin.")
    raise VoxxError("pinyin_unsupported", f"say gives pinyin to Lines {', '.join(ids)}, which Model "
                                          f"{', '.join(unable)} cannot follow: it would read the marks aloud or garble "
                                          "them.", hint, {"lines": ids, "models": unable}, UNSUPPORTED)


def _reads_voice(model, narration, voice):
    """Whether `model` can read `voice` in the Narration's language."""
    try:
        resolve_voice(voice, narration["language"], model)
    except VoxxError:
        return False
    return True


def _resolve_voice_of(narration, line, chosen):
    """`resolve_voice` for the Voice a Line names, else its Narration's, else the Default Voice of its language. A Default
    Voice that cannot be read fails as a Voice the Narration names would, and says it is the default."""
    language, voice = narration["language"], line_setting(narration, line, "voice")
    if voice is not None:
        return resolve_voice(voice, language, chosen)
    voice = default_voices().get(language)
    try:
        return resolve_voice(voice, language, chosen)
    except VoxxError as e:
        # An error about the language, such as a --model that cannot read it, is not the default's doing.
        if voice is None or e.code == "unsupported_language" and chosen is not None:
            raise
        e.details = {**e.details, "default_voice": {"language": language, "voice": voice}}
        e.hint = (f"{voice!r} is the Default Voice of {language}, read because the Narration names no voice. {e.hint} "
                  f"Or name a Voice in the Narration, or change the default with `voxx voice default <name> "
                  f"--language {language}`, or `--clear` it.")
        raise


def _not_installed(code, model, fields, read_again="--line"):
    """The warning on a Line read without a Model that only completes it, because that Model is not installed."""
    return {"code": code, "message": f"Model {model.id} is not installed, so the Line has no {fields}. Tell the user "
                                     f"its size and license from details; once they agree, run `voxx install {model.id}` "
                                     f"and read the Line again with {read_again}.",
            "details": {**model.install_summary(), "command": f"voxx install {model.id}"}}


def _read_line(worker, narration, line, plan, stage):
    """Every step that turns one Line into its audio file in `stage` and completes its fields, for a whole run and
    --line alike."""
    audio = worker.audio_name(line["id"])
    model = plan["model"]
    if stored := plan["stored"]:
        voice = {"capability": "clone", "reference": {"audio": str(stored.reference), "text": stored.reference_text},
                 "style": plan["style"], "controls": plan["controls"]}
    else:
        voice = {"capability": "preset_voice", "voice": plan["voice"], "style": plan["style"], "controls": plan["controls"]}
    result = worker.call("synthesize_line", model=model.id, engine=model.engine, model_path=str(model_dir(model)),
                         text=plan["respelled"], language=narration["language"], seed=plan["seed"], rate=plan["rate"],
                         path=str(stage / audio), **voice)
    line.update(audio=audio, model=model.id, voice=plan["voice"], seed=plan["seed"],
                sample_rate=result["sample_rate"], warnings=plan["warnings"] + result["warnings"])
    # A Line given back from an earlier run may still carry the words and self-check of its earlier audio.
    for field in ("respelled", "words", "transcript", "error_rate"):
        line.pop(field, None)
    # What the audio reads, kept so a later --line can tell it is stale once the Narration's say changes.
    if plan["respelled"] != line["text"]:
        line["respelled"] = plan["respelled"]
    if aligner := plan["aligner"]:
        aligned = worker.call("align_line", model=aligner.id, engine=aligner.engine, model_path=str(model_dir(aligner)),
                              capability="align", text=line["text"], language=narration["language"], path=str(stage / audio))
        words = word_timings(line["text"], aligned["words"], stage / audio) if "words" in aligned else None
        if words is not None:
            line["words"] = words
        else:
            why = (f"failed: {aligned['failure']}" if "failure" in aligned
                   else "returned words that do not spell out the Line's text")
            line["warnings"].append({"code": "not_aligned", "message": f"Model {aligner.id} {why}, so the Line has no words."})
    if transcriber := plan["transcriber"]:
        transcript = worker.call("transcribe_line", model=transcriber.id, engine=transcriber.engine,
                                 model_path=str(model_dir(transcriber)), capability="transcribe",
                                 language=narration["language"], path=str(stage / audio))["transcript"]
        line.update(transcript=transcript, error_rate=error_rate(line["text"], transcript))


def _lines_to_read_again(narration, line_ids):
    by_id = {line["id"]: line for line in narration["lines"]}
    unknown = [i for i in line_ids if i not in by_id]
    if unknown:
        raise VoxxError("unknown_line", f"The Narration has no Line with id {', '.join(map(repr, unknown))}.",
                        "Pass the id of a Line in the Narration to --line.", {"unknown": unknown, "known_lines": list(by_id)}, USAGE)
    return [by_id[i] for i in line_ids]


def _earlier_output(out):
    path = out / OUTPUT_NAME
    try:
        earlier = json.loads(path.read_text(encoding="utf-8"))
        check_narration(earlier)
    except FileNotFoundError:
        raise VoxxError("no_earlier_output", f"--line reads Lines again, but {out} has no {OUTPUT_NAME} from an "
                                              "earlier run.", READ_ALL_HINT, {"path": str(path)}, USAGE)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, VoxxError) as e:
        raise VoxxError("invalid_earlier_output", f"Cannot use {path} from the earlier run: {e}", READ_ALL_HINT,
                        {"path": str(path)}, USAGE)
    return earlier


def _lines_to_keep(narration, earlier, to_read, chosen):
    """The earlier run's Line for every Line not read again, each warned if the Narration now asks it to sound otherwise."""
    earlier_lines = {line["id"]: line for line in earlier["lines"]}
    reading = {line["id"] for line in to_read}
    unread = [line["id"] for line in narration["lines"] if line["id"] not in reading and line["id"] not in earlier_lines]
    if unread:
        raise VoxxError("line_not_read", f"Line {', '.join(map(repr, unread))} has no audio from the earlier run.",
                        "Pass every new Line to --line as well, or read the whole Narration again.", {"unread": unread}, USAGE)
    kept = {}
    for line in narration["lines"]:
        if line["id"] in reading:
            continue
        old = earlier_lines[line["id"]]
        read_with = _read_with(earlier, old)
        # A warning from an earlier --line run is judged again against this Narration.
        warnings = [w for w in old.get("warnings", []) if w.get("code") != "stale_audio"]
        # The Voice this run would read the Line with, as _plan_line resolves it.
        _, voice, _ = _resolve_voice_of(narration, line, chosen)
        changes = _changes(narration, line, read_with, old, voice)
        if changes:
            warnings.append({"code": "stale_audio", "message": f"The audio reads {old['text']!r} in {read_with['language']!r}, "
                                                               f"but {' and '.join(changes)}. Pass --line {line['id']} to read it again.",
                             "details": {"read_with": read_with}})
        kept[line["id"]] = {**old, "warnings": warnings}
    return kept


def _changes(narration, line, read_with, old, voice):
    """How the Narration now asks a Line to sound otherwise than `old`, the earlier run's Line read with `read_with`,
    was read, were it read in `voice`: one phrase per change, none if it would be read from the same text and settings."""
    changes = []
    respelled, old_respelled = respelled_text(narration, line), old.get("respelled", old["text"])
    if line["text"] != old["text"]:
        changes.append(f"its text is now {line['text']!r}")
    elif respelled != old_respelled:
        changes.append(f"it is now read as {respelled!r}, not {old_respelled!r}")
    if narration["language"] != read_with["language"]:
        changes.append(f"the Narration's language is now {narration['language']!r}")
    if voice != old.get("voice"):
        changes.append(f"its voice is now {voice!r}, not {old.get('voice')!r}")
    for field in SOUND_SETTINGS:
        value, old_value = _sound_setting(narration, line, field), read_with.get(field)
        if value != old_value:
            changes.append(f"its {field} is now {_or_none(value)}, not {_or_none(old_value)}")
    return changes


def _used_seeds(narration, earlier, to_read, chosen):
    """The seed each Line read again was read with before, for the Lines nothing has changed since: read with it again,
    they would sound as they did. A Line whose text, Voice, Model or anything else it is read from changed is left
    out, so it reads with its Voice Seed like the Lines around it (ADR 0014)."""
    earlier_lines = {line["id"]: line for line in earlier["lines"]}
    used = {}
    for line in to_read:
        old = earlier_lines.get(line["id"])
        if old is None:
            continue
        model, voice, _ = _resolve_voice_of(narration, line, chosen)
        if model.id == old.get("model") and not _changes(narration, line, _read_with(earlier, old), old, voice):
            used[line["id"]] = old.get("seed")
    return used


def _read_with(earlier, old):
    """The language and SOUND_SETTINGS a Line of the earlier run was read with. A Line that run kept stale was read
    with what its stale_audio warning records, since the earlier run's Narration already asked for the new ones."""
    stale = next((w for w in old.get("warnings", []) if w.get("code") == "stale_audio" and "details" in w), None)
    if stale is not None:
        return stale["details"]["read_with"]
    return {"language": earlier["language"],
            **{field: value for field in SOUND_SETTINGS if (value := _sound_setting(earlier, old, field)) is not None}}


def _sound_setting(narration, line, field):
    """`line_setting` for one of SOUND_SETTINGS, with a rate of AS_READ as none, since both leave the audio as it was."""
    value = line_setting(narration, line, field)
    return None if field == "rate" and value == AS_READ else value


def _or_none(value):
    return "none" if value is None else repr(value)
