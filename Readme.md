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

## Video format and assets

After loading questions, use the prominent **Create 10-question video** button above the question table. The episode begins and ends with a friendly title slide; each question displays three large choices and a 10-second animated countdown, followed by a highlighted correct answer. Rendered video is H.264 MP4, 1280x720, 24 fps. Each episode requires at least 10 questions in the selected category (or ten across all categories).

JPG/JPEG/PNG backgrounds can be placed directly in `assets/` or in `assets/backgrounds/`; both locations are searched by the video service. Backgrounds are resized to cover the 1280x720 frame. If none are available, the app uses generated pastel backgrounds. Optional fonts are read from `assets/fonts/`.

## YouTube API setup

YouTube Data API v3 must be enabled in the same Google Cloud project that owns the OAuth client ID and secret configured above. In Google Cloud Console, open **APIs & Services → Library**, search for **YouTube Data API v3**, and enable it. If an upload reports `accessNotConfigured`, verify the project matches the OAuth client and wait a few minutes after enabling the API before retrying. The rendered MP4 remains available to download, and the app provides a **Retry YouTube upload** action so you do not need to render the video again.

## Deployment notes

Configure the Google Sheets service account, YouTube OAuth refresh token, and SMTP app password as Streamlit secrets; do not commit credentials. Test with YouTube upload disabled first. Google/YouTube account upload limits still apply.
