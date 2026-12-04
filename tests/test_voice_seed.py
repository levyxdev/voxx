"""The Voice Seed: a Line that names no seed, nor its Narration, is read with its Voice's own seed (ADR 0014)."""

import json

import pytest
from conftest import assert_error, line_audio
from test_clone import write_recording

UNSEEDED = {"language": "zh", "voice": "fake-alice",
            "lines": [{"id": "intro", "text": "这是一个新的发送流程。"}, {"id": "send", "text": "点一下发送就完成了。"}]}


def seeds(run):
    assert run.exit_code == 0, run.result
    return {line["id"]: line["seed"] for line in run.result["data"]["narration"]["lines"]}


def voice_seeds(installed, model="fake-tts"):
    run = installed("voices", "--model", model)
    assert run.exit_code == 0, run.result
    return {v["name"]: (v["voice_seed"], v["voice_seed_set"]) for v in run.result["data"]["voices"]}


def test_lines_without_a_seed_read_with_their_voices_seed_in_every_run(installed, write_narration, tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    path = write_narration(UNSEEDED)

    first_seeds = seeds(installed("narrate", path, "--out", first))
    second_seeds = seeds(installed("narrate", path, "--out", second))

    seed, was_set = voice_seeds(installed)["fake-alice"]
    assert not was_set
    assert first_seeds == second_seeds == {"intro": seed, "send": seed}
    assert line_audio(first, "intro").read_bytes() == line_audio(second, "intro").read_bytes()


def test_each_voice_reads_with_its_own_seed_and_a_given_seed_wins(installed, write_narration, tmp_path):
    narration = {**UNSEEDED, "lines": [UNSEEDED["lines"][0], {**UNSEEDED["lines"][1], "voice": "fake-bob"},
                                       {"id": "outro", "text": "就这么简单。", "seed": 7}]}

    read = seeds(installed("narrate", write_narration(narration), "--out", tmp_path / "out"))

    known = voice_seeds(installed)
    assert read == {"intro": known["fake-alice"][0], "send": known["fake-bob"][0], "outro": 7}
    assert known["fake-alice"][0] != known["fake-bob"][0]
    assert seeds(installed("narrate", write_narration({**UNSEEDED, "seed": 8}), "--out", tmp_path / "top")) == {
        "intro": 8, "send": 8}


def test_the_default_voice_reads_with_its_own_seed(installed, write_narration, tmp_path):
    assert installed("voice", "default", "fake-bob", "--language", "zh").exit_code == 0
    narration = {k: v for k, v in UNSEEDED.items() if k != "voice"}

    read = seeds(installed("narrate", write_narration(narration), "--out", tmp_path / "out"))

    assert read == {"intro": voice_seeds(installed)["fake-bob"][0], "send": voice_seeds(installed)["fake-bob"][0]}


def test_voice_seed_sets_the_seed_a_voice_reads_with_until_it_is_cleared(installed, write_narration, tmp_path):
    derived = voice_seeds(installed)["fake-alice"]

    run = installed("voice", "seed", "fake-alice", "42")
    assert run.result == {"ok": True, "data": {"voice": "fake-alice", "seed": 42, "set": True}}
    assert voice_seeds(installed)["fake-alice"] == (42, True)
    assert seeds(installed("narrate", write_narration(UNSEEDED), "--out", tmp_path / "set")) == {"intro": 42, "send": 42}

    run = installed("voice", "seed", "fake-alice", "--clear")
    assert run.result == {"ok": True, "data": {"voice": "fake-alice", "seed": derived[0], "set": False}}
    assert voice_seeds(installed)["fake-alice"] == derived


@pytest.mark.parametrize("args, exit_code, code", [
    (["nobody", "1"], 2, "unknown_voice"),
    (["fake-alice", "-1"], 2, "invalid_arguments"),
    (["fake-alice", str(2**31)], 2, "invalid_arguments"),
    (["fake-alice"], 2, "invalid_arguments"),
    (["fake-alice", "1", "--clear"], 2, "invalid_arguments"),
])
def test_voice_seed_needs_a_known_voice_and_either_a_seed_in_range_or_clear(installed, args, exit_code, code):
    assert_error(installed("voice", "seed", *args), exit_code, code)
    assert not (installed.home / "voice-seeds.json").exists()


def test_a_cloned_voice_takes_a_set_seed_and_replacing_its_recording_clears_it(installed, tmp_path):
    recording = write_recording(tmp_path / "me.wav")
    add = ("voice", "add", "me", "--ref", recording, "--ref-text", "这是我自己的声音。", "--model", "fake-clone")
    assert installed(*add).exit_code == 0
    assert installed("voice", "seed", "me", "42").exit_code == 0
    assert voice_seeds(installed, "fake-clone")["me"] == (42, True)

    run = installed(*add, "--overwrite")

    assert run.exit_code == 0, run.result
    assert [w["code"] for w in run.result["data"]["warnings"]] == ["voice_seed_cleared"]
    assert voice_seeds(installed, "fake-clone")["me"][1] is False


def test_a_voice_added_again_under_the_name_of_a_removed_one_does_not_take_its_seed(installed, tmp_path):
    recording = write_recording(tmp_path / "me.wav")
    add = ("voice", "add", "me", "--ref", recording, "--ref-text", "这是我自己的声音。", "--model", "fake-clone")
    assert installed(*add).exit_code == 0
    assert installed("voice", "seed", "me", "42").exit_code == 0
    for f in (installed.home / "voices" / "me").iterdir():
        f.unlink()
    (installed.home / "voices" / "me").rmdir()

    run = installed(*add)

    assert [w["code"] for w in run.result["data"]["warnings"]] == ["voice_seed_cleared"]
    assert voice_seeds(installed, "fake-clone")["me"][1] is False


def test_a_line_read_again_after_it_changed_reads_with_its_voice_seed(installed, write_narration, tmp_path):
    out = tmp_path / "out"
    assert seeds(installed("narrate", write_narration(UNSEEDED), "--out", out))
    seed = voice_seeds(installed)["fake-alice"][0]
    changed = {**UNSEEDED, "lines": [{**UNSEEDED["lines"][0], "text": "这是一个改过的发送流程。"}, UNSEEDED["lines"][1]]}

    read = seeds(installed("narrate", write_narration(changed), "--out", out, "--line", "intro"))

    assert read == {"intro": seed, "send": seed}


def test_a_line_read_again_unchanged_gets_a_new_seed(installed, write_narration, tmp_path):
    out = tmp_path / "out"
    path = write_narration(UNSEEDED)
    assert seeds(installed("narrate", path, "--out", out))
    seed = voice_seeds(installed)["fake-alice"][0]

    read = seeds(installed("narrate", path, "--out", out, "--line", "intro"))

    assert read["intro"] != seed and read["send"] == seed


def test_a_voice_seeds_file_voxx_did_not_write_is_an_error_that_says_how_to_recover(installed, write_narration,
                                                                                     tmp_path):
    (installed.home / "voice-seeds.json").write_text(json.dumps({"fake-alice": "7"}), encoding="utf-8")

    error = assert_error(installed("narrate", write_narration(UNSEEDED), "--out", tmp_path / "out"), 2,
                         "invalid_voice_seeds")
    assert error["details"]["path"] == str(installed.home / "voice-seeds.json")
    # A Narration that names every seed needs no Voice Seed.
    assert installed("narrate", write_narration({**UNSEEDED, "seed": 7}), "--out", tmp_path / "out").exit_code == 0


def test_voice_add_fails_on_a_voice_seeds_file_voxx_did_not_write_before_storing_the_voice(installed, tmp_path):
    (installed.home / "voice-seeds.json").write_text("[]", encoding="utf-8")
    recording = write_recording(tmp_path / "me.wav")

    assert_error(installed("voice", "add", "me", "--ref", recording, "--ref-text", "这是我自己的声音。",
                           "--model", "fake-clone"), 2, "invalid_voice_seeds")
    assert not (installed.home / "voices" / "me").exists()
