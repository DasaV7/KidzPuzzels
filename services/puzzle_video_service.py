import math
import os
import random
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import ImageClip, VideoClip, concatenate_videoclips

WIDTH, HEIGHT = 1280, 720
FPS = 24
SHORT_WIDTH, SHORT_HEIGHT = 720, 1280
SHORT_THINK_SECONDS, SHORT_REVEAL_SECONDS = 5.0, 3.0
PALETTE = ["#FF6B6B", "#FFD93D", "#6BCB77", "#4D96FF", "#FF8FAB", "#845EC2"]
CARD_COLORS = ["#FFE0E6", "#DDF4FF", "#F0E3FF"]
CARD_OUTLINES = ["#FF6B6B", "#4D96FF", "#845EC2"]
INK = "#263238"
FONT_CACHE = {}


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

    font_dir = Path("generated/fonts")
    font_path = font_dir / font_name
    if not font_path.is_file():
        font_dir.mkdir(parents=True, exist_ok=True)
        font_url = f"https://raw.githubusercontent.com/DasaV7/HBD_Songs/main/assets/fonts/{font_name}"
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


def _draw_star(draw, center_x: float, center_y: float, radius: float, color: str, rotation: float = -math.pi / 2):
    points = []
    for point in range(10):
        angle = rotation + point * math.pi / 5
        point_radius = radius if point % 2 == 0 else radius * 0.45
        points.append((center_x + math.cos(angle) * point_radius,
                       center_y + math.sin(angle) * point_radius))
    draw.polygon(points, fill=color)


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
    lines = lines[:2]
    line_height = prompt_font.size + 8
    text_height = len(lines) * line_height
    prompt_y = 140 + max(0, (112 - text_height) // 2)
    for line_index, line in enumerate(lines):
        _center_text(draw, line, prompt_y + line_index * line_height, prompt_font,
                     fill="#30205D", stroke_width=1, stroke_fill="white")
    _draw_star(draw, 74, 236, 13, "#FF6B6B")
    _draw_star(draw, 1205, 236, 13, "#4D96FF")

    options = [("A", question["OptionA"].strip()), ("B", question["OptionB"].strip()),
               ("C", question["OptionC"].strip())]
    card_left, card_right = 205, 1075
    card_top, card_h, gap = 300, 90, 17
    for option_index, (letter, text) in enumerate(options):
        y = card_top + option_index * (card_h + gap)
        is_correct = text.casefold() == question["Correct"].strip().casefold()
        if reveal and is_correct:
            fill, outline, text_color = "#7BE495", "#168A45", "#104D2B"
        else:
            fill, outline, text_color = CARD_COLORS[option_index], CARD_OUTLINES[option_index], INK
        draw.rounded_rectangle((card_left, y, card_right, y + card_h), radius=27,
                               fill=fill, outline=outline, width=6 if reveal and is_correct else 4)
        draw.ellipse((card_left + 17, y + 9, card_left + 89, y + 81),
                     fill=CARD_OUTLINES[option_index], outline="white", width=3)
        letter_font = _font(34)
        letter_box = draw.textbbox((0, 0), letter, font=letter_font)
        draw.text((card_left + 53 - (letter_box[2] - letter_box[0]) // 2, y + 26), letter,
                  font=letter_font, fill="white", stroke_width=1, stroke_fill="#263238")

        option_font = _font(50 if len(text) <= 15 else 44)
        while draw.textbbox((0, 0), text, font=option_font)[2] > 640 and option_font.size > 32:
            option_font = _font(option_font.size - 2)
        option_bbox = draw.textbbox((0, 0), text, font=option_font)
        option_y = y + (card_h - (option_bbox[3] - option_bbox[1])) // 2 - option_bbox[1]
        draw.text((card_left + 123, option_y), text, font=option_font, fill=text_color)

        if reveal and is_correct:
            badge_x, badge_y, badge_radius = card_right - 52, y + card_h // 2, 25
            draw.ellipse((badge_x - badge_radius, badge_y - badge_radius,
                          badge_x + badge_radius, badge_y + badge_radius), fill="#168A45", outline="white", width=3)
            draw.line([(badge_x - 12, badge_y), (badge_x - 3, badge_y + 9), (badge_x + 14, badge_y - 11)],
                      fill="white", width=7, joint="curve")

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


def _draw_countdown_bar(draw, t: float, duration: float) -> None:
    """Timer bar with a cheerful star that follows the remaining time."""
    bar_left, bar_top, bar_width, bar_height = 110, 691, 1060, 16
    draw.rounded_rectangle((bar_left, bar_top, bar_left + bar_width, bar_top + bar_height),
                           radius=8, fill="#FFFFFF", outline="#845EC2", width=2)
    progress = max(0.0, min(1.0, t / duration))
    progress_width = int(bar_width * progress)
    if progress_width:
        draw.rounded_rectangle((bar_left, bar_top, bar_left + progress_width, bar_top + bar_height),
                               radius=8, fill="#FF6B6B")
    star_x = bar_left + progress_width
    star_y = bar_top - 5 + math.sin(t * 7) * 4
    _draw_star(draw, star_x, star_y, 13, "#FFD93D", rotation=t * 1.8 - math.pi / 2)


def _countdown_clip(image_path: str, duration: float):
    """Animate the timer bar and a cheerful star that follows the remaining time."""
    base = Image.open(image_path).convert("RGB")

    def make_frame(t):
        frame = base.copy()
        _draw_countdown_bar(ImageDraw.Draw(frame), t, duration)
        return np.array(frame)

    return VideoClip(make_frame=make_frame, duration=duration).set_fps(FPS).fadein(0.45).fadeout(0.35)


def _answer_reveal_clip(image_path: str, duration: float, correct_index: int):
    """Pulse the correct card and animate sparkles around its illustrated checkmark."""
    base = Image.open(image_path).convert("RGB")
    card_left, card_right = 205, 1075
    card_top, card_h, gap = 300, 90, 17
    card_y = card_top + correct_index * (card_h + gap)
    badge_x, badge_y = card_right - 52, card_y + card_h // 2

    def make_frame(t):
        frame = base.copy()
        draw = ImageDraw.Draw(frame)
        pulse = (math.sin(t * 9) + 1) / 2
        outline_width = 4 + int(pulse * 5)
        draw.rounded_rectangle((card_left, card_y, card_right, card_y + card_h), radius=27,
                               outline="#FFD93D", width=outline_width)
        for index in range(3):
            angle = t * 5 + index * (2 * math.pi / 3)
            sparkle_x = badge_x + math.cos(angle) * (37 + pulse * 4)
            sparkle_y = badge_y + math.sin(angle) * (34 + pulse * 3)
            radius = 8 + int(pulse * 3)
            _draw_star(draw, sparkle_x, sparkle_y, radius, PALETTE[index + 1], rotation=angle)
        return np.array(frame)

    return VideoClip(make_frame=make_frame, duration=duration).set_fps(FPS).fadein(0.25).fadeout(0.2)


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


def _draw_thumbs_up(draw, x: int, y: int, scale: float = 1.0, color: str = "white") -> None:
    def box(left, top, right, bottom):
        return (x + left * scale, y + top * scale, x + right * scale, y + bottom * scale)
    draw.rounded_rectangle(box(0, 22, 14, 52), radius=3 * scale, fill=color)
    draw.rounded_rectangle(box(18, 22, 54, 52), radius=8 * scale, fill=color)
    draw.rounded_rectangle(box(30, 2, 44, 30), radius=7 * scale, fill=color)


def _end_screen_base(background: Image.Image) -> Image.Image:
    """End screen with a thank-you message and empty slots for YouTube's playlist/video end-screen elements."""
    image = background.convert("RGBA")
    image = Image.alpha_composite(image, Image.new("RGBA", image.size, (30, 45, 80, 70)))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((60, 40, 1220, 680), radius=54, fill=(255, 255, 255, 238), outline="#FFE66D", width=9)
    _center_text(draw, "Thanks for watching!", 62, _font(70), fill="#845EC2")
    _center_text(draw, "Subscribe  &  Like  for more puzzles", 150, _font(36, bold=False), fill=INK)

    # Slots sit where YouTube end-screen elements (playlist, next video) are added in YouTube Studio.
    for left, label, outline in ((100, "Puzzle Playlist", "#4D96FF"), (700, "Watch Next", "#6BCB77")):
        draw.rounded_rectangle((left, 215, left + 480, 495), radius=28, fill="#F4F9FF", outline=outline, width=6)
        label_font = _font(32)
        box = draw.textbbox((0, 0), label, font=label_font)
        draw.text((left + (480 - (box[2] - box[0])) // 2, 335), label, font=label_font, fill=outline)
    return image


def _create_end_screen_clip(background: Image.Image, duration: float):
    base = _end_screen_base(background).convert("RGB")
    subscribe_font, like_font = _font(40), _font(40)

    def make_frame(t):
        frame = base.copy()
        draw = ImageDraw.Draw(frame)
        # Gentle pulse draws the eye to the buttons without flashing.
        pulse = 1.0 + 0.04 * math.sin(t * 2 * math.pi * 0.9)
        width, height = int(380 * pulse), int(96 * pulse)
        left, top = 330 - (width - 380) // 2, 545 - (height - 96) // 2
        draw.rounded_rectangle((left, top, left + width, top + height), radius=height // 2,
                               fill="#FF3B3B", outline="white", width=4)
        text_box = draw.textbbox((0, 0), "SUBSCRIBE", font=subscribe_font)
        draw.text((left + (width - (text_box[2] - text_box[0])) // 2, top + (height - 40) // 2 - 4),
                  "SUBSCRIBE", font=subscribe_font, fill="white")
        draw.rounded_rectangle((740, 545, 970, 641), radius=48, fill="#4D96FF", outline="white", width=4)
        _draw_thumbs_up(draw, 768, 568, scale=1.0)
        draw.text((846, 575), "LIKE", font=like_font, fill="white")
        return np.array(frame)

    return VideoClip(make_frame=make_frame, duration=duration).set_fps(FPS).fadein(0.45)


def create_puzzle_video(questions: Iterable[Dict[str, str]], output_path: str = "generated/kids_puzzle_quiz.mp4",
                        answer_seconds: float = 2.5, intro_seconds: float = 4.0,
                        outro_seconds: float = 8.0) -> Tuple[str, Dict[str, list]]:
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
            correct_index = next(
                option_index
                for option_index, key in enumerate(("OptionA", "OptionB", "OptionC"))
                if question[key].strip().casefold() == question["Correct"].strip().casefold()
            )
            clips.append(_countdown_clip(question_path, 10.0))
            clips.append(_answer_reveal_clip(answer_path, answer_seconds, correct_index))
            used_images.extend([os.path.basename(question_path), os.path.basename(answer_path)])

        # YouTube end-screen elements need at least 5 seconds of footage.
        clips.append(_create_end_screen_clip(_background(11, background_paths), max(outro_seconds, 5.0)))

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


def _short_slide(question: Dict[str, str], output_path: str, reveal: bool = False,
                 colors: Optional[Tuple[str, str]] = None) -> str:
    _validate_question(question, 1)
    colors = colors or tuple(random.sample(
        ["#FF6B6B", "#FFD93D", "#6BCB77", "#4D96FF", "#FF8FAB", "#845EC2"], 2
    ))
    image = Image.new("RGBA", (SHORT_WIDTH, SHORT_HEIGHT))
    draw = ImageDraw.Draw(image)
    top = tuple(int(colors[0].lstrip("#")[index:index + 2], 16) for index in (0, 2, 4))
    bottom = tuple(int(colors[1].lstrip("#")[index:index + 2], 16) for index in (0, 2, 4))
    for y in range(SHORT_HEIGHT):
        ratio = y / max(1, SHORT_HEIGHT - 1)
        color = tuple(int(top[channel] * (1 - ratio) + bottom[channel] * ratio) for channel in range(3))
        draw.line((0, y, SHORT_WIDTH, y), fill=(*color, 255))

    for _ in range(24):
        x, y = random.randint(0, SHORT_WIDTH), random.randint(0, SHORT_HEIGHT)
        radius = random.randint(8, 24)
        decoration = random.choice(PALETTE).lstrip("#")
        fill = tuple(int(decoration[index:index + 2], 16) for index in (0, 2, 4))
        draw.ellipse((x - radius, y - radius, x + radius, y + radius),
                     fill=fill)
    draw.rounded_rectangle((24, 28, SHORT_WIDTH - 24, SHORT_HEIGHT - 28), radius=42,
                           fill=(255, 253, 248, 255), outline=(255, 255, 255, 255), width=6)
    for x, y, color in ((54, 220, colors[0]), (666, 420, colors[1]),
                        (54, 1018, colors[1]), (666, 980, colors[0])):
        draw.ellipse((x - 11, y - 11, x + 11, y + 11), fill=color)

    draw.rounded_rectangle((92, 68, 628, 142), radius=34, fill="#845EC2", outline="white", width=4)
    title = "CAN YOU GUESS?" if not reveal else "ANSWER REVEALED!"
    title_font = _font(34)
    title_box = draw.textbbox((0, 0), title, font=title_font)
    draw.text(((SHORT_WIDTH - (title_box[2] - title_box[0])) // 2, 82), title,
              font=title_font, fill="white", stroke_width=1, stroke_fill="#4E347D")

    category = question.get("Category", "Fun Puzzle").strip() or "Fun Puzzle"
    category_font = _font(28)
    category_box = draw.textbbox((0, 0), category, font=category_font)
    category_width = min(600, category_box[2] - category_box[0] + 52)
    draw.rounded_rectangle(((SHORT_WIDTH - category_width) // 2, 166,
                            (SHORT_WIDTH + category_width) // 2, 220),
                           radius=24, fill="#FFE66D", outline="#FF9F1C", width=3)
    draw.text(((SHORT_WIDTH - (category_box[2] - category_box[0])) // 2, 176),
              category, font=category_font, fill="#30205D")

    prompt = question["Question"].strip()
    prompt_font = _font(50)
    prompt_lines = _wrap_text(draw, prompt, prompt_font, 570)
    while len(prompt_lines) > 3 and prompt_font.size > 34:
        prompt_font = _font(prompt_font.size - 2)
        prompt_lines = _wrap_text(draw, prompt, prompt_font, 570)
    prompt_lines = prompt_lines[:3]
    line_height = prompt_font.size + 10
    for index, line in enumerate(prompt_lines):
        box = draw.textbbox((0, 0), line, font=prompt_font, stroke_width=1)
        draw.text(((SHORT_WIDTH - (box[2] - box[0])) // 2, 250 + index * line_height),
                  line, font=prompt_font, fill="#30205D", stroke_width=1, stroke_fill="white")

    options = [question["OptionA"].strip(), question["OptionB"].strip(), question["OptionC"].strip()]
    card_top, card_height, card_gap = 525, 140, 22
    for index, option in enumerate(options):
        y = card_top + index * (card_height + card_gap)
        correct = reveal and option.casefold() == question["Correct"].strip().casefold()
        fill = "#8BE9A4" if correct else CARD_COLORS[index]
        outline = "#168A45" if correct else CARD_OUTLINES[index]
        text_color = "#104D2B" if correct else INK
        draw.rounded_rectangle((66, y, 654, y + card_height), radius=34,
                               fill=fill, outline=outline, width=6 if correct else 4)
        letter = chr(ord("A") + index)
        draw.ellipse((86, y + 34, 158, y + 106), fill=outline, outline="white", width=3)
        letter_font = _font(34)
        letter_box = draw.textbbox((0, 0), letter, font=letter_font)
        draw.text((122 - (letter_box[2] - letter_box[0]) // 2, y + 49), letter,
                  font=letter_font, fill="white")

        option_font = _font(40 if len(option) <= 16 else 34)
        option_lines = _wrap_text(draw, option, option_font, 430)
        while len(option_lines) > 2 and option_font.size > 26:
            option_font = _font(option_font.size - 2)
            option_lines = _wrap_text(draw, option, option_font, 430)
        line_height = option_font.size + 6
        start_y = y + (card_height - len(option_lines) * line_height) // 2
        for line_index, line in enumerate(option_lines[:2]):
            draw.text((178, start_y + line_index * line_height), line,
                      font=option_font, fill=text_color)
        if correct:
            check_x, check_y = 600, y + card_height // 2
            draw.ellipse((check_x - 27, check_y - 27, check_x + 27, check_y + 27),
                         fill="#168A45", outline="white", width=3)
            draw.line([(check_x - 13, check_y), (check_x - 4, check_y + 10),
                       (check_x + 15, check_y - 12)], fill="white", width=7, joint="curve")

    footer = f"It's {question['Correct']}!" if reveal else "Pick your answer!"
    footer_font = _font(30)
    while draw.textbbox((0, 0), footer, font=footer_font)[2] > 590 and footer_font.size > 22:
        footer_font = _font(footer_font.size - 2)
    footer_box = draw.textbbox((0, 0), footer, font=footer_font)
    draw.rounded_rectangle((78, 1054, 642, 1138), radius=36,
                           fill="#FF8FAB" if reveal else "#E9D8FF",
                           outline="#E84372" if reveal else "#845EC2", width=3)
    draw.text(((SHORT_WIDTH - (footer_box[2] - footer_box[0])) // 2, 1076),
              footer, font=footer_font, fill="#4A1230" if reveal else "#30205D")
    brand = "Kidz_Puzzels"
    brand_font = _font(26)
    brand_box = draw.textbbox((0, 0), brand, font=brand_font)
    draw.text(((SHORT_WIDTH - (brand_box[2] - brand_box[0])) // 2, 1170),
              brand, font=brand_font, fill="#5B3A91")
    image.convert("RGB").save(output_path, quality=95)
    return output_path


def create_puzzle_short(question: Dict[str, str], output_path: str,
                        thumbnail_path: str) -> Tuple[str, str]:
    """Render one colorful, vertical puzzle Short and its matching custom thumbnail."""
    _validate_question(question, 1)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    os.makedirs(os.path.dirname(thumbnail_path) or ".", exist_ok=True)
    question_image = f"{output_path}.question.jpg"
    answer_image = f"{output_path}.answer.jpg"
    question_clip = None
    answer_clip = None
    final_video = None
    base = None
    try:
        colors = tuple(random.sample(
            ["#FF6B6B", "#FFD93D", "#6BCB77", "#4D96FF", "#FF8FAB", "#845EC2"], 2
        ))
        _short_slide(question, question_image, colors=colors)
        _short_slide(question, answer_image, reveal=True, colors=colors)
        with Image.open(question_image) as thumbnail:
            thumbnail.convert("RGB").save(thumbnail_path, quality=95)

        base = Image.open(question_image).convert("RGB")

        def make_frame(t):
            frame = base.copy()
            draw = ImageDraw.Draw(frame)
            remaining = max(1, int(SHORT_THINK_SECONDS - t))
            countdown = f"Think fast! {remaining}"
            count_font = _font(30)
            count_box = draw.textbbox((0, 0), countdown, font=count_font)
            draw.rounded_rectangle((78, 1054, 642, 1138), radius=36,
                                   fill="#845EC2", outline="white", width=4)
            draw.text((360 - (count_box[2] - count_box[0]) // 2, 1076),
                      countdown, font=count_font, fill="white")
            return np.array(frame)

        question_clip = VideoClip(make_frame=make_frame, duration=SHORT_THINK_SECONDS).set_fps(FPS)
        answer_clip = ImageClip(answer_image).set_duration(SHORT_REVEAL_SECONDS).fadein(0.2)
        final_video = concatenate_videoclips([question_clip, answer_clip], method="compose")
        final_video.write_videofile(
            output_path,
            fps=FPS,
            codec="libx264",
            audio=False,
            preset="medium",
            threads=2,
            logger=None,
            ffmpeg_params=["-pix_fmt", "yuv420p"],
        )
        return output_path, thumbnail_path
    finally:
        for clip in (final_video, question_clip, answer_clip):
            if clip is not None:
                clip.close()
        if base is not None:
            base.close()
        for image_path in (question_image, answer_image):
            if os.path.exists(image_path):
                os.remove(image_path)
