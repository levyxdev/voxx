"""`python -m voxx.worker`: JSON-RPC 2.0 requests on stdin, responses on stdout, NDJSON progress on stderr."""

import io
import json
import os
import sys
import traceback
from pathlib import Path
from typing import cast

from voxx.audio import (cut_where_language_changes, finish, prepare_reference, split_media, stretch, token_budget,
                        write_wav)
from voxx.engines import load_engine
from voxx.models import extra_repo_paths, find_model
from voxx.narration import AS_READ
from voxx.output import VoxxError, dumps, progress


class Worker:
    def __init__(self):
        self.engines = {}

    def synthesize_line(self, *, model, engine, model_path, capability, text, language, seed, path, rate=AS_READ, **voice):
        """Reads a Line in a Preset Voice, given as voice, or with capability "clone" in a Cloned Voice, given as
        reference: the path of its Reference Recording (audio) and that recording's words (text). Either way, style
        is the Line's style, or None, and controls its Delivery Controls by field. With capability "design", reads a
        Design Take in a new voice that fits description. A rate other than AS_READ time-stretches what the Model read."""
        reader = self._engine(model, engine, model_path, capability)
        if capability == "design":
            samples, sample_rate = reader.design(text, model=model, description=voice["description"], language=language,
                                                 seed=seed)
        elif capability == "clone":
            samples, sample_rate = reader.clone(text, model=model, reference=Path(voice["reference"]["audio"]),
                                                reference_text=voice["reference"]["text"], style=voice["style"],
                                                controls=voice["controls"], language=language, seed=seed)
        else:
            samples, sample_rate = reader.synthesize(text, model=model, voice=voice["voice"], style=voice["style"],
                                                     controls=voice["controls"], language=language, seed=seed)
        if rate != AS_READ:
            samples = stretch(samples, sample_rate, rate)
        samples, warnings = finish(samples, sample_rate)
        write_wav(Path(path), samples, sample_rate)
        return {"sample_rate": sample_rate, "warnings": warnings}

    def prepare_reference(self, *, source, path):
        return {"warnings": prepare_reference(Path(source), Path(path))}

    def transcribe_line(self, *, model, engine, model_path, capability, language, path):
        """The words heard in the WAV at path; the language heard, or the one given; and whether the Model ran away."""
        heard = self._engine(model, engine, model_path, capability).transcribe(
            Path(path), model=model, language=language, max_tokens=token_budget(Path(path)))
        return {"transcript": heard.text, "language": heard.language, "ran_away": heard.ran_away}

    def split_media(self, *, source, directory):
        return split_media(Path(source), Path(directory))

    def cut_where_language_changes(self, *, model, engine, model_path, capability, passage):
        """The Passage, or its parts if the Model hears its language change at a pause (ADR 0016)."""
        hearer = self._engine(model, engine, model_path, capability)
        return {"passages": cut_where_language_changes(
            passage, lambda stretches: hearer.languages(Path(passage["path"]), model=model, stretches=stretches))}

    def align_line(self, *, model, engine, model_path, capability, text, language, path):
        """The Line's words as [word, start, end], or why the Model could not align them: that costs the Line only its words."""
        aligner = self._engine(model, engine, model_path, capability)
        try:
            return {"words": aligner.align(Path(path), model=model, text=text, language=language)}
        except Exception as e:
            return {"failure": f"{type(e).__name__}: {e}"}

    def _engine(self, model, engine, model_path, capability):
        if model not in self.engines:
            progress("model_loading", model=model)
            loaded = load_engine(engine)
            loaded.load(Path(model_path), capability, extra_repos=extra_repo_paths(find_model(model)))
            self.engines[model] = loaded
            progress("model_loaded", model=model)
        return self.engines[model]


def main():
    # Model libraries print to stdout; keep the protocol on a private copy of it and send their prints to stderr.
    rpc_out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    cast(io.TextIOWrapper, sys.stderr).reconfigure(encoding="utf-8")
    worker = Worker()
    methods = {"synthesize_line": worker.synthesize_line, "transcribe_line": worker.transcribe_line,
               "align_line": worker.align_line, "prepare_reference": worker.prepare_reference,
               "split_media": worker.split_media, "cut_where_language_changes": worker.cut_where_language_changes,
               "shutdown": lambda: None}
    for line in sys.stdin:
        request = json.loads(line)
        response = {"jsonrpc": "2.0", "id": request.get("id")}
        if request["method"] not in methods:
            response["error"] = {"code": -32601, "message": f"Unknown method {request['method']}"}
        else:
            try:
                response["result"] = methods[request["method"]](**request.get("params", {}))
            except VoxxError as e:
                response["error"] = {"code": -32000, "message": e.message, "data": {"voxx": e.to_json(), "exit_code": e.exit_code}}
            except Exception as e:
                response["error"] = {"code": -32603, "message": f"{type(e).__name__}: {e}", "data": {"traceback": traceback.format_exc()}}
        rpc_out.write(dumps(response) + "\n")
        rpc_out.flush()
        if request["method"] == "shutdown":
            return


if __name__ == "__main__":
    main()
