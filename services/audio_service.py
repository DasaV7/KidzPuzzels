import os
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from moviepy.audio.AudioClip import CompositeAudioClip
from moviepy.editor import AudioFileClip, VideoFileClip

SOUND_DIR = Path("assets/sounds/processed")
MUSIC_BED = SOUND_DIR / "game_show_music_bed_5min.mp3"
INTRO_CUE = SOUND_DIR / "game_show_intro.mp3"
OUTRO_CUE = SOUND_DIR / "game_show_outro.mp3"
BONUS_CUE = SOUND_DIR / "game_show_bonus_sting.mp3"
COUNTDOWN_CUE = SOUND_DIR / "tick_tock_countdown.mp3"
REVEAL_CUE = SOUND_DIR / "magic_chime_reveal.mp3"
MUSIC_BED_VOLUME = 0.30


def _add_cue(
    path: Path,
    start: float,
    video_duration: float,
    volume: float,
    sources: List[AudioFileClip],
    clips: List,
    max_duration: Optional[float] = None,
    source_offset: float = 0.0,
    fade_in: float = 0.08,
    fade_out: float = 0.3,
) -> None:
    if start < 0 or start >= video_duration:
        return
    if not path.is_file():
        raise FileNotFoundError(f"Required audio cue is missing: {path}")

    source = AudioFileClip(str(path))
    sources.append(source)
    available = min(source.duration - source_offset, video_duration - start)
    if max_duration is not None:
        available = min(available, max_duration)
    if available <= 0:
        return

    cue = source.subclip(source_offset, source_offset + available).volumex(volume)
    cue = cue.audio_fadein(min(fade_in, available / 3))
    cue = cue.audio_fadeout(min(fade_out, available / 2))
    clips.append(cue.set_start(start))


def _add_music_bed(
    start: float,
    end: float,
    sources: List[AudioFileClip],
    clips: List,
    volume: float = MUSIC_BED_VOLUME,
) -> None:
    if end <= start:
        return
    if not MUSIC_BED.is_file():
        raise FileNotFoundError(f"Required background music is missing: {MUSIC_BED}")

    source = AudioFileClip(str(MUSIC_BED))
    sources.append(source)
    duration = end - start
    if duration > source.duration:
        raise ValueError(
            f"The prepared game-show music bed is {source.duration / 60:.0f} minutes long; "
            f"this video needs {duration / 60:.1f} minutes of background music."
        )

    # Skip the opening phrase so the intro cue is not immediately repeated.
    source_start = min(8.0, max(0.0, source.duration - duration))
    bed = source.subclip(source_start, source_start + duration).volumex(volume)
    if duration > 4:
        bed = bed.audio_fadein(1.2).audio_fadeout(min(3.0, duration / 3))
    clips.append(bed.set_start(start))


def _mix_video_audio(video_path: str, build_cues) -> str:
    temporary_path = f"{video_path}.with-audio.mp4"
    video = None
    final_video = None
    final_audio = None
    sources: List[AudioFileClip] = []
    clips = []
    try:
        video = VideoFileClip(video_path, audio=False)
        build_cues(video.duration, sources, clips)
        final_audio = CompositeAudioClip(clips).set_duration(video.duration)
        final_video = video.set_audio(final_audio)
        final_video.write_videofile(
            temporary_path,
            fps=video.fps or 24,
            codec="libx264",
            audio_codec="aac",
            audio_fps=44100,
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
        if final_video is not None:
            final_video.close()
        if final_audio is not None:
            final_audio.close()
        for clip in clips:
            try:
                clip.close()
            except Exception:
                pass
        for source in sources:
            source.close()
        if video is not None:
            video.close()


def add_puzzle_audio(
    video_path: str,
    questions: Iterable[Dict[str, str]],
    intro_seconds: float = 4.0,
    outro_seconds: float = 4.0,
    answer_seconds: float = 2.5,
) -> str:
    """Mix the licensed music and event cues into a ten-question puzzle video."""
    question_count = len(list(questions))
    question_block = 10.0 + answer_seconds
    outro_start = intro_seconds + question_count * question_block

    def build_cues(duration: float, sources: List[AudioFileClip], clips: List) -> None:
        _add_cue(INTRO_CUE, 0, duration, 0.82, sources, clips, max_duration=intro_seconds)
        _add_music_bed(intro_seconds, min(outro_start, duration - outro_seconds),
                       sources, clips)
        _add_cue(OUTRO_CUE, outro_start, duration, 0.8, sources, clips,
                 max_duration=outro_seconds)

        for index in range(question_count):
            question_start = intro_seconds + index * question_block
            _add_cue(REVEAL_CUE, question_start, duration, 0.72, sources, clips,
                     max_duration=1.5, fade_out=0.45)
            _add_cue(COUNTDOWN_CUE, question_start + 6.5, duration, 0.78,
                     sources, clips, max_duration=3.5, source_offset=0.75,
                     fade_in=0.18, fade_out=0.45)
            _add_cue(REVEAL_CUE, question_start + 10.0, duration, 1.05,
                     sources, clips, max_duration=answer_seconds, fade_out=0.55)

    return _mix_video_audio(video_path, build_cues)


def add_puzzle_short_audio(video_path: str, think_seconds: float = 5.0) -> str:
    """Use the same licensed cues for the vertical puzzle Short."""

    def build_cues(duration: float, sources: List[AudioFileClip], clips: List) -> None:
        _add_cue(INTRO_CUE, 0, duration, 0.75, sources, clips, max_duration=1.25)
        _add_music_bed(1.25, min(think_seconds, duration), sources, clips,
                       volume=0.18)
        _add_cue(COUNTDOWN_CUE, max(1.25, think_seconds - 3.0), duration,
                 0.75, sources, clips, max_duration=3.0, source_offset=1.0,
                 fade_in=0.25, fade_out=0.25)
        _add_cue(REVEAL_CUE, think_seconds, duration, 1.0, sources, clips,
                 max_duration=1.5, fade_out=0.4)
        _add_cue(OUTRO_CUE, max(think_seconds + 1.0, duration - 1.5),
                 duration, 0.65, sources, clips, max_duration=1.5,
                 source_offset=1.0, fade_in=0.12, fade_out=0.4)

    return _mix_video_audio(video_path, build_cues)


def add_word_game_audio(
    video_path: str,
    round_events: Iterable[Dict],
    intro_seconds: float = 5.0,
    outro_seconds: float = 6.0,
) -> str:
    """Add the game-show soundtrack to a word-game video using absolute event times.

    Each round event may contain `clue_times` (seconds), `countdown_start`
    (start of its final five seconds), `answer_time`, and `is_bonus`. A bonus
    event may also contain `start` to place its musical sting at round entry.
    """
    events = list(round_events)

    def build_cues(duration: float, sources: List[AudioFileClip], clips: List) -> None:
        outro_start = max(0.0, duration - outro_seconds)
        _add_cue(INTRO_CUE, 0, duration, 0.82, sources, clips,
                 max_duration=intro_seconds)
        _add_music_bed(min(intro_seconds, duration), outro_start, sources, clips,
                       volume=0.25)
        _add_cue(OUTRO_CUE, outro_start, duration, 0.8, sources, clips,
                 max_duration=outro_seconds)

        for event in events:
            if event.get("is_bonus") and event.get("start") is not None:
                _add_cue(BONUS_CUE, float(event["start"]), duration, 0.8,
                         sources, clips, max_duration=4.0, fade_in=0.12,
                         fade_out=0.6)
            for clue_time in event.get("clue_times", []):
                _add_cue(REVEAL_CUE, float(clue_time), duration, 0.72,
                         sources, clips, max_duration=1.2, fade_out=0.4)
            if event.get("countdown_start") is not None:
                _add_cue(COUNTDOWN_CUE, float(event["countdown_start"]), duration,
                         0.82, sources, clips, max_duration=5.0,
                         fade_in=0.2, fade_out=0.5)
            answer_time = event.get("answer_time")
            if answer_time is not None:
                _add_cue(REVEAL_CUE, float(answer_time), duration, 1.05,
                         sources, clips, max_duration=1.8, fade_out=0.5)

    return _mix_video_audio(video_path, build_cues)
