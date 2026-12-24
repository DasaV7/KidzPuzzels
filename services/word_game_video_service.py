import math
import os
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import numpy as np
from PIL import Image, ImageDraw
from moviepy.editor import ImageClip, VideoClip, concatenate_videoclips

from services.puzzle_video_service import (
    CARD_COLORS, CARD_OUTLINES, FPS, INK, PALETTE, WIDTH,
    _background, _center_text, _create_end_screen_clip, _create_title_slide,
    _draw_countdown_bar, _draw_star, _font, _wrap_text,
)

WORD_COUNT = 10
THINK_SECONDS = 10.0
# Clue 1 is visible from the start, then clues 2 and 3 appear, so each clue gets a few seconds.
CLUE_TIMES = (0.0, 3.4, 6.8)
CLUE_KEYS = ("Clue1", "Clue2", "Clue3")
CARD_TOP, CARD_HEIGHT, CARD_GAP = 300, 90, 17
CARD_LEFT, CARD_RIGHT = 150, 1130


def validate_word(row: Dict[str, str], index: int) -> None:
    missing = [key for key in ("Word", *CLUE_KEYS, "Category", "Level") if not str(row.get(key, "")).strip()]
    if missing:
        raise ValueError(f"Word {index} is missing: {', '.join(missing)}")


def _draw_letter_boxes(draw, word: str, reveal: bool) -> None:
    letters = list(word.strip().upper())
    count = len(letters)
    box = min(78, (1100 - 10 * (count - 1)) // max(count, 1))
    gap = 10
    total = count * box + (count - 1) * gap
    left, top = (WIDTH - total) // 2, 174
    letter_font = _font(max(24, int(box * 0.62)))
    for index, letter in enumerate(letters):
        x = left + index * (box + gap)
        if letter == " ":
            continue
        fill, outline = ("#7BE495", "#168A45") if reveal else ("white", "#845EC2")
        draw.rounded_rectangle((x, top, x + box, top + box), radius=14, fill=fill, outline=outline, width=4)
        if reveal:
            bbox = draw.textbbox((0, 0), letter, font=letter_font)
            draw.text((x + (box - (bbox[2] - bbox[0])) // 2 - bbox[0],
                       top + (box - (bbox[3] - bbox[1])) // 2 - bbox[1]),
                      letter, font=letter_font, fill="#104D2B")


def _word_slide(row: Dict[str, str], number: int, background: Image.Image, output_path: str,
                clues_shown: int, reveal: bool = False) -> str:
    image = Image.alpha_composite(background.convert("RGBA"), Image.new("RGBA", background.size, (25, 30, 65, 38)))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((32, 24, 1248, 674), radius=42, fill=(255, 255, 255, 240),
                           outline="#845EC2", width=7)
    draw.rounded_rectangle((58, 48, 1222, 272), radius=34, fill="#FFE66D", outline="#FF9F1C", width=5)

    draw.rounded_rectangle((83, 67, 335, 116), radius=22, fill="#845EC2", outline="white", width=2)
    draw.text((104, 75), row["Category"].strip()[:22], font=_font(27), fill="white",
              stroke_width=1, stroke_fill="#5B3A91")
    draw.rounded_rectangle((360, 67, 560, 116), radius=22, fill="#4D96FF", outline="white", width=2)
    draw.text((381, 75), f"Level {row['Level'].strip()}"[:12], font=_font(27), fill="white",
              stroke_width=1, stroke_fill="#2A5DB0")
    draw.rounded_rectangle((1080, 65, 1195, 116), radius=22, fill="#FF6B6B", outline="white", width=2)
    draw.text((1096, 74), f"{number:02d} / {WORD_COUNT}", font=_font(26), fill="white",
              stroke_width=1, stroke_fill="#C43D52")
    _center_text(draw, "Guess the word!", 120, _font(32), fill="#30205D")
    _draw_letter_boxes(draw, row["Word"], reveal)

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
        while draw.textbbox((0, 0), text, font=clue_font)[2] > CARD_RIGHT - CARD_LEFT - 160 and clue_font.size > 26:
            clue_font = _font(clue_font.size - 2)
        text_box = draw.textbbox((0, 0), text, font=clue_font)
        draw.text((CARD_LEFT + 123, y + (CARD_HEIGHT - (text_box[3] - text_box[1])) // 2 - text_box[1]),
                  text, font=clue_font, fill=INK if visible else "#A3A3AE")

    if reveal:
        footer = f"Brilliant! The word is {row['Word'].strip().upper()}!"
        draw.rounded_rectangle((250, 638, 1030, 674), radius=18, fill="#FF8FAB", outline="#E84372", width=2)
        _center_text(draw, footer, 642, _font(25), fill="#4A1230")
    else:
        _center_text(draw, "Can you guess it from the clues?", 641, _font(26), fill="#5B3A91")
    _draw_star(draw, 74, 236, 13, "#FF6B6B")
    _draw_star(draw, 1205, 236, 13, "#4D96FF")
    image.convert("RGB").save(output_path, quality=95)
    return output_path


def _clue_countdown_clip(image_paths: List[str], duration: float):
    """Show each clue state at its time while the shared timer bar runs."""
    frames = [Image.open(path).convert("RGB") for path in image_paths]

    def make_frame(t):
        state = max(index for index, start in enumerate(CLUE_TIMES) if t >= start)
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
            x = 140 + index * 200 + math.sin(t * 3 + index) * 18
            y = 150 + math.cos(t * 4 + index * 1.7) * 14
            _draw_star(draw, x, y, 10 + 4 * (math.sin(t * 8 + index) + 1) / 2,
                       PALETTE[index % len(PALETTE)], rotation=t * 2 + index)
        return np.array(frame)

    return VideoClip(make_frame=make_frame, duration=duration).set_fps(FPS).fadein(0.25).fadeout(0.2)


def create_word_game_video(words: Iterable[Dict[str, str]], output_path: str = "generated/kids_word_game.mp4",
                           answer_seconds: float = 2.5, intro_seconds: float = 4.0,
                           outro_seconds: float = 8.0) -> Tuple[str, Dict[str, list]]:
    """Render ten word-game rounds; timing matches create_puzzle_video so add_puzzle_audio syncs unchanged."""
    items = list(words)
    if len(items) != WORD_COUNT:
        raise ValueError(f"A word game episode must contain exactly {WORD_COUNT} words (received {len(items)}).")
    for index, row in enumerate(items, start=1):
        validate_word(row, index)

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    os.makedirs("generated/word_slides", exist_ok=True)
    background_paths = sorted({
        str(path)
        for directory in (Path("assets"), Path("assets/backgrounds"))
        if directory.is_dir()
        for path in directory.iterdir()
        if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}
    })
    clips = []
    try:
        intro_path = "generated/word_slides/intro.png"
        _create_title_slide("Guess the Word!", "10 words  |  3 clues each  |  Can you guess it?",
                            _background(0, background_paths), intro_path)
        clips.append(ImageClip(intro_path).set_duration(intro_seconds).fadein(0.5).fadeout(0.35))

        for index, row in enumerate(items, start=1):
            background = _background(index, background_paths)
            clue_paths = [
                _word_slide(row, index, background, f"generated/word_slides/word_{index:02d}_clue{shown}.png", shown)
                for shown in (1, 2, 3)
            ]
            answer_path = _word_slide(row, index, background, f"generated/word_slides/word_{index:02d}_answer.png",
                                      3, reveal=True)
            clips.append(_clue_countdown_clip(clue_paths, THINK_SECONDS))
            clips.append(_reveal_clip(answer_path, answer_seconds))

        clips.append(_create_end_screen_clip(_background(11, background_paths), max(outro_seconds, 5.0)))
        final_video = concatenate_videoclips(clips, method="compose")
        try:
            final_video.write_videofile(output_path, fps=FPS, codec="libx264", audio=False,
                                        preset="medium", threads=2, logger=None,
                                        ffmpeg_params=["-pix_fmt", "yuv420p"])
        finally:
            final_video.close()
        return output_path, {"words": [row["Word"] for row in items]}
    finally:
        for clip in clips:
            try:
                clip.close()
            except Exception:
                pass
