"""Slow tests with the real Models, in the user's own $VOXX_HOME. Opt in with VOXX_TEST_REAL=1; a test skips when
its Model is not installed. Listening is still a person's job: these only catch audio that is broken or silent."""

import fcntl
import json
import os
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
import pyloudnorm
import pytest
from conftest import VOXX

pytestmark = pytest.mark.skipif(os.environ.get("VOXX_TEST_REAL") != "1", reason="set VOXX_TEST_REAL=1 to use the real Models")

NARRATIONS = {
    "zh": {"language": "zh", "lines": [{"id": "intro", "text": "这是一个新的发送流程。"},
                                       {"id": "send", "text": "点一下发送就完成了。", "style": "语气兴奋"}]},
    "en": {"language": "en", "lines": [{"id": "intro", "text": "This is the new way to send a file."},
                                       {"id": "send", "text": "Press send, and you're done.", "style": "Excited."}]},
    "fr": {"language": "fr", "lines": [{"id": "intro", "text": "Voici la nouvelle façon d'envoyer un fichier."},
                                       {"id": "send", "text": "Appuyez sur envoyer, et c'est fini."}]},
}


def real_voxx(*args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("VOXX_TEST_")}
    process = subprocess.run([str(VOXX), *map(str, args)], capture_output=True, encoding="utf-8", timeout=900, env=env)
    return process.returncode, json.loads(process.stdout)


@pytest.fixture(autouse=True)
def one_model_at_a_time(tmp_path_factory):
    """Several real Models loading at once would run out of memory, so the xdist workers take turns: they share the
    parent of their base temp directories, and a lock there lets one test at a time run."""
    with open(tmp_path_factory.getbasetemp().parent / "voxx-real-models.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


@pytest.fixture(autouse=True)
def real_home(tmp_path, monkeypatch):
    """Every test runs voxx in a $VOXX_HOME of its own that shares the user's installed Models, so the Voices a test
    adds stay out of the user's, and the user's Default Voices do not change what a test reads."""
    user_home = Path(os.environ.get("VOXX_HOME") or Path.home() / ".voxx")
    home = tmp_path / "voxx-home"
    home.mkdir()
    for shared in ("models", "hf-cache"):
        if (user_home / shared).exists():
            (home / shared).symlink_to(user_home / shared)
    monkeypatch.setenv("VOXX_HOME", str(home))
    return home


@pytest.fixture(scope="module")
def installed_models():
    code, result = real_voxx("models", "--installed")
    assert code == 0
    return {m["id"] for m in result["data"]["models"]}


PRESET_SAMPLE_RATES = {"qwen3-tts-1.7b-customvoice": 24_000, "ming-3.0-tts-0.5b": 44_100}


@pytest.fixture(params=list(PRESET_SAMPLE_RATES))
def model(request, installed_models):
    # Every narrate times its Lines' words with the installed aligner (Cohere Transcribe 2 Nano before
    # Qwen3-ForcedAligner) and transcribes them back with Qwen3-ASR.
    for needed in (request.param, "qwen3-forcedaligner-0.6b", "qwen3-asr-0.6b"):
        if needed not in installed_models:
            pytest.skip(f"{needed} is not installed")
    return request.param


def narrate(model, narration, out):
    path = out.with_suffix(".json")
    path.write_text(json.dumps(narration, ensure_ascii=False), encoding="utf-8")
    code, result = real_voxx("narrate", path, "--out", out, "--model", model, "--check")
    assert code == 0, result
    return result["data"]["narration"]["lines"]


@pytest.mark.parametrize("language", ["zh", "en"])
def test_a_real_model_reads_every_line_to_an_audible_wav(model, language, tmp_path):
    out = tmp_path / "out"
    for line in narrate(model, NARRATIONS[language], out):
        assert line["model"] == model
        with wave.open(str(out / line["audio"])) as audio:
            assert audio.getnchannels() == 1
            assert audio.getframerate() == line["sample_rate"] == PRESET_SAMPLE_RATES[model]
            samples = np.frombuffer(audio.readframes(audio.getnframes()), "<i2") / 32768
        seconds = len(samples) / line["sample_rate"]
        assert 1 < seconds < 15, f"{line['id']} is {seconds:.1f} s long"
        assert np.sqrt(np.mean(samples**2)) > 0.01, f"{line['id']} is silent"
        assert abs(pyloudnorm.Meter(line["sample_rate"]).integrated_loudness(samples) - -18) <= 0.5, line["warnings"]


@pytest.mark.parametrize("language", ["zh", "en"])
def test_a_real_model_reads_short_lines_that_qwen3_asr_transcribes_almost_word_for_word(model, language, tmp_path):
    # A Model sometimes reads a Line badly, and catching that is the self-check's job; a fixed seed keeps this test
    # about the pipeline, so it fails only when the pipeline or a pinned Model changes.
    for line in narrate(model, {**NARRATIONS[language], "seed": 42}, tmp_path / "out"):
        assert line["transcript"].strip(), line["id"]
        # One slip in a short Line is allowed; broken audio or the wrong language is not.
        assert line["error_rate"] <= 0.25, (line["id"], line["text"], line["transcript"])


ALIGNERS = ("cohere-transcribe-2.0-nano", "qwen3-forcedaligner-0.6b")


@pytest.fixture(params=ALIGNERS)
def only_aligner(request, real_home, installed_models):
    """The one aligner installed in this test's $VOXX_HOME: the other is left out, so narrate times words with this one."""
    if request.param not in installed_models:
        pytest.skip(f"{request.param} is not installed")
    shared = (real_home / "models").resolve()
    (real_home / "models").unlink()
    (real_home / "models").mkdir()
    for installed in shared.iterdir():
        if installed.name not in ALIGNERS or installed.name == request.param:
            (real_home / "models" / installed.name).symlink_to(installed)
    return request.param


@pytest.mark.parametrize("language", ["zh", "en", "fr"])
def test_each_aligner_times_every_word_of_short_lines(model, only_aligner, language, tmp_path):
    out = tmp_path / "out"
    for line in narrate(model, {**NARRATIONS[language], "seed": 42}, out):
        words = line["words"]
        texts = [w["text"] for w in words]
        if language == "zh":
            assert texts == [c for c in line["text"] if c.isalnum()], texts
        else:
            assert " ".join(texts) == "".join(c for c in line["text"] if c.isalnum() or c in " '").strip(), texts
        with wave.open(str(out / line["audio"])) as audio:
            seconds = audio.getnframes() / audio.getframerate()
        previous_end = 0
        for word in words:
            assert previous_end <= word["start"] <= word["end"] <= seconds, words
            previous_end = word["end"]
        # The speech fills the audio but for 50 ms of silence at each end, so the words should too, within
        # Qwen3-ForcedAligner's 80 ms steps.
        assert words[0]["start"] < 0.4 and words[-1]["end"] > seconds - 0.4, (seconds, words)


def test_the_same_seed_reads_a_line_the_same_way(model, tmp_path):
    narration = {**NARRATIONS["en"], "seed": 42}
    first, second = narrate(model, narration, tmp_path / "first"), narrate(model, narration, tmp_path / "second")

    for a, b in zip(first, second):
        assert (tmp_path / "first" / a["audio"]).read_bytes() == (tmp_path / "second" / b["audio"]).read_bytes()


# A Reference Recording made by a Preset Voice, so the test needs no recording of a real person.
REFERENCE = {"language": "zh", "voice": "serena", "seed": 42,
             "lines": [{"id": "reference", "text": "大家好，这是我录的一段参考音频，用来克隆我的声音。"}]}
CLONE_SAMPLE_RATES = {"voxcpm2": 48_000, "qwen3-tts-1.7b-base": 24_000, "ming-3.0-tts-0.5b": 44_100}


@pytest.fixture(params=list(CLONE_SAMPLE_RATES))
def cloning_model(request, installed_models):
    for needed in (request.param, "qwen3-tts-1.7b-customvoice", "qwen3-forcedaligner-0.6b", "qwen3-asr-0.6b"):
        if needed not in installed_models:
            pytest.skip(f"{needed} is not installed")
    return request.param


@pytest.fixture
def cloned_voice(cloning_model, tmp_path):
    """A Cloned Voice added from a short recording, its words transcribed by Qwen3-ASR."""
    [reference] = narrate("qwen3-tts-1.7b-customvoice", REFERENCE, tmp_path / "reference")
    code, result = real_voxx("voice", "add", "me", "--ref", tmp_path / "reference" / reference["audio"],
                             "--model", cloning_model)
    assert code == 0, result
    assert result["data"]["transcribed_by"] == "qwen3-asr-0.6b"
    assert result["data"]["reference_text"].strip()
    return "me"


@pytest.mark.parametrize("language", ["zh", "en"])
def test_a_cloned_voice_reads_short_lines_that_qwen3_asr_transcribes_almost_word_for_word(cloning_model, cloned_voice,
                                                                                          language, tmp_path):
    out = tmp_path / "out"
    path = out.with_suffix(".json")
    path.write_text(json.dumps({**NARRATIONS[language], "voice": "me", "seed": 42}, ensure_ascii=False), encoding="utf-8")
    code, result = real_voxx("narrate", path, "--out", out, "--check")

    assert code == 0, result
    for line in result["data"]["narration"]["lines"]:
        assert (line["model"], line["voice"]) == (cloning_model, "me")
        with wave.open(str(out / line["audio"])) as audio:
            assert audio.getnchannels() == 1
            assert audio.getframerate() == line["sample_rate"] == CLONE_SAMPLE_RATES[cloning_model]
            samples = np.frombuffer(audio.readframes(audio.getnframes()), "<i2") / 32768
        seconds = len(samples) / line["sample_rate"]
        assert 1 < seconds < 15, f"{line['id']} is {seconds:.1f} s long"
        assert np.sqrt(np.mean(samples**2)) > 0.01, f"{line['id']} is silent"
        assert line["error_rate"] <= 0.25, (line["id"], line["text"], line["transcript"])
    styled = result["data"]["narration"]["lines"][1]
    # VoxCPM2 follows style without reading it out as part of the Line; the others ignore it and say so.
    assert NARRATIONS[language]["lines"][1]["style"].strip(".").lower() not in styled["transcript"].lower()
    assert ("style_ignored" in [w["code"] for w in styled["warnings"]]) == (cloning_model != "voxcpm2")


DESIGN_SAMPLE_RATES = {"voxcpm2": 48_000, "ming-3.0-tts-0.5b": 44_100, "qwen3-tts-1.7b-voicedesign": 24_000}


@pytest.mark.parametrize("designer", list(DESIGN_SAMPLE_RATES))
@pytest.mark.parametrize("language", ["zh", "en"])
def test_a_model_designs_a_voice_that_reads_the_text_without_its_description(installed_models, designer, language,
                                                                           tmp_path):
    for needed in (designer, "qwen3-asr-0.6b"):
        if needed not in installed_models:
            pytest.skip(f"{needed} is not installed")
    describe = {"zh": "温和的中年女声，语速偏慢", "en": "A calm middle-aged female narrator, speaking slowly"}[language]
    text = NARRATIONS[language]["lines"][0]["text"]
    out = tmp_path / "design"
    code, result = real_voxx("voice", "design", "--describe", describe, "--text", text, "--language", language,
                             "--out", out, "--model", designer, "--check")

    assert code == 0, result
    [take] = result["data"]["design"]["takes"]
    assert take["sample_rate"] == DESIGN_SAMPLE_RATES[designer]
    with wave.open(str(out / take["audio"])) as audio:
        samples = np.frombuffer(audio.readframes(audio.getnframes()), "<i2") / 32768
    assert 1 < len(samples) / take["sample_rate"] < 15
    assert np.sqrt(np.mean(samples**2)) > 0.01
    # The known bad take reads its description out loud; the transcript is where it shows.
    assert take["error_rate"] <= 0.25, (text, take["transcript"])


def seconds_of(path):
    with wave.open(str(path)) as audio:
        return audio.getnframes() / audio.getframerate()


@pytest.mark.parametrize("language, voice", [("zh", "灵小柔"), ("en", "US_Emma")])
def test_ming_follows_delivery_controls_in_a_preset_voice_and_in_a_cloned_voice(installed_models, language, voice,
                                                                                tmp_path):
    for needed in ("ming-3.0-tts-0.5b", "qwen3-tts-1.7b-customvoice", "qwen3-forcedaligner-0.6b", "qwen3-asr-0.6b"):
        if needed not in installed_models:
            pytest.skip(f"{needed} is not installed")
    text = {"zh": "这是一个新的发送流程。先选好文件，再填上同事的邮箱，最后点一下发送就完成了。",
            "en": "This is the new way to send a file. Pick the file, type your colleague's email, and press send."}[language]
    # Cloning with an emotion once turned short Lines like this one into a fraction of a second of noise.
    short = {"zh": "这是一个新的发送流程。", "en": "Press send, and you're done."}[language]
    [reference] = narrate("qwen3-tts-1.7b-customvoice", REFERENCE, tmp_path / "reference")
    code, result = real_voxx("voice", "add", "me", "--ref", tmp_path / "reference" / reference["audio"],
                             "--model", "ming-3.0-tts-0.5b")
    assert code == 0, result

    for read_in in (voice, "me"):
        out = tmp_path / read_in
        path = out.with_suffix(".json")
        narration = {"language": language, "voice": read_in, "seed": 42,
                     "lines": [{"id": "slow", "text": text, "speed": "slow"}, {"id": "fast", "text": text, "speed": "fast"},
                               {"id": "happy", "text": short, "emotion": "happy"},
                               {"id": "sad", "text": short, "emotion": "sad", "speed": "slow"}]}
        path.write_text(json.dumps(narration, ensure_ascii=False), encoding="utf-8")
        code, result = real_voxx("narrate", path, "--out", out, "--check")

        assert code == 0, result
        for line in result["data"]["narration"]["lines"]:
            assert line["model"] == "ming-3.0-tts-0.5b"
            assert line["warnings"] == []
            assert line["error_rate"] <= 0.25, (read_in, line["id"], line["transcript"])
        audio = {line["id"]: out / line["audio"] for line in result["data"]["narration"]["lines"]}
        # Ming's speed is a nudge of about 5 to 20 percent, so only the order is certain.
        assert seconds_of(audio["slow"]) > seconds_of(audio["fast"]), read_in


def test_ming_reads_a_preset_voice_whose_name_has_a_space_and_parentheses(installed_models, tmp_path):
    for needed in ("ming-3.0-tts-0.5b", "qwen3-forcedaligner-0.6b", "qwen3-asr-0.6b"):
        if needed not in installed_models:
            pytest.skip(f"{needed} is not installed")
    lines = narrate("ming-3.0-tts-0.5b", {**NARRATIONS["zh"], "voice": "蜡笔小新_野原美伢 (美伢)", "seed": 42},
                    tmp_path / "out")

    for line in lines:
        assert line["voice"] == "蜡笔小新_野原美伢 (美伢)"
        assert line["error_rate"] <= 0.25, (line["id"], line["transcript"])


@pytest.mark.parametrize("transcriber", ["qwen3-asr-0.6b", "qwen3-asr-1.7b"])
@pytest.mark.parametrize("language", ["zh", "en"])
def test_transcribe_reads_back_a_video_of_narrated_lines_with_their_words(installed_models, transcriber, language,
                                                                           tmp_path):
    from voxx.self_check import error_rate

    for needed in ("qwen3-tts-1.7b-customvoice", "qwen3-forcedaligner-0.6b", transcriber):
        if needed not in installed_models:
            pytest.skip(f"{needed} is not installed")
    if shutil.which("ffmpeg") is None:
        pytest.skip("needs ffmpeg to make a video")
    out = tmp_path / "out"
    lines = narrate("qwen3-tts-1.7b-customvoice", {**NARRATIONS[language], "seed": 42}, out)
    video = tmp_path / "demo.mp4"
    inputs = [arg for line in lines for arg in ("-i", str(out / line["audio"]))]
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64", *inputs,
                    "-filter_complex", "".join(f"[{i + 1}:a]" for i in range(len(lines))) + f"concat=n={len(lines)}:v=0:a=1[a]",
                    "-map", "0:v", "-map", "[a]", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(video)], check=True)

    code, result = real_voxx("transcribe", video, "--model", transcriber, "--words")

    assert code == 0, result
    data = result["data"]
    assert data["language"] == language
    said = "".join(line["text"] for line in lines) if language == "zh" else " ".join(line["text"] for line in lines)
    assert error_rate(said, data["text"]) <= 0.15, data["text"]
    [passage] = data["passages"]
    # Speech never uses up the token budget, so no Passage is taken for one that ran away.
    assert passage["warnings"] == []
    assert passage["words"] and all(0 <= w["start"] <= w["end"] <= data["duration"] for w in passage["words"])


MIXED = [("zh", "大家好，这是我最近一个人做的小工具，它能帮你把重复的事情自动做完。"),
         ("en", "Hey everyone, this is a little tool I've been building on my own. It takes care of the boring, "
                "repetitive stuff for you."),
         ("zh", "今天想跟你聊一个特别实用的小技巧，学会了能帮你每天省下不少时间。")]


@pytest.mark.parametrize("transcriber", ["qwen3-asr-0.6b", "qwen3-asr-1.7b"])
def test_transcribe_keeps_each_language_of_a_recording_that_changes_language(installed_models, transcriber, tmp_path):
    # In one Passage tagged English, the 1.7B translated the Chinese into English or dropped it, and the 0.6B tagged
    # Chinese dropped the English (ADR 0016).
    from voxx.self_check import error_rate

    for needed in ("qwen3-tts-1.7b-customvoice", "qwen3-forcedaligner-0.6b", "qwen3-asr-0.6b", transcriber):
        if needed not in installed_models:
            pytest.skip(f"{needed} is not installed")
    pieces, rate = [], 24_000
    for number, (language, text) in enumerate(MIXED):
        out = tmp_path / f"out-{number}"
        [line] = narrate("qwen3-tts-1.7b-customvoice", {"language": language, "seed": 42,
                                                       "lines": [{"id": "said", "text": text}]}, out)
        with wave.open(str(out / line["audio"])) as audio:
            assert audio.getframerate() == rate
            pieces += [np.frombuffer(audio.readframes(audio.getnframes()), "<i2"), np.zeros(rate // 2, "<i2")]
    media = tmp_path / "mixed.wav"
    with wave.open(str(media), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(np.concatenate(pieces).tobytes())
    assert sum(len(p) for p in pieces) / rate <= 30, "the recording must be one Passage"

    code, result = real_voxx("transcribe", media, "--model", transcriber)

    assert code == 0, result
    data = result["data"]
    assert [p["language"] for p in data["passages"]] == [language for language, _ in MIXED], data["text"]
    for passage, (_, text) in zip(data["passages"], MIXED):
        assert error_rate(text, passage["text"]) <= 0.15, passage["text"]
    assert data["language"] == "zh"
