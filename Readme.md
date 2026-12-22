# Kids Puzzle Video Generator

A standalone Streamlit app that reads quiz rows from Google Sheets, builds a colorful 720p MP4, optionally uploads it to YouTube, and emails the admin/requester. It does not modify the working HBD_Songs repository.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

FFmpeg must be installed and available on `PATH` for MoviePy to render MP4.

## Google Sheet

By default, the app opens the spreadsheet named `Birthday Video Names` and reads the worksheet named `Puzzels`. You can override these defaults in Streamlit secrets with `spreadsheet_name` and `questions_worksheet`; an optional `spreadsheet_id` can be used instead of looking up the spreadsheet by title. The worksheet must have these exact headers in row 1:

`Question | OptionA | OptionB | OptionC | Correct | Category`

Share the spreadsheet with the service-account email as a Viewer. At least 10 valid questions are required. The `Correct` cell must match one of the three option values (case-insensitive). The app samples ten questions from the selected category; a category must itself contain ten or more questions if filtered.

The planned older-kids Word Games series uses a separate worksheet named `WordGame` in the same spreadsheet, with headers `Word | Category | Difficulty | Clue1 | Clue2 | Clue3 | ScrambledWord | FunFact`. The audio mixer is ready for that renderer through `add_word_game_audio(video_path, round_events)` in `services/audio_service.py`; `round_events` provides clue, countdown, answer, and optional bonus-sting timestamps in seconds. A complete Word Games sheet loader and video renderer are separate from the current animal-puzzle app.

## Streamlit secrets

Configure the Google Sheets service account and YouTube OAuth refresh-token credentials in this app's Streamlit secrets; do not commit credentials:

```toml
[sheets]
spreadsheet_name = "Birthday Video Names"
questions_worksheet = "Puzzels"
service_account = '''{"type":"service_account", ...}'''
# Optional: use this instead of spreadsheet_name
# spreadsheet_id = "YOUR_GOOGLE_SPREADSHEET_ID"

YOUTUBE_CLIENT_ID = "..."
YOUTUBE_CLIENT_SECRET = "..."
YOUTUBE_REFRESH_TOKEN = "..."
EMAIL_ADDRESS = "sender@gmail.com"
EMAIL_PASSWORD = "gmail_app_password"
ADMIN_EMAIL = "admin@example.com"
```

YouTube uploads are explicitly marked `selfDeclaredMadeForKids = true`; confirm the channel's audience and other upload settings before publishing.

## Video format, audio, and assets

After loading questions, use the prominent **Create 10-question video** button above the question table. Episodes include ten colorful slides, a moving countdown star, three centered answer cards, a vector checkmark, and animated answer sparkles. The final card asks viewers to like, share, and subscribe to **Kidz_Puzzels**. The MP4 is H.264, 1280x720, 24 fps.

Each episode also generates an approximately 8-second vertical (720x1280) Short from one randomly selected question in that episode, with a five-second countdown, answer reveal, mixed Audio Library cues, and a unique colorful question thumbnail. When YouTube upload is enabled, the app uploads both the full episode and the Short as Made for Kids and adds them to the public puzzle playlist. The Short links back to its full episode in the description. If YouTube does not accept a custom Short thumbnail, the video still starts with the same generated artwork; the app displays a warning and offers a thumbnail retry.

Puzzle videos and Shorts use edited YouTube Audio Library material from `assets/sounds/processed/`: a crossfaded and limited game-show music bed, short intro/outro phrases, a restrained excerpt of Tick Tock during the end of the countdown, and a trimmed Magic Chime for question and answer moments. The same sound palette is available to Word Games, with an additional Game Show phrase for the bonus round. Cues are mixed at conservative levels with fades instead of layering the previous synthetic beeps and applause. The edit points, source titles, intended event mapping, and processing are documented in `assets/sounds/processed/README.md`. Check each source track's Audio Library listing and include any required attribution in the YouTube description.

JPG/JPEG/PNG backgrounds can be placed directly in `assets/` or in `assets/backgrounds/`; both locations are searched by the video service. Backgrounds are resized to cover the 1280x720 frame. If none are available, the app uses generated colorful backgrounds. Put `Poppins-Bold.ttf` and `Poppins-SemiBold.ttf` in `assets/fonts/` for offline font use. When they're not present and no suitable system font is installed, the renderer downloads and caches those two fonts from the public HBD_Songs repository under `generated/fonts/`; it fails with a clear error rather than rendering with tiny default lettering if the font cannot be loaded.

## YouTube playlist

When YouTube upload is enabled, each new full puzzle video and its Short are automatically added to the public **Kidz_Puzzels - Puzzle Videos** playlist. The app creates the playlist on first use and avoids adding the same video twice. Existing channel videos are not imported.

Playlist management requires the YouTube OAuth client to be authorized for both `https://www.googleapis.com/auth/youtube.upload` and `https://www.googleapis.com/auth/youtube`. Update the OAuth consent flow to request both scopes and replace `YOUTUBE_REFRESH_TOKEN` in Streamlit secrets with a newly authorized refresh token. The existing upload-only token cannot manage playlists. If playlist insertion fails after an upload, the video remains uploaded and the app offers a retry action.

## Troubleshooting Streamlit Cloud imports

If Streamlit reports that `add_video_to_puzzle_playlist` cannot be imported, deploy the latest commit from the `main` branch, then use **Manage app → Reboot app** to refresh cached Python modules. Playlist integration is loaded only after a successful upload, so a stale playlist module no longer prevents the rest of the app from starting.

## YouTube API setup

YouTube Data API v3 must be enabled in the same Google Cloud project that owns the OAuth client ID and secret configured above. In Google Cloud Console, open **APIs & Services → Library**, search for **YouTube Data API v3**, and enable it. If an upload reports `accessNotConfigured`, verify the project matches the OAuth client and wait a few minutes after enabling the API before retrying. The rendered MP4 remains available to download, and the app provides a **Retry YouTube upload** action so you do not need to render the video again.

## Deployment notes

Configure the Google Sheets service account, YouTube OAuth refresh token, and SMTP app password as Streamlit secrets; do not commit credentials. Test with YouTube upload disabled first. Google/YouTube account upload limits still apply.
