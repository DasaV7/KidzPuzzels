import os
import random
from datetime import datetime

import streamlit as st

from services.audio_service import add_puzzle_audio
from services.notification_service import send_email_notification
from services.puzzle_video_service import safe_video_filename
from services.sheets_service import get_word_game_rows
from services.word_game_video_service import WORD_COUNT, create_word_game_video
from services.youtube_service import upload_video

DEFAULT_TITLE = "Guess the Word! 10 Fun Word Clue Games for Kids"
DESCRIPTION = (
    "Can you guess the word from three clues? Ten fun word games for kids with time to think.\n\n"
    "#WordGame #GuessTheWord #KidsQuiz #KidzPuzzels"
)


def _upload(result: dict, notify_email: str) -> None:
    try:
        with st.status("Uploading to YouTube...", expanded=True) as status:
            result["youtube_url"] = upload_video(result["video_path"], result["title"], DESCRIPTION)
            status.update(label="Video uploaded", state="complete")
    except Exception as exc:
        st.error(f"YouTube upload failed: {exc}")
        return
    try:
        send_email_notification(notify_email, result["youtube_url"], result["title"])
    except Exception as exc:
        st.warning(f"Video uploaded, but email notification could not be sent: {exc}")


def render_word_game_tab(upload_enabled: bool, notify_email: str) -> None:
    st.info(
        "Load the WordGame sheet (Word, Clue1-Clue3, Category, Level), then create a 10-word episode. "
        "It reuses the same music, ticking bed, whoosh, reveal chime, and end screen as the puzzle videos."
    )
    st.session_state.setdefault("word_rows", [])
    st.session_state.setdefault("word_result", None)

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("📥 Load words from Google Sheets", use_container_width=True):
            try:
                with st.spinner("Reading the WordGame sheet..."):
                    st.session_state.word_rows = get_word_game_rows()
                st.success(f"Loaded {len(st.session_state.word_rows)} words.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
    with col_b:
        if st.button("🧹 Clear loaded words", use_container_width=True):
            st.session_state.word_rows = []
            st.session_state.word_result = None
            st.rerun()

    rows = st.session_state.word_rows
    if rows:
        categories = sorted({row["Category"] for row in rows})
        levels = sorted({row["Level"] for row in rows})
        left, right = st.columns(2)
        category = left.selectbox("Category", ["All categories"] + categories, key="word_category")
        level = right.selectbox("Level", ["All levels"] + levels, key="word_level")
        eligible = [
            row for row in rows
            if category in ("All categories", row["Category"]) and level in ("All levels", row["Level"])
        ]
        title = st.text_input("YouTube title", value=DEFAULT_TITLE, key="word_title")
        st.caption(f"{len(eligible)} words available for this selection. Exactly {WORD_COUNT} are used per video.")
        if len(eligible) < WORD_COUNT:
            st.warning("Choose a wider category/level, or add more words, to enable video generation.")

        if st.button("🎬 Create word game video" + (" and upload" if upload_enabled else " only"),
                     type="primary", use_container_width=True, disabled=len(eligible) < WORD_COUNT,
                     key="create_word_video"):
            chosen = random.sample(eligible, WORD_COUNT)
            video_path = f"generated/{safe_video_filename(title)}_{datetime.now():%Y%m%d_%H%M%S}.mp4"
            try:
                with st.status("Creating your word game episode...", expanded=True) as status:
                    video_path, _ = create_word_game_video(chosen, output_path=video_path)
                    status.update(label="Adding music and sound effects...", state="running")
                    add_puzzle_audio(video_path, chosen)
                    status.update(label="Video rendered with audio", state="complete")
                st.session_state.word_result = {"video_path": video_path, "title": title, "youtube_url": None}
            except Exception as exc:
                st.session_state.word_result = None
                st.error(f"Video rendering failed: {exc}")
            if st.session_state.word_result and upload_enabled:
                _upload(st.session_state.word_result, notify_email)

        st.dataframe(eligible[:25], use_container_width=True, hide_index=True)

    result = st.session_state.word_result
    if result and os.path.exists(result["video_path"]):
        st.markdown("---")
        st.subheader("Latest word game video")
        st.video(result["video_path"])
        with open(result["video_path"], "rb") as video_file:
            st.download_button("⬇️ Download MP4", video_file, file_name=os.path.basename(result["video_path"]),
                               mime="video/mp4", key="word_download")
        if result["youtube_url"]:
            st.markdown(f"[▶ Watch on YouTube]({result['youtube_url']})")
        elif st.button("🔄 Retry YouTube upload", key="word_retry_upload"):
            _upload(result, notify_email)
