import os
import random
import re
from datetime import datetime

import streamlit as st

from services.audio_service import add_puzzle_audio
from services.notification_service import send_email_notification
from services.puzzle_video_service import create_puzzle_video, safe_video_filename
from services.sheets_service import get_questions
from services.youtube_service import upload_video

os.makedirs("generated", exist_ok=True)


def _youtube_error_message(error: Exception) -> str:
    details = str(error)
    if "accessNotConfigured" in details or "has not been used in project" in details:
        project = re.search(r"project[ =]+(\d+)", details)
        project_id = project.group(1) if project else ""
        console_url = "https://console.developers.google.com/apis/api/youtube.googleapis.com/overview"
        if project_id:
            console_url += f"?project={project_id}"
        return (
            "The video was rendered, but YouTube Data API v3 is not enabled for the Google Cloud project "
            "used by your OAuth client. Enable YouTube Data API v3 in that project, wait a few minutes, "
            f"then retry the upload: {console_url}"
        )
    return f"YouTube upload failed: {details}"


def _add_uploaded_video_to_playlist(result: dict) -> None:
    try:
        from services.youtube_service import add_video_to_puzzle_playlist
    except ImportError as exc:
        st.warning(
            "The video uploaded successfully, but this deployment has an outdated YouTube service module. "
            "Deploy the latest main branch, then reboot the Streamlit app to refresh its modules. "
            f"Playlist update details: {exc}"
        )
        return

    try:
        result["playlist_url"] = add_video_to_puzzle_playlist(result["youtube_url"])
        st.success("Video added to the public Kidz_Puzzels - Puzzle Videos playlist.")
    except Exception as exc:
        st.warning(
            "The video uploaded successfully, but the playlist could not be updated. "
            "Check YouTube playlist permissions and confirm the OAuth refresh token has the YouTube management scope, "
            f"then retry: {exc}"
        )


def _notify_upload(youtube_url: str, video_title: str, notify_email: str) -> None:
    try:
        send_email_notification(notify_email, youtube_url, video_title)
        st.success("Email notification sent to the configured admin and user address (if provided).")
    except Exception as exc:
        st.warning(f"Video uploaded, but email notification could not be sent: {exc}")


st.set_page_config(page_title="Kids Puzzle Video Generator", page_icon="🧩", layout="centered")
st.markdown("""
<style>
.main-title {font-size:2.2rem;font-weight:800;text-align:center;margin-bottom:.2rem;color:#6A1B9A;}
.sub-title {text-align:center;color:#666;margin-bottom:1.4rem;}
.stButton>button {border-radius:10px;font-weight:700;}
</style>
""", unsafe_allow_html=True)
st.markdown('<div class="main-title">🧩 Kids Puzzle Video Generator</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-title">A cheerful 10-question quiz for little learners</div>', unsafe_allow_html=True)
st.info("Load your questions, then create a video with 10 puzzles, three choices, a 10-second countdown, animated answer reveals, and original synthesized music and sound effects. Background JPG/PNG images are read from assets/ or assets/backgrounds/.")

with st.sidebar:
    st.header("Episode settings")
    upload_enabled = st.checkbox("Upload finished video to YouTube", value=True)
    notify_email = st.text_input("Notify user email (optional)", placeholder="parent@example.com")
    video_title = st.text_input("YouTube title", value="Fun Kids Quiz! 10 Easy Puzzles for Little Learners")

if "questions" not in st.session_state:
    st.session_state.questions = []
if "puzzle_result" not in st.session_state:
    st.session_state.puzzle_result = None

col_a, col_b = st.columns(2)
with col_a:
    if st.button("📥 Load questions from Google Sheets", use_container_width=True):
        try:
            with st.spinner("Connecting to Google Sheets and checking question rows..."):
                st.session_state.questions = get_questions()
            categories = sorted({row["Category"] for row in st.session_state.questions})
            st.success(f"Loaded {len(st.session_state.questions)} valid questions across {len(categories)} categories.")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))
with col_b:
    if st.button("🧹 Clear loaded questions", use_container_width=True):
        st.session_state.questions = []
        st.session_state.puzzle_result = None
        st.rerun()

questions = st.session_state.questions
if questions:
    categories = sorted({row["Category"] for row in questions})
    category_filter = st.selectbox("Question category", ["All categories"] + categories, key="category_choice")
    eligible = questions if category_filter == "All categories" else [q for q in questions if q["Category"] == category_filter]

    st.subheader("Create your puzzle video")
    st.caption(
        f"Loaded {len(questions)} questions total. {len(eligible)} are available for this selection; "
        "each new video randomly selects 10 distinct questions."
    )
    if len(eligible) < 10:
        st.warning("Add more questions to this category or choose All categories. At least 10 eligible questions are required before video generation is enabled.")

    if st.button("🎬 Create 10-question video" + (" and upload" if upload_enabled else " only"),
                 type="primary", use_container_width=True, disabled=len(eligible) < 10):
        chosen = random.sample(eligible, 10)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        video_path = f"generated/{safe_video_filename(video_title)}_{timestamp}.mp4"
        render_succeeded = False
        try:
            with st.status("Creating your puzzle episode...", expanded=True) as status:
                st.write("Drawing colorful question and answer slides from your assets folder...")
                video_path, _ = create_puzzle_video(chosen, output_path=video_path)
                status.update(label="Adding original music and sound effects...", state="running")
                add_puzzle_audio(video_path, chosen)
                status.update(label="Video rendered with audio", state="complete")
            st.session_state.puzzle_result = {
                "video_path": video_path,
                "youtube_url": None,
                "playlist_url": None,
                "title": video_title,
            }
            render_succeeded = True
            st.success("Puzzle video is ready!")
        except Exception as exc:
            st.error(f"Video rendering failed: {exc}")

        if render_succeeded and upload_enabled:
            try:
                with st.status("Uploading to YouTube...", expanded=True) as status:
                    youtube_url = upload_video(
                        video_path,
                        video_title,
                        "A fun, family-friendly quiz for preschool learners. Ten simple questions with three choices and time to think.\n\n#KidsQuiz #PreschoolLearning #KidsPuzzles",
                    )
                    status.update(label="Video uploaded", state="complete")
                st.session_state.puzzle_result["youtube_url"] = youtube_url
                _add_uploaded_video_to_playlist(st.session_state.puzzle_result)
                _notify_upload(youtube_url, video_title, notify_email)
            except Exception as exc:
                st.error(_youtube_error_message(exc))

    st.subheader(f"All {len(eligible)} available questions")
    st.dataframe(eligible, use_container_width=True, hide_index=True)

result = st.session_state.puzzle_result
if result:
    st.markdown("---")
    st.subheader("Latest video")
    if os.path.exists(result["video_path"]):
        st.video(result["video_path"])
        with open(result["video_path"], "rb") as video_file:
            st.download_button("⬇️ Download MP4", video_file, file_name=os.path.basename(result["video_path"]), mime="video/mp4")

        if not result.get("youtube_url"):
            if st.button("🔄 Retry YouTube upload", key="retry_youtube_upload"):
                try:
                    youtube_url = upload_video(
                        result["video_path"],
                        result["title"],
                        "A fun, family-friendly quiz for preschool learners. Ten simple questions with three choices and time to think.\n\n#KidsQuiz #PreschoolLearning #KidsPuzzles",
                    )
                    result["youtube_url"] = youtube_url
                    _add_uploaded_video_to_playlist(result)
                    _notify_upload(youtube_url, result["title"], notify_email)
                except Exception as exc:
                    st.error(_youtube_error_message(exc))
        elif not result.get("playlist_url"):
            if st.button("🔄 Retry adding video to playlist", key="retry_playlist_insert"):
                _add_uploaded_video_to_playlist(result)
    if result.get("youtube_url"):
        st.markdown(f"[▶ Watch on YouTube]({result['youtube_url']})")
    if result.get("playlist_url"):
        st.markdown(f"[📚 Open Kidz_Puzzels playlist]({result['playlist_url']})")
