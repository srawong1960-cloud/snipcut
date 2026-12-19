"""Creator workflow presets for snipcut silence cutting and polish."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Preset:
    """Named cutting and export configuration preset."""

    id: str
    label: str
    summary: str
    noise_db: float
    min_silence: float
    pad_sec: float
    min_speech: float
    loudness_norm: bool
    aspect_ratio: str
    voice_polish: bool = False
    cut_mode: str = "remove"

    def to_dict(self) -> dict:
        return asdict(self)


PRESETS: dict[str, Preset] = {
    "youtube": Preset(
        id="youtube",
        label="YouTube Tight",
        summary="-30 dB | 0.38s | 16:9",
        noise_db=-30.0,
        min_silence=0.38,
        pad_sec=0.10,
        min_speech=0.15,
        loudness_norm=True,
        aspect_ratio="original",
        voice_polish=False,
        cut_mode="remove",
    ),
    "podcast": Preset(
        id="podcast",
        label="Podcast Natural",
        summary="-34 dB | 0.65s | Voice Polish",
        noise_db=-34.0,
        min_silence=0.65,
        pad_sec=0.18,
        min_speech=0.20,
        loudness_norm=True,
        aspect_ratio="original",
        voice_polish=True,
        cut_mode="remove",
    ),
    "shorts": Preset(
        id="shorts",
        label="Shorts 9:16",
        summary="-28 dB | 0.30s | 9:16 Blur",
        noise_db=-28.0,
        min_silence=0.30,
        pad_sec=0.08,
        min_speech=0.15,
        loudness_norm=True,
        aspect_ratio="9:16-blur",
        voice_polish=False,
        cut_mode="remove",
    ),
    "lecture": Preset(
        id="lecture",
        label="Lecture Clean",
        summary="-32 dB | 0.55s | Natural",
        noise_db=-32.0,
        min_silence=0.55,
        pad_sec=0.14,
        min_speech=0.18,
        loudness_norm=False,
        aspect_ratio="original",
        voice_polish=False,
        cut_mode="remove",
    ),
    "gaming": Preset(
        id="gaming",
        label="Gaming Highlights",
        summary="-26 dB | 0.28s | Punchy",
        noise_db=-26.0,
        min_silence=0.28,
        pad_sec=0.06,
        min_speech=0.12,
        loudness_norm=True,
        aspect_ratio="original",
        voice_polish=False,
        cut_mode="remove",
    ),
    "asmr": Preset(
        id="asmr",
        label="ASMR / Ambient",
        summary="-42 dB | 0.90s | Gentle",
        noise_db=-42.0,
        min_silence=0.90,
        pad_sec=0.25,
        min_speech=0.20,
        loudness_norm=False,
        aspect_ratio="original",
        voice_polish=False,
        cut_mode="remove",
    ),
}


def list_presets() -> list[dict]:
    """Return ordered list of preset dictionaries for UI/API consumption."""
    return [preset.to_dict() for preset in PRESETS.values()]


def get_preset(preset_id: str) -> Preset:
    """Return a preset by ID or raise ValueError if unknown."""
    key = str(preset_id or "").strip().lower()
    if key not in PRESETS:
        raise ValueError(
            f"Unknown preset {preset_id!r}. Available: {', '.join(PRESETS.keys())}"
        )
    return PRESETS[key]
