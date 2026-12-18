import pytest

import voxx.models as voxx_models

# Each Model's capabilities, download size, license, and the date its license was checked.
REAL_MODELS = {
    "qwen3-tts-1.7b-customvoice": (["preset_voice"], 3_080_141_538, "Apache-2.0", "2026-10-30"),
    "qwen3-tts-1.7b-base": (["clone"], 3_104_158_788, "Apache-2.0", "2026-10-30"),
    "voxcpm2": (["clone", "design"], 3_226_617_581, "Apache-2.0", "2026-10-30"),
    "cohere-transcribe-2.0-nano": (["align"], 568_353_821, "Apache-2.0", "2026-12-18"),
    "qwen3-forcedaligner-0.6b": (["align"], 1_276_475_979, "Apache-2.0", "2026-10-30"),
    "qwen3-asr-0.6b": (["transcribe"], 1_010_773_761, "Apache-2.0", "2026-10-30"),
    "qwen3-asr-1.7b": (["transcribe"], 2_467_859_030, "Apache-2.0", "2026-11-17"),
    "ming-3.0-tts-0.5b": (["preset_voice", "clone", "design"], 1_617_181_518, "MIT", "2026-11-06"),
    "qwen3-tts-1.7b-voicedesign": (["design"], 3_080_140_867, "Apache-2.0", "2026-11-06"),
}


def by_id(run):
    return {m["id"]: m for m in run.result["data"]["models"]}


def test_models_lists_every_registered_model_with_its_license(voxx):
    run = voxx("models")

    assert run.exit_code == 0
    models = by_id(run)
    assert set(REAL_MODELS) | {"fake-tts", "fake-tts-small", "fake-asr", "fake-asr-large", "fake-aligner", "fake-clone", "fake-clone-alt", "fake-clone-extra"} == set(models)
    for id, (capabilities, size, license, verified) in REAL_MODELS.items():
        model = models[id]
        assert model["capabilities"] == capabilities
        assert model["size_bytes"] == size
        assert model["installed"] is False
        assert model["weights_license"]["id"] == model["code_license"]["id"] == license
        assert model["weights_license"]["url"].startswith("https://huggingface.co/")
        assert model["code_license"]["url"].startswith("https://github.com/")
        assert model["verified"] == verified
    # Each Model reads the languages it supports upstream.
    assert models["qwen3-tts-1.7b-customvoice"]["languages"] == ["zh", "en", "ja", "ko", "fr", "de", "it", "pt", "ru", "es"]
    # Qwen3-ASR transcribes every language Qwen3-TTS reads, so each of their Lines is checked.
    assert set(models["qwen3-tts-1.7b-customvoice"]["languages"]) <= set(models["qwen3-asr-0.6b"]["languages"])
    assert models["qwen3-tts-1.7b-customvoice"]["sample_rate"] == 24_000
    assert models["voxcpm2"]["sample_rate"] == 48_000
    assert models["ming-3.0-tts-0.5b"]["languages"] == ["zh", "en", "ja", "ko", "de", "fr", "es"]
    # VoxCPM2's model card lists 30 languages, spelled as its own metadata spells them (tl, not fil).
    assert models["voxcpm2"]["languages"] == ["zh", "en", "ar", "my", "da", "nl", "fi", "fr", "de", "el", "he", "hi", "id",
                                              "it", "ja", "km", "ko", "lo", "ms", "no", "pl", "pt", "ru", "es", "sw", "sv",
                                              "tl", "th", "tr", "vi"]
    # The aligner's 11 languages but Japanese and Korean, whose word splitters mlx-audio would need extra packages for.
    assert models["qwen3-forcedaligner-0.6b"]["languages"] == ["zh", "yue", "en", "de", "es", "fr", "it", "pt", "ru"]
    # On audition: Cohere Transcribe 2's languages that Qwen3-ForcedAligner aligns too, so it lacks Cantonese and Russian.
    assert models["cohere-transcribe-2.0-nano"]["languages"] == ["zh", "en", "de", "es", "fr", "it", "pt"]
    assert (models["cohere-transcribe-2.0-nano"]["repo"], models["cohere-transcribe-2.0-nano"]["revision"]) == (
        "mlx-community/cohere-transcribe-2.0-nano-8bit", "a672c2ff33b580749bd81473b4526a1a0b021e9f")
    assert models["ming-3.0-tts-0.5b"]["sample_rate"] == 44_100
    assert models["ming-3.0-tts-0.5b"]["repo"] == "mlx-community/Ming-3.0-tts-0.5B-8bit"
    assert models["ming-3.0-tts-0.5b"]["revision"] == "d0d1da6f627e4b3f20cc2db6ba4aee86d45343ad"
    voice_design = models["qwen3-tts-1.7b-voicedesign"]
    assert voice_design["languages"] == ["zh", "en", "ja", "ko", "fr", "de", "it", "pt", "ru", "es"]
    assert voice_design["sample_rate"] == 24_000
    assert (voice_design["repo"], voice_design["revision"]) == ("mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit",
                                                                "f90d617701d9f7f4ca499291e0b57f2b3c2fd2ee")
    assert "extra_repos" not in voice_design


def test_the_fake_model_is_listed_only_for_tests(voxx):
    run = voxx("models", env={"VOXX_TEST_FAKE_ENGINE": "0"})

    assert "fake-tts" not in by_id(run)


def test_models_can_be_filtered_by_capability(voxx):
    run = voxx("models", "--capability", "clone")

    assert set(by_id(run)) == {"qwen3-tts-1.7b-base", "voxcpm2", "ming-3.0-tts-0.5b", "fake-clone", "fake-clone-alt", "fake-clone-extra"}


def test_voxcpm2_ming_and_qwen3_voicedesign_design_voices(voxx):
    run = voxx("models", "--capability", "design")

    assert set(by_id(run)) == {"voxcpm2", "ming-3.0-tts-0.5b", "qwen3-tts-1.7b-voicedesign", "fake-clone"}


def test_an_unknown_capability_is_an_argument_error(voxx):
    run = voxx("models", "--capability", "sing")

    assert run.exit_code == 2
    assert run.result["error"]["code"] == "invalid_arguments"


def test_models_can_be_filtered_by_install_state(installed):
    assert set(by_id(installed("models", "--installed"))) == {"fake-tts", "fake-tts-small", "fake-asr", "fake-asr-large", "fake-aligner", "fake-clone", "fake-clone-alt", "fake-clone-extra"}
    assert set(by_id(installed("models", "--not-installed"))) == set(REAL_MODELS)
    assert by_id(installed("models"))["fake-tts"]["installed"] is True


def test_installed_and_not_installed_together_are_an_argument_error(voxx):
    assert voxx("models", "--installed", "--not-installed").exit_code == 2


@pytest.mark.parametrize(("installed", "language", "aligner"), [
    # Installed, the Model on audition times the languages it aligns, and Qwen3-ForcedAligner the rest.
    ({"cohere-transcribe-2.0-nano", "qwen3-forcedaligner-0.6b"}, "zh", "cohere-transcribe-2.0-nano"),
    ({"cohere-transcribe-2.0-nano", "qwen3-forcedaligner-0.6b"}, "en", "cohere-transcribe-2.0-nano"),
    ({"cohere-transcribe-2.0-nano", "qwen3-forcedaligner-0.6b"}, "yue", "qwen3-forcedaligner-0.6b"),
    ({"cohere-transcribe-2.0-nano", "qwen3-forcedaligner-0.6b"}, "ru", "qwen3-forcedaligner-0.6b"),
    # An installed aligner comes before one that is not.
    ({"qwen3-forcedaligner-0.6b"}, "zh", "qwen3-forcedaligner-0.6b"),
    ({"cohere-transcribe-2.0-nano"}, "yue", "qwen3-forcedaligner-0.6b"),
    # With none installed, the first that aligns the language is the one to ask the user to install.
    (set(), "zh", "cohere-transcribe-2.0-nano"),
    (set(), "ru", "qwen3-forcedaligner-0.6b"),
])
def test_a_line_is_aligned_by_the_first_installed_aligner_that_reads_its_language(monkeypatch, installed, language,
                                                                                  aligner):
    monkeypatch.setattr(voxx_models, "is_installed", lambda m: m.id in installed)

    chosen = voxx_models.aligner_for(voxx_models.find_model("voxcpm2"), language)
    assert chosen is not None and chosen.id == aligner


def test_no_aligner_for_a_language_none_aligns():
    assert voxx_models.aligner_for(voxx_models.find_model("voxcpm2"), "ja") is None
