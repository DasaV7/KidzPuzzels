import os
from datetime import datetime

import streamlit as st

from services.audio_service import add_timeline_audio
from services.notification_service import send_email_notification
from services.puzzle_video_service import safe_video_filename
from services.sheets_service import get_word_game_rows
from services.sound_design import music_credits
from services.word_game_video_service import (
    MAX_SCORE, create_word_game_video, is_bonus_row, is_riddle_row, is_scramble_row, pick_episode,
)
from services.youtube_service import (
    WORD_GAME_PLAYLIST_DESCRIPTION, WORD_GAME_PLAYLIST_TITLE, WORD_GAME_TAGS,
    add_video_to_puzzle_playlist, upload_video,
)

DEFAULT_TITLE = "Word Wizards! Riddles, Scrambles & a Bonus Round | Word Games for Ages 8-10"
DESCRIPTION = (
    "5 clue riddles, 3 scrambled words, and a bonus round! Earn 3 points for solving after clue 1, "
    "2 after clue 2, and 1 after clue 3. Keep your own score and see how many points you can win.\n\n"
    "#WordGame #GuessTheWord #WordScramble #KidzPuzzels\n\n" + music_credits()
)


def _upload(result: dict, notify_email: str) -> None:
    try:
        with st.status("Uploading to YouTube...", expanded=True) as status:
            result["youtube_url"] = upload_video(result["video_path"], result["title"], DESCRIPTION,
                                                 tags=WORD_GAME_TAGS)
            status.update(label="Video uploaded", state="complete")
    except Exception as exc:
        st.error(f"YouTube upload failed: {exc}")
        return
    try:
        add_video_to_puzzle_playlist(result["youtube_url"], WORD_GAME_PLAYLIST_TITLE,
                                     WORD_GAME_PLAYLIST_DESCRIPTION)
        st.success(f"Added to the {WORD_GAME_PLAYLIST_TITLE} playlist.")
    except Exception as exc:
        st.warning(f"Video uploaded, but the Word Games playlist could not be updated: {exc}")
    try:
        send_email_notification(notify_email, result["youtube_url"], result["title"])
    except Exception as exc:
        st.warning(f"Video uploaded, but email notification could not be sent: {exc}")


def render_word_game_tab(upload_enabled: bool, notify_email: str) -> None:
    st.info(
        "Word Games for ages 8-10: 5 clue riddles, 3 scrambles, and a bonus round (about 3.3 minutes). "
        f"Viewers keep their own score (max {MAX_SCORE}). Sheet columns: Word, Category, Difficulty, Clue1-3, "
        "ScrambledWord, FunFact."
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
        difficulties = sorted({row["Difficulty"] for row in rows})
        left, right = st.columns(2)
        category = left.selectbox("Category", ["All categories"] + categories, key="word_category")
        difficulty = right.selectbox("Difficulty", ["All difficulties"] + difficulties, key="word_level")
        eligible = [
            row for row in rows
            if category in ("All categories", row["Category"])
            and difficulty in ("All difficulties", row["Difficulty"])
        ]
        title = st.text_input("YouTube title", value=DEFAULT_TITLE, key="word_title")
        riddles = sum(map(is_riddle_row, eligible))
        scrambles = sum(map(is_scramble_row, eligible))
        bonuses = sum(map(is_bonus_row, eligible))
        st.caption(f"{riddles} riddle-ready rows, {scrambles} scramble-ready rows, {bonuses} bonus-ready rows.")
        try:
            pick_episode(eligible)
            ready = True
        except ValueError as exc:
            ready = False
            st.warning(str(exc))

        if st.button("🎬 Create word game video" + (" and upload" if upload_enabled else " only"),
                     type="primary", use_container_width=True, disabled=not ready, key="create_word_video"):
            video_path = f"generated/{safe_video_filename(title)}_{datetime.now():%Y%m%d_%H%M%S}.mp4"
            try:
                with st.status("Creating your word game episode...", expanded=True) as status:
                    video_path, info = create_word_game_video(pick_episode(eligible), output_path=video_path)
                    status.update(label="Adding music and sound effects...", state="running")
                    add_timeline_audio(video_path, info["timeline"])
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
