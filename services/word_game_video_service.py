import math
import os
import random
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw
from moviepy.editor import ImageClip, VideoClip, concatenate_videoclips

from services.puzzle_video_service import (
    CARD_COLORS, CARD_OUTLINES, FPS, INK, PALETTE, WIDTH,
    _background, _center_text, _create_end_screen_clip, _draw_countdown_bar, _draw_star, _font, _wrap_text,
)

RIDDLE_COUNT, SCRAMBLE_COUNT = 5, 3
CLUE_KEYS = ("Clue1", "Clue2", "Clue3")
# Points a viewer earns by solving after clue 1/2/3; scrambles are worth a flat 3 and the bonus is double.
RIDDLE_POINTS, SCRAMBLE_POINTS, BONUS_POINTS = (3, 2, 1), 3, (6, 4, 2)
MAX_SCORE = RIDDLE_COUNT * RIDDLE_POINTS[0] + SCRAMBLE_COUNT * SCRAMBLE_POINTS + BONUS_POINTS[0]

# kind -> (thinking seconds, reveal seconds, seconds at which clue 1/2/3 appear)
ROUND_TIMING = {
    "riddle": (15.0, 5.0, (0.0, 5.0, 10.0)),
    "scramble": (12.0, 5.0, (0.0,)),
    "bonus": (21.0, 6.0, (0.0, 7.0, 14.0)),
}
INTRO_SECONDS, SCORE_SECONDS = 6.0, 6.0
CARD_TOP, CARD_HEIGHT, CARD_GAP = 300, 90, 17
CARD_LEFT, CARD_RIGHT = 150, 1130
ROUND_LABELS = {"riddle": ("Riddle", RIDDLE_COUNT), "scramble": ("Scramble", SCRAMBLE_COUNT), "bonus": ("BONUS", 1)}
ROUND_TITLES = {"riddle": "Guess the word!", "scramble": "Unscramble the letters!", "bonus": "Bonus: clues + scramble!"}


def _has(row: Dict[str, str], *keys: str) -> bool:
    return all(str(row.get(key, "")).strip() for key in keys)


def is_riddle_row(row: Dict[str, str]) -> bool:
    return _has(row, "Word", "Category", "Difficulty", *CLUE_KEYS, "FunFact")


def is_scramble_row(row: Dict[str, str]) -> bool:
    return _has(row, "Word", "Category", "Difficulty", "ScrambledWord", "FunFact")


def is_bonus_row(row: Dict[str, str]) -> bool:
    return is_riddle_row(row) and is_scramble_row(row)


def pick_episode(rows: Iterable[Dict[str, str]], rng: Optional[random.Random] = None) -> List[Dict]:
    """Choose 5 riddles, 3 scrambles, and 1 bonus with distinct words; the bonus is played last."""
    rng = rng or random
    pool = list(rows)
    used = set()

    def take(count: int, eligible) -> List[Dict[str, str]]:
        candidates = [row for row in pool if eligible(row) and row["Word"].casefold() not in used]
        # Words are unique within an episode, even if the sheet repeats a word.
        unique = list({row["Word"].casefold(): row for row in candidates}.values())
        if len(unique) < count:
            return []
        chosen = rng.sample(unique, count)
        used.update(row["Word"].casefold() for row in chosen)
        return chosen

    bonus = take(1, is_bonus_row)
    riddles = take(RIDDLE_COUNT, is_riddle_row)
    scrambles = take(SCRAMBLE_COUNT, is_scramble_row)
    if not (bonus and riddles and scrambles):
        raise ValueError(
            f"Need at least {RIDDLE_COUNT} riddle rows (Word, Clue1-3, FunFact), {SCRAMBLE_COUNT} scramble rows "
            "(Word, ScrambledWord, FunFact), and 1 row with both for the bonus round, all with distinct words."
        )
    return ([{"kind": "riddle", "row": row} for row in riddles]
            + [{"kind": "scramble", "row": row} for row in scrambles]
            + [{"kind": "bonus", "row": bonus[0]}])


def _difficulty_label(value: str) -> str:
    value = value.strip()
    return f"Level {value}" if value.isdigit() else value.title()


def _draw_letter_boxes(draw, word: str, scrambled: bool, reveal: bool) -> None:
    letters = list(word.strip().upper())
    count = len(letters)
    gap = 10
    box = min(78, (1100 - gap * (count - 1)) // max(count, 1))
    total = count * box + (count - 1) * gap
    left, top = (WIDTH - total) // 2, 174
    letter_font = _font(max(24, int(box * 0.62)))
    for index, letter in enumerate(letters):
        if letter == " ":
            continue
        x = left + index * (box + gap)
        if reveal:
            fill, outline, ink = "#7BE495", "#168A45", "#104D2B"
        elif scrambled:
            fill, outline, ink = "#FFF3E0", "#FF9F1C", "#7A3E00"
        else:
            fill, outline, ink = "white", "#845EC2", None
        draw.rounded_rectangle((x, top, x + box, top + box), radius=14, fill=fill, outline=outline, width=4)
        if ink:
            bbox = draw.textbbox((0, 0), letter, font=letter_font)
            draw.text((x + (box - (bbox[2] - bbox[0])) // 2 - bbox[0],
                       top + (box - (bbox[3] - bbox[1])) // 2 - bbox[1]),
                      letter, font=letter_font, fill=ink)


def _draw_points_pill(draw, y: int, points: int, active: bool) -> None:
    left = CARD_RIGHT - 150
    draw.rounded_rectangle((left, y + 20, CARD_RIGHT - 22, y + CARD_HEIGHT - 20), radius=22,
                           fill="#FFD93D" if active else "#E3E3E8", outline="white", width=2)
    label = f"{points} pts"
    font = _font(28)
    bbox = draw.textbbox((0, 0), label, font=font)
    draw.text((left + (128 - (bbox[2] - bbox[0])) // 2 - bbox[0], y + (CARD_HEIGHT - (bbox[3] - bbox[1])) // 2 - bbox[1]),
              label, font=font, fill="#5B3A00" if active else "#A3A3AE")


def _draw_clue_cards(draw, row: Dict[str, str], clues_shown: int, points: Tuple[int, ...]) -> None:
    for index, key in enumerate(CLUE_KEYS):
        y = CARD_TOP + index * (CARD_HEIGHT + CARD_GAP)
        visible = index < clues_shown
        draw.rounded_rectangle((CARD_LEFT, y, CARD_RIGHT, y + CARD_HEIGHT), radius=27,
                               fill=CARD_COLORS[index] if visible else "#F1F1F4",
                               outline=CARD_OUTLINES[index] if visible else "#C9C9D1", width=4)
        draw.ellipse((CARD_LEFT + 17, y + 9, CARD_LEFT + 89, y + 81),
                     fill=CARD_OUTLINES[index] if visible else "#C9C9D1", outline="white", width=3)
        number_font = _font(34)
        number_box = draw.textbbox((0, 0), str(index + 1), font=number_font)
        draw.text((CARD_LEFT + 53 - (number_box[2] - number_box[0]) // 2 - number_box[0], y + 24),
                  str(index + 1), font=number_font, fill="white")
        text = row[key].strip() if visible else "?"
        clue_font = _font(40)
        while draw.textbbox((0, 0), text, font=clue_font)[2] > CARD_RIGHT - CARD_LEFT - 300 and clue_font.size > 24:
            clue_font = _font(clue_font.size - 2)
        text_box = draw.textbbox((0, 0), text, font=clue_font)
        draw.text((CARD_LEFT + 123, y + (CARD_HEIGHT - (text_box[3] - text_box[1])) // 2 - text_box[1]),
                  text, font=clue_font, fill=INK if visible else "#A3A3AE")
        _draw_points_pill(draw, y, points[index], visible and index == clues_shown - 1)


def _draw_text_card(draw, title: str, body: str, fill: str, outline: str) -> None:
    draw.rounded_rectangle((CARD_LEFT, CARD_TOP, CARD_RIGHT, 612), radius=34, fill=fill, outline=outline, width=5)
    _center_text(draw, title, CARD_TOP + 18, _font(38), fill="#5B3A91")
    body_font = _font(38, bold=False)
    lines = _wrap_text(draw, body, body_font, CARD_RIGHT - CARD_LEFT - 120)
    while len(lines) > 4 and body_font.size > 26:
        body_font = _font(body_font.size - 2, bold=False)
        lines = _wrap_text(draw, body, body_font, CARD_RIGHT - CARD_LEFT - 120)
    line_height = body_font.size + 12
    top = CARD_TOP + 90 + max(0, (4 - len(lines)) * line_height // 2)
    for index, line in enumerate(lines[:4]):
        _center_text(draw, line, top + index * line_height, body_font, fill=INK)


def _round_slide(row: Dict[str, str], kind: str, number: int, background: Image.Image, output_path: str,
                 clues_shown: int = 0, reveal: bool = False) -> str:
    image = Image.alpha_composite(background.convert("RGBA"), Image.new("RGBA", background.size, (25, 30, 65, 38)))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((32, 24, 1248, 674), radius=42, fill=(255, 255, 255, 240), outline="#845EC2", width=7)
    draw.rounded_rectangle((58, 48, 1222, 272), radius=34, fill="#FFE66D", outline="#FF9F1C", width=5)

    draw.rounded_rectangle((83, 67, 335, 116), radius=22, fill="#845EC2", outline="white", width=2)
    draw.text((104, 75), row["Category"].strip()[:22], font=_font(27), fill="white",
              stroke_width=1, stroke_fill="#5B3A91")
    draw.rounded_rectangle((360, 67, 560, 116), radius=22, fill="#4D96FF", outline="white", width=2)
    draw.text((381, 75), _difficulty_label(row["Difficulty"])[:12], font=_font(27), fill="white",
              stroke_width=1, stroke_fill="#2A5DB0")
    label, total = ROUND_LABELS[kind]
    tag = label if kind == "bonus" else f"{label} {number}/{total}"
    draw.rounded_rectangle((960, 65, 1195, 116), radius=22, fill="#FF6B6B" if kind != "bonus" else "#845EC2",
                           outline="white", width=2)
    tag_box = draw.textbbox((0, 0), tag, font=_font(26))
    draw.text((1077 - (tag_box[2] - tag_box[0]) // 2, 74), tag, font=_font(26), fill="white",
              stroke_width=1, stroke_fill="#C43D52")
    _center_text(draw, "Fun fact time!" if reveal else ROUND_TITLES[kind], 120, _font(32), fill="#30205D")

    scrambled = kind in ("scramble", "bonus")
    shown_word = row["Word"] if reveal or not scrambled else row["ScrambledWord"]
    _draw_letter_boxes(draw, shown_word, scrambled and not reveal, reveal)

    if reveal:
        _draw_text_card(draw, "Did you know?", row["FunFact"].strip(), "#FFF8D6", "#FF9F1C")
        footer = f"Brilliant! The word is {row['Word'].strip().upper()}!"
        draw.rounded_rectangle((250, 626, 1030, 662), radius=18, fill="#FF8FAB", outline="#E84372", width=2)
        _center_text(draw, footer, 630, _font(25), fill="#4A1230")
    elif kind == "scramble":
        _draw_text_card(draw, f"Hint: {row['Category'].strip()}",
                        "Rearrange the letters to find the word. Worth 3 points!", "#F0E3FF", "#845EC2")
        _center_text(draw, "Can you unscramble it?", 641, _font(26), fill="#5B3A91")
    else:
        _draw_clue_cards(draw, row, clues_shown, BONUS_POINTS if kind == "bonus" else RIDDLE_POINTS)
        _center_text(draw, "Fewer clues = more points!", 641, _font(26), fill="#5B3A91")
    _draw_star(draw, 74, 236, 13, "#FF6B6B")
    _draw_star(draw, 1205, 236, 13, "#4D96FF")
    image.convert("RGB").save(output_path, quality=95)
    return output_path


def _info_slide(title: str, lines: List[str], background: Image.Image, output_path: str) -> str:
    """Rules and score-card slides share the quiz card style."""
    image = Image.alpha_composite(background.convert("RGBA"), Image.new("RGBA", background.size, (30, 45, 80, 60)))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((60, 50, 1220, 670), radius=54, fill="#FFE66D", outline="#FF6B6B", width=9)
    draw.rounded_rectangle((90, 80, 1190, 640), radius=44, fill=(255, 255, 255, 243), outline="white", width=4)
    _center_text(draw, title, 110, _font(70), fill="#845EC2")
    for index, line in enumerate(lines):
        _center_text(draw, line, 235 + index * 85, _font(40, bold=index == 0), fill=INK)
    image.convert("RGB").save(output_path, quality=95)
    return output_path


def _clue_countdown_clip(image_paths: List[str], clue_times: Tuple[float, ...], duration: float):
    """Show each clue state at its time while the shared timer bar runs."""
    frames = [Image.open(path).convert("RGB") for path in image_paths]

    def make_frame(t):
        state = max(index for index, start in enumerate(clue_times) if t >= start)
        frame = frames[state].copy()
        _draw_countdown_bar(ImageDraw.Draw(frame), t, duration)
        return np.array(frame)

    return VideoClip(make_frame=make_frame, duration=duration).set_fps(FPS).fadein(0.45).fadeout(0.35)


def _reveal_clip(image_path: str, duration: float):
    """Twinkling stars drift across the revealed word."""
    base = Image.open(image_path).convert("RGB")

    def make_frame(t):
        frame = base.copy()
        draw = ImageDraw.Draw(frame)
        for index in range(6):
            x = (120, 230, 340, 940, 1050, 1160)[index] + math.sin(t * 3 + index) * 12
            y = 150 + math.cos(t * 4 + index * 1.7) * 14
            _draw_star(draw, x, y, 10 + 4 * (math.sin(t * 8 + index) + 1) / 2,
                       PALETTE[index % len(PALETTE)], rotation=t * 2 + index)
        return np.array(frame)

    return VideoClip(make_frame=make_frame, duration=duration).set_fps(FPS).fadein(0.25).fadeout(0.2)


def create_word_game_video(rounds: List[Dict], output_path: str = "generated/kids_word_game.mp4",
                           outro_seconds: float = 8.0) -> Tuple[str, Dict]:
    """Render a word game episode from pick_episode() rounds.

    Returns the path and metadata whose "timeline" feeds audio_service.add_timeline_audio.
    """
    if [r["kind"] for r in rounds].count("bonus") != 1 or len(rounds) != RIDDLE_COUNT + SCRAMBLE_COUNT + 1:
        raise ValueError("A word game episode needs 5 riddles, 3 scrambles, and 1 bonus round.")
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    os.makedirs("generated/word_slides", exist_ok=True)
    background_paths = sorted({
        str(path)
        for directory in (Path("assets"), Path("assets/backgrounds"))
        if directory.is_dir()
        for path in directory.iterdir()
        if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}
    })
    clips, timeline, cursor = [], [], 0.0

    def add(clip, **entry):
        nonlocal cursor
        clips.append(clip)
        timeline.append({"start": cursor, **entry})
        cursor += clip.duration

    try:
        rules = _info_slide("Word Wizards!", [
            "5 Riddles  |  3 Scrambles  |  1 Bonus",
            "Solve after clue 1 = 3 pts, clue 2 = 2 pts, clue 3 = 1 pt",
            "Scrambles are 3 pts. The Bonus is worth double!",
            "Keep your own score!",
        ], _background(0, background_paths), "generated/word_slides/rules.png")
        add(ImageClip(rules).set_duration(INTRO_SECONDS).fadein(0.5).fadeout(0.35),
            kind="intro", duration=INTRO_SECONDS)

        counters = {"riddle": 0, "scramble": 0, "bonus": 0}
        for index, round_info in enumerate(rounds, start=1):
            kind, row = round_info["kind"], round_info["row"]
            counters[kind] += 1
            think, reveal_seconds, clue_times = ROUND_TIMING[kind]
            background = _background(index, background_paths)
            prefix = f"generated/word_slides/round_{index:02d}"
            states = len(clue_times) if kind != "scramble" else 1
            question_paths = [
                _round_slide(row, kind, counters[kind], background, f"{prefix}_q{shown}.png", clues_shown=shown)
                for shown in range(1, states + 1)
            ]
            answer_path = _round_slide(row, kind, counters[kind], background, f"{prefix}_answer.png", reveal=True)
            add(_clue_countdown_clip(question_paths, clue_times, think), kind=kind, think=think)
            clips.append(_reveal_clip(answer_path, reveal_seconds))
            cursor += reveal_seconds

        score = _info_slide("Add up your points!", [
            f"Highest possible score: {MAX_SCORE}",
            f"{MAX_SCORE - 6}-{MAX_SCORE}: Word Wizard!",
            f"{MAX_SCORE // 2}-{MAX_SCORE - 7}: Word Whiz!",
            "Keep playing and beat your score!",
        ], _background(10, background_paths), "generated/word_slides/score.png")
        add(ImageClip(score).set_duration(SCORE_SECONDS).fadein(0.4).fadeout(0.3), kind="score")

        end_screen = _create_end_screen_clip(_background(11, background_paths), max(outro_seconds, 5.0))
        add(end_screen, kind="outro", duration=min(4.0, end_screen.duration))

        final_video = concatenate_videoclips(clips, method="compose")
        try:
            final_video.write_videofile(output_path, fps=FPS, codec="libx264", audio=False,
                                        preset="medium", threads=2, logger=None,
                                        ffmpeg_params=["-pix_fmt", "yuv420p"])
        finally:
            final_video.close()
        return output_path, {"timeline": timeline, "words": [r["row"]["Word"] for r in rounds]}
    finally:
        for clip in clips:
            try:
                clip.close()
            except Exception:
                pass
