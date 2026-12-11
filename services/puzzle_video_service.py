import os
import random
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import ImageClip, VideoClip, concatenate_videoclips

WIDTH, HEIGHT = 1280, 720
FPS = 24
PALETTE = ["#FF6B6B", "#FFD93D", "#6BCB77", "#4D96FF", "#FF8FAB", "#845EC2"]
CARD_COLORS = ["#FFE0E6", "#DDF4FF", "#E4FFD9"]
CARD_OUTLINES = ["#FF6B6B", "#4D96FF", "#6BCB77"]
INK = "#263238"
FONT_CACHE = {}
FONT_COMMIT = "9ef86f859c598a3e6012e5e8268f85c0ca8ecbcd"


def _font(size: int, bold: bool = True):
    key = (size, bold)
    if key in FONT_CACHE:
        return FONT_CACHE[key]

    font_name = "Poppins-Bold.ttf" if bold else "Poppins-SemiBold.ttf"
    candidates = [
        os.path.join("assets", "fonts", font_name),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                FONT_CACHE[key] = ImageFont.truetype(path, size)
                return FONT_CACHE[key]
            except OSError:
                continue

    # Poppins is also used by HBD_Songs; cache it locally when the host has no system font.
    font_dir = Path("generated/fonts")
    font_path = font_dir / font_name
    if not font_path.is_file():
        font_dir.mkdir(parents=True, exist_ok=True)
        font_url = (
            "https://raw.githubusercontent.com/DasaV7/HBD_Songs/"
            f"{FONT_COMMIT}/assets/fonts/{font_name}"
        )
        try:
            with urllib.request.urlopen(font_url, timeout=15) as response:
                font_bytes = response.read()
            temporary_path = font_path.with_suffix(".tmp")
            temporary_path.write_bytes(font_bytes)
            temporary_path.replace(font_path)
        except (OSError, urllib.error.URLError) as exc:
            raise RuntimeError(
                f"Could not load a scalable font ({font_name}). Add it to assets/fonts/ and restart the app."
            ) from exc

    try:
        FONT_CACHE[key] = ImageFont.truetype(str(font_path), size)
    except OSError as exc:
        raise RuntimeError(f"The font file {font_path} is not a valid TrueType font.") from exc
    return FONT_CACHE[key]


def _fit_cover(image: Image.Image) -> Image.Image:
    image = image.convert("RGB")
    scale = max(WIDTH / image.width, HEIGHT / image.height)
    resized = image.resize((int(image.width * scale), int(image.height * scale)), Image.Resampling.LANCZOS)
    left = (resized.width - WIDTH) // 2
    top = (resized.height - HEIGHT) // 2
    return resized.crop((left, top, left + WIDTH, top + HEIGHT))


def _background(index: int, backgrounds: List[str]) -> Image.Image:
    if backgrounds:
        image_path = backgrounds[index % len(backgrounds)]
        try:
            with Image.open(image_path) as source:
                return _fit_cover(source)
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"Could not load background image '{image_path}': {exc}") from exc
    top = (random.randint(30, 115), random.randint(170, 225), random.randint(235, 255))
    bottom = (random.randint(180, 255), random.randint(100, 190), random.randint(190, 255))
    image = Image.new("RGB", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(image)
    for y in range(HEIGHT):
        ratio = y / HEIGHT
        color = tuple(int(top[i] * (1 - ratio) + bottom[i] * ratio) for i in range(3))
        draw.line((0, y, WIDTH, y), fill=color)
    return image


def _center_text(draw, text: str, y: int, font, fill=INK, stroke_width=0, stroke_fill="white"):
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    x = (WIDTH - (bbox[2] - bbox[0])) // 2
    draw.text((x, y), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)


def _wrap_text(draw, text: str, font, max_width: int) -> List[str]:
    words, lines, current = text.split(), [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [text]


def _question_slide(question: Dict[str, str], number: int, background: Image.Image,
                    output_path: str, reveal: bool = False) -> str:
    image = background.convert("RGBA")
    tint = Image.new("RGBA", image.size, (25, 30, 65, 38))
    image = Image.alpha_composite(image, tint)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((32, 24, 1248, 674), radius=42, fill=(255, 255, 255, 240),
                           outline="#845EC2", width=7)

    # Bright header panel and badges establish a cheerful, easy-to-follow visual hierarchy.
    draw.rounded_rectangle((58, 48, 1222, 272), radius=34, fill="#FFE66D", outline="#FF9F1C", width=5)
    category = question.get("Category", "Fun Puzzle").strip() or "Fun Puzzle"
    draw.rounded_rectangle((83, 67, 335, 116), radius=22, fill="#845EC2", outline="white", width=2)
    draw.text((104, 75), category[:22], font=_font(27), fill="white", stroke_width=1, stroke_fill="#5B3A91")
    draw.rounded_rectangle((1080, 65, 1195, 116), radius=22, fill="#FF6B6B", outline="white", width=2)
    draw.text((1096, 74), f"{number:02d} / 10", font=_font(26), fill="white", stroke_width=1, stroke_fill="#C43D52")

    prompt = question["Question"].strip()
    prompt_font = _font(62 if len(prompt) <= 38 else 54)
    lines = _wrap_text(draw, prompt, prompt_font, 1080)
    while len(lines) > 2 and prompt_font.size > 40:
        prompt_font = _font(prompt_font.size - 4)
        lines = _wrap_text(draw, prompt, prompt_font, 1080)
    if len(lines) > 2:
        lines = lines[:2]
    line_height = prompt_font.size + 8
    text_height = len(lines) * line_height
    prompt_y = 140 + max(0, (112 - text_height) // 2)
    for line_index, line in enumerate(lines):
        _center_text(draw, line, prompt_y + line_index * line_height, prompt_font,
                     fill="#30205D", stroke_width=1, stroke_fill="white")

    options = [("A", question["OptionA"].strip()), ("B", question["OptionB"].strip()),
               ("C", question["OptionC"].strip())]
    card_top, card_h, gap = 292, 103, 14
    for option_index, (letter, text) in enumerate(options):
        y = card_top + option_index * (card_h + gap)
        is_correct = text.casefold() == question["Correct"].strip().casefold()
        if reveal and is_correct:
            fill, outline, text_color, mark = "#7BE495", "#168A45", "#104D2B", "✓"
        else:
            fill, outline, text_color, mark = CARD_COLORS[option_index], CARD_OUTLINES[option_index], INK, ""
        draw.rounded_rectangle((88, y, 1192, y + card_h), radius=28,
                               fill=fill, outline=outline, width=6 if reveal and is_correct else 4)
        draw.ellipse((111, y + 16, 183, y + 88), fill=CARD_OUTLINES[option_index], outline="white", width=3)
        letter_font = _font(34)
        letter_box = draw.textbbox((0, 0), letter, font=letter_font)
        draw.text((147 - (letter_box[2] - letter_box[0]) // 2, y + 31), letter,
                  font=letter_font, fill="white", stroke_width=1, stroke_fill="#263238")

        option_font = _font(52 if len(text) <= 15 else 46)
        while draw.textbbox((0, 0), text, font=option_font)[2] > 900 and option_font.size > 32:
            option_font = _font(option_font.size - 2)
        option_bbox = draw.textbbox((0, 0), text, font=option_font)
        option_y = y + (card_h - (option_bbox[3] - option_bbox[1])) // 2 - option_bbox[1]
        draw.text((220, option_y), text, font=option_font, fill=text_color)
        if mark:
            draw.text((1110, y + 19), mark, font=_font(52), fill="#116B38", stroke_width=1, stroke_fill="white")

    if reveal:
        footer = f"Brilliant! The answer is {question['Correct']}!"
        draw.rounded_rectangle((290, 638, 990, 674), radius=18, fill="#FF8FAB", outline="#E84372", width=2)
        footer_font = _font(25)
        bbox = draw.textbbox((0, 0), footer, font=footer_font)
        draw.text(((WIDTH - (bbox[2] - bbox[0])) // 2, 642), footer, font=footer_font, fill="#4A1230")
    else:
        _center_text(draw, "Can you choose the right answer?", 641, _font(26), fill="#5B3A91")

    image.convert("RGB").save(output_path, quality=95)
    return output_path


def _countdown_clip(image_path: str, duration: float):
    """Still puzzle slide with a smoothly advancing visible progress bar."""
    base = Image.open(image_path).convert("RGB")
    bar_left, bar_top, bar_width, bar_height = 110, 691, 1060, 16

    def make_frame(t):
        frame = base.copy()
        draw = ImageDraw.Draw(frame)
        draw.rounded_rectangle((bar_left, bar_top, bar_left + bar_width, bar_top + bar_height),
                               radius=8, fill="#FFFFFF", outline="#845EC2", width=2)
        progress_width = int(bar_width * max(0.0, min(1.0, t / duration)))
        if progress_width:
            draw.rounded_rectangle((bar_left, bar_top, bar_left + progress_width, bar_top + bar_height),
                                   radius=8, fill="#FF6B6B")
        return np.array(frame)

    return VideoClip(make_frame=make_frame, duration=duration).set_fps(FPS).fadein(0.45).fadeout(0.35)


def _validate_question(row: Dict[str, str], index: int) -> None:
    required = ("Question", "OptionA", "OptionB", "OptionC", "Correct", "Category")
    missing = [key for key in required if not str(row.get(key, "")).strip()]
    if missing:
        raise ValueError(f"Question {index} is missing: {', '.join(missing)}")
    choices = [str(row[key]).strip().casefold() for key in ("OptionA", "OptionB", "OptionC")]
    if len(set(choices)) != 3:
        raise ValueError(f"Question {index} must have three distinct answer options.")
    if str(row["Correct"]).strip().casefold() not in choices:
        raise ValueError(f"Question {index}: Correct must match OptionA, OptionB, or OptionC.")


def _create_title_slide(title: str, subtitle: str, background: Image.Image, output_path: str) -> None:
    image = background.convert("RGBA")
    image = Image.alpha_composite(image, Image.new("RGBA", image.size, (30, 45, 80, 45)))
    draw = ImageDraw.Draw(image)
    for _ in range(55):
        x, y, radius = random.randint(25, WIDTH - 25), random.randint(25, HEIGHT - 25), random.randint(6, 15)
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=random.choice(PALETTE))
    draw.rounded_rectangle((75, 120, 1205, 595), radius=58, fill="#FFE66D", outline="#FF6B6B", width=9)
    draw.rounded_rectangle((100, 145, 1180, 570), radius=46, fill=(255, 255, 255, 243), outline="white", width=4)
    _center_text(draw, title, 250, _font(80), fill="#845EC2", stroke_width=1, stroke_fill="white")
    _center_text(draw, subtitle, 390, _font(38, bold=False), fill="#263238")
    image.convert("RGB").save(output_path, quality=95)


def create_puzzle_video(questions: Iterable[Dict[str, str]], output_path: str = "generated/kids_puzzle_quiz.mp4",
                        answer_seconds: float = 2.5, intro_seconds: float = 4.0,
                        outro_seconds: float = 4.0) -> Tuple[str, Dict[str, list]]:
    """Render ten validated sheet questions as a 720p MP4; each question has 10 seconds to answer."""
    items = list(questions)
    if len(items) != 10:
        raise ValueError(f"A puzzle episode must contain exactly 10 questions (received {len(items)}).")
    for index, row in enumerate(items, start=1):
        _validate_question(row, index)

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    os.makedirs("generated/slides", exist_ok=True)
    image_extensions = {".jpg", ".jpeg", ".png"}
    image_directories = (Path("assets"), Path("assets/backgrounds"))
    background_paths = sorted({
        str(path)
        for directory in image_directories
        if directory.is_dir()
        for path in directory.iterdir()
        if path.is_file() and path.suffix.lower() in image_extensions
    })
    clips, used_images = [], []
    try:
        intro_path = "generated/slides/intro.png"
        _create_title_slide("Little Thinkers Quiz!", "10 fun questions  |  3 choices  |  You can do it!",
                            _background(0, background_paths), intro_path)
        clips.append(ImageClip(intro_path).set_duration(intro_seconds).fadein(0.5).fadeout(0.35))
        used_images.append(os.path.basename(intro_path))

        for index, question in enumerate(items, start=1):
            bg = _background(index, background_paths)
            question_path = f"generated/slides/question_{index:02d}.png"
            answer_path = f"generated/slides/answer_{index:02d}.png"
            _question_slide(question, index, bg, question_path, reveal=False)
            _question_slide(question, index, bg, answer_path, reveal=True)
            clips.append(_countdown_clip(question_path, 10.0))
            clips.append(ImageClip(answer_path).set_duration(answer_seconds).fadein(0.35).fadeout(0.25))
            used_images.extend([os.path.basename(question_path), os.path.basename(answer_path)])

        outro_path = "generated/slides/outro.png"
        _create_title_slide("Fantastic job!", "Keep learning, keep smiling!", _background(11, background_paths), outro_path)
        clips.append(ImageClip(outro_path).set_duration(outro_seconds).fadein(0.45))
        used_images.append(os.path.basename(outro_path))

        final_video = concatenate_videoclips(clips, method="compose")
        try:
            final_video.write_videofile(output_path, fps=FPS, codec="libx264", audio=False,
                                        preset="medium", threads=2, logger=None,
                                        ffmpeg_params=["-pix_fmt", "yuv420p"])
        finally:
            final_video.close()
        return output_path, {"images": used_images, "videos": []}
    finally:
        for clip in clips:
            try:
                clip.close()
            except Exception:
                pass


def safe_video_filename(text: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", text.strip()).strip("_")
    return safe or "kids_puzzle_quiz"
