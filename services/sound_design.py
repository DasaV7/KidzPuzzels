"""Trim the licensed tracks in assets/sounds into short event clips.

Each clip is cut from a real recording, then polished with Spotify's
``pedalboard`` (EQ, compression, reverb, limiting) and given natural fades, so
the result sounds like produced audio rather than raw synthesized tones.

Run ``python -m services.sound_design`` to (re)build ``assets/sounds/events``.
"""
import os
from typing import Dict

import numpy as np
from pedalboard import (Compressor, HighpassFilter, LowpassFilter, Limiter,
                        Pedalboard, PitchShift, Reverb)
from pedalboard.io import AudioFile

SAMPLE_RATE = 44100
SOUNDS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "sounds")
EVENTS_DIR = os.path.join(SOUNDS_DIR, "events")

GAME_SHOW = "Silent Partner - Game Show.mp3"
TICK_TOCK = "Jimmy Fontanez_Media Right Productions - Tick Tock.mp3"
MAGIC_CHIME = "YouTube Audio Library - Magic Chime.mp3"

EVENT_NAMES = ("intro", "outro", "think_10", "think_5", "think_20", "final_ticks", "reveal",
               "celebrate", "bonus", "swish")

# Where each source track comes from; keep in sync with assets/sounds/ATTRIBUTION.md.
TRACK_CREDITS = (
    "Game Show by Silent Partner (YouTube Audio Library)",
    "Tick Tock by Jimmy Fontanez / Media Right Productions (YouTube Audio Library)",
    "Magic Chime (YouTube Audio Library)",
)


def music_credits() -> str:
    return "Music: " + "; ".join(TRACK_CREDITS)


def _load(filename: str) -> np.ndarray:
    with AudioFile(os.path.join(SOUNDS_DIR, filename)).resampled_to(SAMPLE_RATE) as source:
        audio = source.read(source.frames)
    if audio.shape[0] == 1:
        audio = np.repeat(audio, 2, axis=0)
    return audio.astype(np.float32)


def _slice(audio: np.ndarray, start: float, duration: float) -> np.ndarray:
    begin = int(start * SAMPLE_RATE)
    return audio[:, begin:begin + int(duration * SAMPLE_RATE)].copy()


def _trim_leading_silence(audio: np.ndarray, threshold: float = 0.02, preroll: float = 0.005) -> np.ndarray:
    """Drop silence before the first real sound so the clip's start is its onset (keeps a tiny pre-roll)."""
    peak = float(np.abs(audio).max())
    loud = np.nonzero(np.abs(audio).max(axis=0) > threshold * peak)[0]
    first = max(0, int(loud[0]) - int(preroll * SAMPLE_RATE)) if len(loud) else 0
    return audio[:, first:].copy()


def _fade(audio: np.ndarray, fade_in: float = 0.0, fade_out: float = 0.0) -> np.ndarray:
    """Equal-power-style (cosine) fades avoid clicks and abrupt cuts."""
    audio = audio.copy()
    count = audio.shape[1]
    fade_in_count = min(count, int(fade_in * SAMPLE_RATE))
    fade_out_count = min(count, int(fade_out * SAMPLE_RATE))
    if fade_in_count:
        audio[:, :fade_in_count] *= np.sin(np.linspace(0, np.pi / 2, fade_in_count)) ** 2
    if fade_out_count:
        audio[:, -fade_out_count:] *= np.cos(np.linspace(0, np.pi / 2, fade_out_count)) ** 2
    return audio


def _normalize(audio: np.ndarray, target_rms: float) -> np.ndarray:
    rms = float(np.sqrt(np.mean(audio ** 2)))
    return audio * (target_rms / rms) if rms > 1e-6 else audio


def _master(audio: np.ndarray, *effects, gain: float = 1.0) -> np.ndarray:
    """Apply effects, restore the input loudness (reverb adds energy), then limit peaks."""
    target_rms = float(np.sqrt(np.mean(audio ** 2))) * gain
    processed = Pedalboard([HighpassFilter(30), *effects, Limiter(threshold_db=-3.0)])(
        audio, SAMPLE_RATE, reset=True)
    processed = _normalize(processed, target_rms)
    peak = float(np.abs(processed).max())
    return processed * (0.89 / peak) if peak > 0.89 else processed


def _last_audible_second(audio: np.ndarray) -> float:
    envelope = np.abs(audio).max(axis=0)
    loud = np.nonzero(envelope > 0.02)[0]
    return (loud[-1] + 1) / SAMPLE_RATE if len(loud) else audio.shape[1] / SAMPLE_RATE


def _swish() -> np.ndarray:
    """Soft filtered-noise whoosh for question transitions."""
    duration = 0.45
    count = int(duration * SAMPLE_RATE)
    noise = np.random.default_rng(7).normal(0.0, 1.0, (2, count)).astype(np.float32)
    # Sweep the brightness upward in short blocks so it reads as a natural whoosh.
    blocks = 12
    out = np.zeros_like(noise)
    size = count // blocks
    for index in range(blocks):
        cutoff = 400 + 4200 * (index / (blocks - 1)) ** 1.6
        chunk = noise[:, index * size:(index + 1) * size if index < blocks - 1 else count]
        out[:, index * size:index * size + chunk.shape[1]] = LowpassFilter(cutoff)(chunk, SAMPLE_RATE)
    out = _fade(out, fade_in=0.2, fade_out=0.22)
    out = _normalize(out, 0.06)
    return _master(out, HighpassFilter(250), Reverb(room_size=0.25, wet_level=0.2, dry_level=0.8))


def build_events() -> Dict[str, np.ndarray]:
    game_show = _load(GAME_SHOW)
    tick_tock = _load(TICK_TOCK)
    chime = _load(MAGIC_CHIME)

    ending = _last_audible_second(game_show)
    events: Dict[str, np.ndarray] = {}

    intro = _fade(_slice(game_show, 0.0, 4.0), fade_in=0.05, fade_out=0.9)
    events["intro"] = _master(_normalize(intro, 0.17), Compressor(threshold_db=-18, ratio=2.5))

    # The track's own ending gives the outro a natural musical button.
    outro = _fade(_slice(game_show, ending - 4.0, 4.0), fade_in=0.6, fade_out=0.15)
    events["outro"] = _master(_normalize(outro, 0.17), Compressor(threshold_db=-18, ratio=2.5))

    # Quiet bed under the thinking time: a steady section of the tick-tock track.
    for name, seconds, start in (("think_10", 10.0, 12.0), ("think_5", 5.0, 12.0), ("think_20", 20.0, 12.0)):
        bed = _fade(_slice(tick_tock, start, seconds), fade_in=0.4, fade_out=0.6)
        events[name] = _master(_normalize(bed, 0.07), LowpassFilter(9000),
                               Compressor(threshold_db=-22, ratio=3.0))

    # Slightly louder, drier slice for the last seconds before the answer.
    ticks = _fade(_slice(tick_tock, 12.0, 2.0), fade_in=0.05, fade_out=0.25)
    events["final_ticks"] = _master(_normalize(ticks, 0.12), Compressor(threshold_db=-20, ratio=3.0))

    # The source chime starts ~1.3s late, so trim to its first note: the clip start is the sound start.
    chime = _trim_leading_silence(chime)
    # Short enough to finish inside the answer slide instead of bleeding into the next question.
    sparkle = _normalize(_slice(chime, 0.0, 2.4), 0.05)
    octave = PitchShift(semitones=12)(sparkle, SAMPLE_RATE) * 0.35
    reveal = _fade(sparkle + octave, fade_in=0.004, fade_out=0.9)
    events["reveal"] = _master(reveal, Reverb(room_size=0.35, wet_level=0.18, dry_level=0.85),
                               gain=2.0)


    # Word-game cues: a two-note rising chime for solves, and an energetic music sting for the bonus round.
    base = _normalize(_slice(chime, 0.0, 3.2), 0.05)
    rise = np.zeros_like(base)
    shifted = PitchShift(semitones=7)(base, SAMPLE_RATE)
    delay = int(0.3 * SAMPLE_RATE)
    rise[:, delay:] = shifted[:, :-delay] * 0.8
    octave = PitchShift(semitones=12)(base, SAMPLE_RATE) * 0.3
    celebrate = _fade(base + rise + octave, fade_in=0.004, fade_out=1.0)
    events["celebrate"] = _master(celebrate, Reverb(room_size=0.4, wet_level=0.2, dry_level=0.85), gain=2.0)

    bonus = _fade(_slice(game_show, 54.0, 3.6), fade_in=0.08, fade_out=1.0)
    events["bonus"] = _master(_normalize(bonus, 0.17), Compressor(threshold_db=-18, ratio=2.5))
    events["swish"] = _swish()
    return events


def build_event_files(force: bool = False) -> Dict[str, str]:
    """Write the event clips as WAV files and return their paths."""
    os.makedirs(EVENTS_DIR, exist_ok=True)
    paths = {name: os.path.join(EVENTS_DIR, f"{name}.wav") for name in EVENT_NAMES}
    if not force and all(os.path.exists(path) for path in paths.values()):
        return paths
    for name, audio in build_events().items():
        with AudioFile(paths[name], "w", SAMPLE_RATE, 2) as output:
            output.write(audio)
    return paths


if __name__ == "__main__":
    for event, path in build_event_files(force=True).items():
        print(f"{event}: {path}")
