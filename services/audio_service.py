import math
import os
from typing import Dict, Iterable, List

import numpy as np
from moviepy.audio.AudioClip import AudioArrayClip
from moviepy.editor import VideoFileClip
from pedalboard.io import AudioFile

from services import sound_design

SAMPLE_RATE = sound_design.SAMPLE_RATE
CHANNELS = 2

_clip_cache: Dict[str, np.ndarray] = {}


def _clip(name: str) -> np.ndarray:
    """Load a trimmed event clip (built from assets/sounds on first use) as (samples, 2)."""
    if name not in _clip_cache:
        path = sound_design.build_event_files()[name]
        with AudioFile(path) as source:
            _clip_cache[name] = source.read(source.frames).T.astype(np.float32)
    return _clip_cache[name]


def _scaled(name: str, volume: float = 1.0, max_seconds: float = None) -> np.ndarray:
    sound = _clip(name) * volume
    if max_seconds is not None and len(sound) > int(max_seconds * SAMPLE_RATE):
        count = int(max_seconds * SAMPLE_RATE)
        sound = sound[:count].copy()
        fade = min(count, int(0.3 * SAMPLE_RATE))
        sound[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)[:, None]
    return sound


def _peak_offset(name: str) -> float:
    """Seconds from a clip's start to its loudest moment (used to land swooshes on the slide cut)."""
    return float(np.argmax(np.abs(_clip(name)).max(axis=1))) / SAMPLE_RATE


def _mix_event(track: np.ndarray, start_seconds: float, sound: np.ndarray) -> None:
    start = max(0, int(start_seconds * SAMPLE_RATE))
    end = min(len(track), start + len(sound))
    if end > start:
        track[start:end] += sound[:end - start]


def _create_soundtrack(question_count: int, total_duration: float, intro_seconds: float,
                        outro_seconds: float, answer_seconds: float) -> np.ndarray:
    track = np.zeros((int(math.ceil(total_duration * SAMPLE_RATE)), CHANNELS), dtype=np.float32)
    _mix_event(track, 0, _scaled("intro", max_seconds=intro_seconds))

    question_block = 10.0 + answer_seconds
    for question_index in range(question_count):
        question_start = intro_seconds + question_index * question_block
        # Peak of the whoosh lands exactly on the slide change, so it leads into the new question.
        _mix_event(track, question_start - _peak_offset("swish"), _scaled("swish"))
        # The ticking bed sits quietly under the thinking time; a louder tick leads into the reveal.
        _mix_event(track, question_start + 0.5, _scaled("think_10", max_seconds=7.5))
        _mix_event(track, question_start + 8.0, _scaled("final_ticks"))
        _mix_event(track, question_start + 10.0, _scaled("reveal"))

    outro_start = intro_seconds + question_count * question_block
    _mix_event(track, outro_start - _peak_offset("swish"), _scaled("swish"))
    _mix_event(track, outro_start, _scaled("outro", max_seconds=outro_seconds))
    np.clip(track, -0.92, 0.92, out=track)
    return track


def add_puzzle_audio(video_path: str, questions: Iterable[Dict[str, str]],
                     intro_seconds: float = 4.0, outro_seconds: float = 4.0,
                     answer_seconds: float = 2.5) -> str:
    """Add trimmed music and sound-effect clips (intro, ticking bed, whoosh, reveal chime, outro)."""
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


def _create_short_soundtrack(total_duration: float, think_seconds: float = 5.0) -> np.ndarray:
    track = np.zeros((int(math.ceil(total_duration * SAMPLE_RATE)), CHANNELS), dtype=np.float32)
    _mix_event(track, 0.4, _scaled("think_5", max_seconds=think_seconds - 1.9))
    _mix_event(track, think_seconds - 2.0, _scaled("final_ticks"))
    _mix_event(track, think_seconds, _scaled("reveal"))
    np.clip(track, -0.92, 0.92, out=track)
    return track


def add_puzzle_short_audio(video_path: str, think_seconds: float = 5.0) -> str:
    """Add the ticking bed and answer-reveal chime to a vertical Short."""
    temporary_path = f"{video_path}.with-audio.mp4"
    video = None
    audio = None
    video_with_audio = None
    try:
        video = VideoFileClip(video_path, audio=False)
        soundtrack = _create_short_soundtrack(video.duration, think_seconds)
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


def _create_timeline_soundtrack(timeline: List[Dict], total_duration: float) -> np.ndarray:
    """Mix cues for a video described by rounds: each has kind, start, think, and reveal seconds."""
    track = np.zeros((int(math.ceil(total_duration * SAMPLE_RATE)), CHANNELS), dtype=np.float32)
    swish_lead = _peak_offset("swish")
    for entry in timeline:
        start, kind = entry["start"], entry["kind"]
        if kind == "intro":
            _mix_event(track, start, _scaled("intro", max_seconds=entry["duration"]))
            continue
        # The whoosh peaks on the slide change, leading into each new round.
        _mix_event(track, start - swish_lead, _scaled("swish"))
        if kind == "outro":
            _mix_event(track, start, _scaled("outro", max_seconds=entry["duration"]))
        elif kind == "score":
            _mix_event(track, start, _scaled("celebrate"))
        else:
            think = entry["think"]
            if kind == "bonus":
                _mix_event(track, start, _scaled("bonus"))
            bed = "think_20" if think > 12 else "think_10"
            _mix_event(track, start + (1.5 if kind == "bonus" else 0.5),
                       _scaled(bed, max_seconds=think - (4.0 if kind == "bonus" else 2.5)))
            _mix_event(track, start + think - 2.0, _scaled("final_ticks"))
            _mix_event(track, start + think, _scaled("celebrate"))
    np.clip(track, -0.92, 0.92, out=track)
    return track


def add_timeline_audio(video_path: str, timeline: List[Dict]) -> str:
    """Add cues to a video from its round timeline (used by the word game episodes)."""
    temporary_path = f"{video_path}.with-audio.mp4"
    video = audio = video_with_audio = None
    try:
        video = VideoFileClip(video_path, audio=False)
        audio = AudioArrayClip(_create_timeline_soundtrack(timeline, video.duration), fps=SAMPLE_RATE)
        video_with_audio = video.set_audio(audio)
        video_with_audio.write_videofile(
            temporary_path, fps=video.fps or 24, codec="libx264", audio_codec="aac",
            audio_fps=SAMPLE_RATE, preset="medium", threads=2, logger=None,
            ffmpeg_params=["-pix_fmt", "yuv420p"],
        )
        os.replace(temporary_path, video_path)
        return video_path
    except Exception:
        if os.path.exists(temporary_path):
            os.remove(temporary_path)
        raise
    finally:
        for clip in (video_with_audio, audio, video):
            if clip is not None:
                clip.close()
