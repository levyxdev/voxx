"""Engine adapters. Worker-side only: an Engine may import heavy inference libraries."""

from pathlib import Path
from typing import NamedTuple, Protocol

import numpy as np

from voxx.models import fake_engine_enabled
from voxx.output import BUG_HINT, VoxxError


# A Line's Delivery Controls by field, with voxx's values, such as {"speed": "slow"}; a field the Line does not ask for
# is left out.
DeliveryControls = dict[str, str]


class Heard(NamedTuple):
    """What a Model heard in a recording: its words; the language, as the tag of the one heard when none was given, or
    None if it has no tag; and whether it stopped only because it reached its token budget, so it was likely
    repeating itself (ADR 0015)."""
    text: str
    language: str | None
    ran_away: bool = False


class Engine(Protocol):
    def load(self, path: Path, capability: str, *, extra_repos: dict[str, Path]) -> None:
        """Load the Model installed at path, to use it for capability; extra_repos is where each of its extra repos is
        installed, by repo name. Called once per Model per worker; never downloads (ADR 0003)."""
        ...

    def synthesize(self, text: str, *, model: str, voice: str, style: str | None, controls: DeliveryControls,
                   language: str, seed: int) -> tuple[np.ndarray, int]:
        """Read one whole Line in one pass, the same way every time for the same seed. language is a BCP 47 tag.
        style is None unless the Model reads_style, and controls is empty unless the Model reads_controls. Returns
        mono float32 samples in [-1, 1] and the native sample rate."""
        ...

    def clone(self, text: str, *, model: str, reference: Path, reference_text: str, style: str | None,
              controls: DeliveryControls, language: str, seed: int) -> tuple[np.ndarray, int]:
        """Read one whole Line in one pass in the voice of the Reference Recording, a WAV at reference whose words are
        reference_text; otherwise as synthesize does."""
        ...

    def design(self, text: str, *, model: str, description: str, language: str, seed: int) -> tuple[np.ndarray, int]:
        """Read text in one pass in a new voice that fits description, as synthesize reads a Line. Every seed may give
        another voice, so a Design Take is fixed by its audio, not by its description (ADR 0007)."""
        ...

    def transcribe(self, path: Path, *, model: str, language: str | None, max_tokens: int) -> Heard:
        """The words spoken in the WAV at path, in language, a BCP 47 tag; None means whatever language is heard.
        Decodes at most max_tokens tokens."""
        ...

    def languages(self, path: Path, *, model: str, stretches: list[tuple[float, float]]) -> list[str | None]:
        """The language heard in each stretch of the WAV at path, given as [start, end) seconds into it: as a BCP 47
        tag, or None where no speech is heard or its language has no tag."""
        ...

    def align(self, path: Path, *, model: str, text: str, language: str) -> list[tuple[str, float, float]]:
        """Each word of text, in order and without punctuation, with the seconds into the WAV at path where it starts
        and ends. Each Chinese character counts as a word. language is a BCP 47 tag. Raises if it cannot align text
        with the WAV."""
        ...


def load_engine(name) -> Engine:
    if name == "fake" and fake_engine_enabled():
        from voxx.engines.fake import FakeEngine
        return FakeEngine()
    if name == "mlx-audio":
        from voxx.engines.mlx_audio import MlxAudioEngine
        return MlxAudioEngine()
    raise VoxxError("unknown_engine", f"No Engine named {name!r}.", BUG_HINT, {"engine": name})
