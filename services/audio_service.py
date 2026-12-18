import math
import os
from typing import Dict, Iterable, List, Tuple

import numpy as np
from moviepy.audio.AudioClip import AudioArrayClip
from moviepy.editor import VideoFileClip

SAMPLE_RATE = 22050
CHANNELS = 2


def _tone(frequency: float, duration: float, volume: float = 0.12) -> np.ndarray:
    sample_count = max(1, int(SAMPLE_RATE * duration))
    times = np.arange(sample_count, dtype=np.float32) / SAMPLE_RATE
    phase = 2 * math.pi * frequency * times
    # A soft, original synthesized chime tone with a short pluck envelope.
    wave = np.sin(phase) + 0.22 * np.sin(phase * 2.01) + 0.08 * np.sin(phase * 3.02)
    attack = np.minimum(1.0, times / 0.012)
    release = np.minimum(1.0, np.maximum(0.0, (duration - times) / 0.045))
    envelope = np.exp(-times * 2.3) * attack * release
    mono = (wave * envelope * volume).astype(np.float32)
    return np.column_stack((mono, mono))


def _phrase(duration: float, notes: List[Tuple[float, float]], volume: float = 0.12) -> np.ndarray:
    sample_count = max(1, int(SAMPLE_RATE * duration))
    phrase = np.zeros((sample_count, CHANNELS), dtype=np.float32)
    cursor = 0.0
    note_index = 0
    while cursor < duration:
        frequency, note_duration = notes[note_index % len(notes)]
        note_duration = min(note_duration, duration - cursor)
        sound = _tone(frequency, note_duration, volume)
        start = int(cursor * SAMPLE_RATE)
        end = min(sample_count, start + len(sound))
        phrase[start:end] += sound[:end - start]
        cursor += note_duration
        note_index += 1
    return phrase


def _chime(notes: Tuple[float, ...], note_duration: float = 0.16, volume: float = 0.17) -> np.ndarray:
    duration = note_duration * len(notes)
    sound = np.zeros((int(SAMPLE_RATE * duration), CHANNELS), dtype=np.float32)
    for index, frequency in enumerate(notes):
        tone = _tone(frequency, note_duration * 1.5, volume)
        start = int(index * note_duration * SAMPLE_RATE)
        end = min(len(sound), start + len(tone))
        sound[start:end] += tone[:end - start]
    return sound


def _transition_swish(duration: float = 0.32, volume: float = 0.09) -> np.ndarray:
    count = int(SAMPLE_RATE * duration)
    times = np.arange(count, dtype=np.float32) / SAMPLE_RATE
    progress = times / duration
    rng = np.random.default_rng(20261218)
    noise = rng.normal(0.0, 1.0, count).astype(np.float32)
    sweep = np.sin(2 * math.pi * (180 * times + 520 * times * progress))
    envelope = np.sin(np.pi * progress) ** 2
    mono = (noise * 0.25 + sweep * 0.75) * envelope * volume
    return np.column_stack((mono, mono)).astype(np.float32)


def _mix_event(track: np.ndarray, start_seconds: float, sound: np.ndarray) -> None:
    start = max(0, int(start_seconds * SAMPLE_RATE))
    end = min(len(track), start + len(sound))
    if end > start:
        track[start:end] += sound[:end - start]


def _create_soundtrack(question_count: int, total_duration: float, intro_seconds: float,
                        outro_seconds: float, answer_seconds: float) -> np.ndarray:
    track = np.zeros((int(math.ceil(total_duration * SAMPLE_RATE)), CHANNELS), dtype=np.float32)
    intro_notes = [(523.25, 0.28), (659.25, 0.28), (783.99, 0.38), (659.25, 0.28),
                   (698.46, 0.28), (783.99, 0.28), (1046.5, 0.52), (783.99, 0.32)]
    outro_notes = [(659.25, 0.28), (783.99, 0.28), (1046.5, 0.38), (783.99, 0.28),
                   (880.0, 0.28), (1046.5, 0.28), (1318.51, 0.58), (1046.5, 0.38)]
    _mix_event(track, 0, _phrase(intro_seconds, intro_notes, volume=0.105))

    question_block = 10.0 + answer_seconds
    question_chime = _chime((659.25, 783.99), note_duration=0.13, volume=0.12)
    tick = _tone(880.0, 0.075, volume=0.075)
    reveal_chime = _chime((659.25, 783.99, 1046.5), note_duration=0.18, volume=0.16)
    swish = _transition_swish()

    for question_index in range(question_count):
        question_start = intro_seconds + question_index * question_block
        if question_index:
            _mix_event(track, question_start, swish)
            _mix_event(track, question_start + 0.18, question_chime)
        else:
            _mix_event(track, question_start + 0.08, question_chime)
        for second in range(1, 10):
            _mix_event(track, question_start + second, tick)
        _mix_event(track, question_start + 10.0, reveal_chime)

    outro_start = intro_seconds + question_count * question_block
    _mix_event(track, outro_start, _phrase(outro_seconds, outro_notes, volume=0.105))
    np.clip(track, -0.92, 0.92, out=track)
    return track


def add_puzzle_audio(video_path: str, questions: Iterable[Dict[str, str]],
                     intro_seconds: float = 4.0, outro_seconds: float = 4.0,
                     answer_seconds: float = 2.5) -> str:
    """Add original synthesized music and cues, with no external audio assets or samples."""
    question_count = len(list(questions))
    temporary_path = f"{video_path}.with-audio.mp4"
    video = None
    audio = None
    video_with_audio = None
    try:
        video = VideoFileClip(video_path, audio=False)
        soundtrack = _create_soundtrack(
            question_count,
            video.duration,
            intro_seconds,
            outro_seconds,
            answer_seconds,
        )
        audio = AudioArrayClip(soundtrack, fps=SAMPLE_RATE)
        video_with_audio = video.set_audio(audio)
        video_with_audio.write_videofile(
            temporary_path,
            fps=video.fps or 24,
            codec="libx264",
            audio_codec="aac",
            audio_fps=SAMPLE_RATE,
            preset="medium",
            threads=2,
            logger=None,
            ffmpeg_params=["-pix_fmt", "yuv420p"],
        )
        os.replace(temporary_path, video_path)
        return video_path
    except Exception:
        if os.path.exists(temporary_path):
            os.remove(temporary_path)
        raise
    finally:
        if video_with_audio is not None:
            video_with_audio.close()
        if audio is not None:
            audio.close()
        if video is not None:
            video.close()
