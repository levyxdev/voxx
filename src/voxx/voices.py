"""Voices: the Preset Voices of the Models, and the Cloned Voices and Designed Voices `voxx voice add` stores.
Lightweight: the CLI imports it.

A Cloned Voice or Designed Voice is a directory `<voices dir>/<name>/` holding voice.json and the normalized Reference
Recording: a recording of a person for a Cloned Voice, the chosen Design Take for a Designed Voice (ADR 0007). Both are read the same
way, by a Model that clones. The voices dir is $VOXX_HOME/voices, the only one (ADR 0010)."""

import hashlib
import json
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from voxx.design import read_take
from voxx.files import staging
from voxx.models import (check_language, default_clone_model, find_model, is_installed, list_preset_voices, model_dir,
                         models, preset_voice_names, require_installed, resolve_preset_voice, transcriber_for,
                         unsupported_capability, voxx_home)
from voxx.narration import FILE_NAME_BYTES, MAX_SEED, SEED_RULE, check_language_arg, is_file_name
from voxx.output import UNSUPPORTED, USAGE, VoxxError
from voxx.worker.client import WorkerProcess

VOICE_FILE = "voice.json"
# The Default Voice of each language that has one, by language tag, under $VOXX_HOME (ADR 0010).
DEFAULT_VOICES_FILE = "default-voices.json"
# The Voice Seed the user set for each Voice that has one, by Voice name, under $VOXX_HOME (ADR 0014).
VOICE_SEEDS_FILE = "voice-seeds.json"
REFERENCE_FILE = "reference.wav"
NAME_RULE = ("The name of a Cloned Voice or Designed Voice is visible text that does not start with '.', has no '/', "
             f"'\\', control or formatting characters, and is at most {FILE_NAME_BYTES} bytes in UTF-8.")
ARGS_HINT = "Run `voxx schema voice add` to see its arguments."


@dataclass(frozen=True)
class StoredVoice:
    name: str
    path: Path
    reference_text: str
    # The Model that reads it unless `voxx narrate --model` picks another.
    model: str
    source: str
    created: str
    # The Model that transcribed the Reference Recording; None if the reference text was given.
    transcribed_by: str | None
    # A Designed Voice's description, design_model, take and seed; None for a Cloned Voice.
    design: dict | None = None

    @property
    def kind(self):
        return "cloned" if self.design is None else "designed"

    @property
    def reference(self):
        return self.path / REFERENCE_FILE

    def voice_json(self):
        """What voice.json holds."""
        return {"name": self.name, "kind": self.kind, "reference_text": self.reference_text, "model": self.model,
                "source": self.source, "created": self.created, "transcribed_by": self.transcribed_by, **(self.design or {})}

    def to_json(self):
        cloners = [m for m in models() if "clone" in m.capabilities]
        return {**self.voice_json(), "languages": list(dict.fromkeys(l for m in cloners for l in m.languages)),
                "models": [{"model": m.id, "installed": is_installed(m)} for m in cloners], "path": str(self.path)}


def voices_dir():
    return voxx_home() / "voices"


def list_voices(model_id=None, language=None):
    """`voxx voices`: the Preset Voices, then the Cloned Voices and Designed Voices in the voices dir; with `model_id`,
    only the Voices that Model reads, and with `language`, only Preset Voices native to it and the other Voices a
    Model reads in it."""
    if language is not None:
        check_language_arg(language, ARGS_HINT)
    model = find_model(model_id) if model_id is not None else None
    presets, unlisted = list_preset_voices(model, language)
    # Every Model that clones reads every Cloned Voice and Designed Voice.
    stored = [v.to_json() for v in stored_voices()] if model is None or "clone" in model.capabilities else []
    stored = [v for v in stored if language is None or language in (model.languages if model else v["languages"])]
    defaults, seeds = default_voices(), voice_seeds()
    voices = [_as_listed(v, defaults, seeds) for v in [*presets, *stored]]
    return {"voices": voices, "unlisted": unlisted, "defaults": defaults}


def _as_listed(voice, defaults, seeds):
    """A Voice as `voxx voices` lists it: with the languages it is the Default Voice of, and its Voice Seed."""
    name = voice["name"]
    return {**voice, "default_for": sorted(l for l, default in defaults.items() if default == name),
            "voice_seed": voice_seed(name, seeds), "voice_seed_set": name in seeds}


def default_voices():
    """The Default Voice of each language that has one, by language tag."""
    return _read_home_file(DEFAULT_VOICES_FILE, lambda v: isinstance(v, str), "invalid_default_voices",
                           "Default Voices", "set each Default Voice again with `voxx voice default`")


def set_default_voice(name, language, clear=False):
    """`voxx voice default`: make `name` the Default Voice of `language`, or with `clear`, leave it without one."""
    if clear == (name is not None):
        _invalid("Name the Voice to make the default of --language, or pass --clear to leave it without one.")
    check_language_arg(language, ARGS_HINT)
    defaults = default_voices()
    if clear:
        defaults.pop(language, None)
    else:
        # A Voice no Model reads in this language fails here, not at every later narrate.
        resolve_voice(name, language)
        defaults[language] = name
    _write_home_file(DEFAULT_VOICES_FILE, defaults)
    return {"language": language, "voice": defaults.get(language)}


def voice_seeds():
    """The Voice Seed the user set for each Voice that has one, by Voice name."""
    return _read_home_file(VOICE_SEEDS_FILE, lambda v: type(v) is int and 0 <= v <= MAX_SEED, "invalid_voice_seeds",
                           "Voice Seeds", "set each Voice Seed again with `voxx voice seed`")


def voice_seed(name, seeds=None):
    """The Voice Seed of the Voice `name`: the one the user set, else one worked out from its name, the same on every
    machine and in every run (ADR 0014)."""
    seeds = voice_seeds() if seeds is None else seeds
    if name in seeds:
        return seeds[name]
    return int.from_bytes(hashlib.sha256(name.encode("utf-8")).digest()[:4], "big") & MAX_SEED


def set_voice_seed(name, seed=None, clear=False):
    """`voxx voice seed`: make `seed` the Voice Seed of `name`, or with `clear`, go back to the one worked out from
    its name."""
    if clear == (seed is not None):
        _invalid("Give the seed to read the Voice with, or pass --clear to go back to the one worked out from its name.")
    if seed is not None and not 0 <= seed <= MAX_SEED:
        _invalid(SEED_RULE)
    if name not in preset_voice_names() and find_stored_voice(name) is None:
        raise _unknown_voice(name)
    seeds = voice_seeds()
    if clear:
        seeds.pop(name, None)
    else:
        seeds[name] = seed
    _write_home_file(VOICE_SEEDS_FILE, seeds)
    return {"voice": name, "seed": voice_seed(name, seeds), "set": name in seeds}


def _read_home_file(name, valid, code, what, redo):
    """The JSON object in the file `name` under $VOXX_HOME, each value `valid`; {} without the file."""
    path = voxx_home() / name
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError:
        data = None
    if not isinstance(data, dict) or not all(valid(v) for v in data.values()):
        raise VoxxError(code, f"{path} does not hold the {what} as voxx wrote them.", f"Delete the file and {redo}.",
                        {"path": str(path)}, USAGE)
    return data


def _write_home_file(name, data):
    """Writes `data` as the JSON file `name` under $VOXX_HOME, whole or not at all."""
    voxx_home().mkdir(parents=True, exist_ok=True)
    path = voxx_home() / name
    staged = path.with_name(f".{path.name}.tmp")
    staged.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    staged.replace(path)


def stored_voices():
    root = voices_dir()
    if not root.is_dir():
        return []
    return [_load(path) for path in sorted(root.iterdir())
            if path.is_dir() and not path.name.startswith(".") and (path / VOICE_FILE).exists()]


def find_stored_voice(name):
    path = voices_dir() / name
    if not is_file_name(name) or not (path / VOICE_FILE).exists():
        return None
    voice = _load(path)
    # A case-insensitive file system finds "Narrator" for "narrator"; Voices match by their exact name.
    return voice if voice.name == name else None


def resolve_voice(voice, language, model=None):
    """The Model that reads this Voice in this language, the Voice's name, and the Cloned Voice or Designed Voice it
    names, if any.

    A Preset Voice resolves as `resolve_preset_voice` does; a Cloned Voice or Designed Voice is read by the Model it was
    added with, unless `model` is given."""
    if voice is None or voice in preset_voice_names():
        return (*resolve_preset_voice(voice, language, model), None)
    stored = find_stored_voice(voice)
    if stored is None:
        raise _unknown_voice(voice)
    if model is None:
        model = find_model(stored.model)
    elif "clone" not in model.capabilities:
        raise unsupported_capability(model, "clone", f"read a {stored.kind.capitalize()} Voice")
    check_language(model, language)
    return model, voice, stored


def add_voice(name, ref=None, ref_text=None, model_id=None, overwrite=False, from_design=None, take=None):
    """`voxx voice add`: normalize the Reference Recording, transcribe it unless its words are given, and store both as
    a Cloned Voice; or, with `from_design`, store the Design Take numbered `take` and the words it read as a Designed
    Voice."""
    if (ref is None) == (from_design is None):
        _invalid("Pass --ref with a recording for a Cloned Voice, or --from-design and --take for a Designed Voice.")
    if from_design is not None and ref_text is not None:
        _invalid("--ref-text goes with --ref: a Designed Voice's words are the text its Design Takes read.")
    if (from_design is None) != (take is None):
        _invalid("--from-design and --take go together: the --out of `voxx voice design` and the number of the Design "
                 "Take the user chose.")
    if not is_file_name(name):
        raise VoxxError("invalid_voice_name", f"{name!r} cannot name a Voice. {NAME_RULE}", "Pick another name.",
                        {"name": name}, USAGE)
    if name in preset_voice_names():
        raise VoxxError("voice_exists", f"{name!r} is a Preset Voice.", "Pick another name.", {"name": name}, USAGE)
    model = find_model(model_id) if model_id is not None else default_clone_model()
    if "clone" not in model.capabilities:
        raise unsupported_capability(model, "clone", "clone a Voice")
    design = None
    if ref is not None:
        source = Path(ref).resolve()
        if not source.is_file():
            raise VoxxError("reference_not_found", f"No Reference Recording at {source}.", "Check the path given to --ref.",
                            {"ref": str(source)}, USAGE)
    else:
        chosen = read_take(from_design, take)
        source, ref_text = chosen["audio"], chosen["text"]
        design = {"description": chosen["description"], "design_model": chosen["model"], "take": chosen["take"],
                  "seed": chosen["seed"]}
    if ref_text is not None and not ref_text.strip():
        raise VoxxError("invalid_reference_text", "--ref-text is empty.",
                        "Pass the words of the Reference Recording, or leave --ref-text out to transcribe them.", {}, USAGE)
    root = voices_dir()
    path = root / name
    if path.exists() and not overwrite:
        raise VoxxError("voice_exists", f"A Voice is already stored at {path}.",
                        "Pick another name, or pass --overwrite to replace it.", {"name": name, "path": str(path)}, USAGE)
    # Read before anything is stored, so a Voice Seeds file voxx cannot read fails before the Voice changes.
    seeds = voice_seeds()
    transcriber = None
    if ref_text is None:
        # The words are what this step cannot do without, so here the transcriber must be installed (ADR 0006).
        transcriber = transcriber_for(model, None)
        if transcriber is None:
            raise VoxxError("cannot_transcribe", f"No Model on the Engine of {model.id} can transcribe.",
                            "Pass the words of the Reference Recording with --ref-text.", {"model": model.id}, UNSUPPORTED)
        require_installed([transcriber])
    root.mkdir(parents=True, exist_ok=True)

    words = (ref_text or "").strip()
    with staging(root) as stage:
        with WorkerProcess("voice add") as worker:
            prepared = worker.call("prepare_reference", source=str(source), path=str(stage / REFERENCE_FILE))
            if transcriber is not None:
                words = worker.call("transcribe_line", model=transcriber.id, engine=transcriber.engine,
                                    model_path=str(model_dir(transcriber)), capability="transcribe", language=None,
                                    path=str(stage / REFERENCE_FILE))["transcript"].strip()
                if not words:
                    raise VoxxError("reference_not_transcribed", f"Model {transcriber.id} heard no words in {source}.",
                                    "Pass the words of the Reference Recording with --ref-text, or record it again.",
                                    {"ref": str(source), "model": transcriber.id}, USAGE)
        voice = StoredVoice(name, path, words, model.id, str(source),
                            datetime.now(UTC).isoformat(timespec="seconds"), transcriber and transcriber.id, design)
        (stage / VOICE_FILE).write_text(json.dumps(voice.voice_json(), ensure_ascii=False, indent=2) + "\n",
                                        encoding="utf-8")
        _put(stage, path)
    warnings = prepared["warnings"]
    # A seed the user set under this name was chosen for another recording (ADR 0014).
    if seeds.pop(name, None) is not None:
        _write_home_file(VOICE_SEEDS_FILE, seeds)
        warnings.append({"code": "voice_seed_cleared",
                         "message": f"The Voice Seed set for {name!r} was chosen for another recording, so it "
                                    "is cleared: the Voice reads with the seed worked out from its name. Set one again "
                                    "with `voxx voice seed` once the user has heard it."})
    return {**_as_listed(voice.to_json(), default_voices(), seeds), "warnings": warnings}


def _put(stage, path):
    """Moves the finished Voice into place, so the earlier one with its name, if any, is never half replaced."""
    if not path.exists():
        stage.rename(path)
        return
    earlier = stage.with_name(stage.name + "-replaced")
    path.rename(earlier)
    try:
        stage.rename(path)
    except BaseException:
        earlier.rename(path)
        raise
    shutil.rmtree(earlier, ignore_errors=True)


def _load(path):
    file = path / VOICE_FILE
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        fields = {k: data[k] for k in ("name", "reference_text", "model", "source", "created")}
        if not all(isinstance(v, str) and v.strip() for v in fields.values()):
            raise ValueError("name, reference_text, model, source and created must be non-empty strings")
        transcribed_by = data.get("transcribed_by")
        if transcribed_by is not None and not isinstance(transcribed_by, str):
            raise ValueError("transcribed_by must be a string or null")
        if fields["name"] != path.name:
            raise ValueError(f"it names the Voice {fields['name']!r}, not {path.name!r}")
        if not (path / REFERENCE_FILE).is_file():
            raise ValueError(f"{REFERENCE_FILE} is missing")
        # A voice.json from before Designed Voices has no kind: it is a Cloned Voice.
        kind, design = data.get("kind", "cloned"), None
        if kind == "designed":
            design = {k: data[k] for k in ("description", "design_model", "take", "seed")}
            if not (isinstance(design["description"], str) and isinstance(design["design_model"], str)
                    and isinstance(design["take"], int) and isinstance(design["seed"], int)):
                raise ValueError("description and design_model must be strings, and take and seed integers")
        elif kind != "cloned":
            raise ValueError(f"kind must be 'cloned' or 'designed', not {kind!r}")
    except (OSError, UnicodeDecodeError, ValueError, KeyError, TypeError) as e:
        raise VoxxError("invalid_cloned_voice", f"Cannot use the Voice stored at {path}: {e}",
                        "Add the Voice again with `voxx voice add --overwrite`, or remove its directory.",
                        {"path": str(file)}, USAGE)
    return StoredVoice(path=path, transcribed_by=transcribed_by, design=design, **fields)


def _unknown_voice(name):
    known = [*preset_voice_names(), *(v.name for v in stored_voices())]
    return VoxxError("unknown_voice", f"No Preset Voice, Cloned Voice or Designed Voice is named {name!r}.",
                     "Use one of the Voices in details.known_voices, as `voxx voices` lists them.",
                     {"voice": name, "known_voices": known}, USAGE)


def _invalid(message):
    raise VoxxError("invalid_arguments", message, ARGS_HINT, {}, USAGE)
