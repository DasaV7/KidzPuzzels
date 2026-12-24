from urllib.parse import parse_qs, urlparse

import streamlit as st
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]
PLAYLIST_TITLE = "Kidz_Puzzels - Puzzle Videos"
PLAYLIST_DESCRIPTION = "Fun, family-friendly puzzle videos from the Kidz_Puzzels channel."
WORD_GAME_PLAYLIST_TITLE = "Kidz_Puzzels - Word Games"
WORD_GAME_PLAYLIST_DESCRIPTION = "Riddles, word scrambles, and bonus rounds for ages 8-10 from Kidz_Puzzels."
WORD_GAME_TAGS = ["word game", "word puzzles for kids", "riddles for kids", "word scramble", "guess the word",
                  "kids quiz", "ages 8-10"]


def get_youtube_service():
    """Use the channel's refresh-token credentials for uploads and playlist management."""
    try:
        creds = Credentials(
            token=None,
            refresh_token=st.secrets["YOUTUBE_REFRESH_TOKEN"],
            token_uri="https://oauth2.googleapis.com/token",
            client_id=st.secrets["YOUTUBE_CLIENT_ID"],
            client_secret=st.secrets["YOUTUBE_CLIENT_SECRET"],
            scopes=SCOPES,
        )
        if not creds.valid:
            creds.refresh(Request())
        return build("youtube", "v3", credentials=creds)
    except Exception as exc:
        raise RuntimeError(f"Could not authenticate with YouTube: {exc}") from exc


def upload_video(video_path: str, title: str, description: str = "", tags=None) -> str:
    """Upload a puzzle video; audience setting is explicitly marked Made for Kids."""
    try:
        youtube = get_youtube_service()
        body = {
            "snippet": {
                "title": title[:100],
                "description": description,
                "tags": tags or ["kids quiz", "puzzles for kids", "preschool learning", "fun quiz", "animals", "colours", "shapes"],
                "categoryId": "27",
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": True,
            },
        }
        media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True, chunksize=5 * 1024 * 1024)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        response = None
        while response is None:
            _, response = request.next_chunk()
        return f"https://www.youtube.com/watch?v={response['id']}"
    except Exception as exc:
        raise RuntimeError(f"YouTube upload failed: {exc}") from exc


def upload_short(video_path: str, title: str, description: str = "") -> str:
    """Upload a vertical puzzle Short with the channel's Made for Kids setting."""
    try:
        youtube = get_youtube_service()
        short_title = title[:91]
        if "#Shorts" not in short_title:
            short_title = f"{short_title.rstrip()} #Shorts"[:100]
        body = {
            "snippet": {
                "title": short_title,
                "description": description,
                "tags": ["Shorts", "kids quiz", "puzzles for kids", "preschool learning", "Kidz_Puzzels"],
                "categoryId": "27",
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": True,
            },
        }
        media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True, chunksize=5 * 1024 * 1024)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        response = None
        while response is None:
            _, response = request.next_chunk()
        return f"https://www.youtube.com/watch?v={response['id']}"
    except Exception as exc:
        raise RuntimeError(f"YouTube Short upload failed: {exc}") from exc


def set_video_thumbnail(video_url: str, thumbnail_path: str) -> None:
    """Set a generated custom thumbnail for an uploaded video or Short."""
    video_id = parse_qs(urlparse(video_url).query).get("v", [None])[0]
    if not video_id:
        raise ValueError("Could not find a YouTube video ID in the uploaded video URL.")
    try:
        youtube = get_youtube_service()
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(thumbnail_path, mimetype="image/jpeg"),
        ).execute()
    except Exception as exc:
        raise RuntimeError(f"Could not set the generated YouTube thumbnail: {exc}") from exc


def _get_or_create_puzzle_playlist(youtube, title: str = PLAYLIST_TITLE,
                                   description: str = PLAYLIST_DESCRIPTION) -> str:
    page_token = None
    while True:
        response = youtube.playlists().list(
            part="snippet,status",
            mine=True,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        for playlist in response.get("items", []):
            if playlist.get("snippet", {}).get("title") == title:
                playlist_id = playlist["id"]
                if playlist.get("status", {}).get("privacyStatus") != "public":
                    youtube.playlists().update(
                        part="status",
                        body={"id": playlist_id, "status": {"privacyStatus": "public"}},
                    ).execute()
                return playlist_id
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    response = youtube.playlists().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": title,
                "description": description,
            },
            "status": {"privacyStatus": "public"},
        },
    ).execute()
    return response["id"]


def _playlist_contains_video(youtube, playlist_id: str, video_id: str) -> bool:
    page_token = None
    while True:
        response = youtube.playlistItems().list(
            part="contentDetails",
            playlistId=playlist_id,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        if any(item.get("contentDetails", {}).get("videoId") == video_id
               for item in response.get("items", [])):
            return True
        page_token = response.get("nextPageToken")
        if not page_token:
            return False


def add_video_to_puzzle_playlist(video_url: str, playlist_title: str = PLAYLIST_TITLE,
                                 playlist_description: str = PLAYLIST_DESCRIPTION) -> str:
    """Ensure the public channel playlist exists and add this upload only once."""
    video_id = parse_qs(urlparse(video_url).query).get("v", [None])[0]
    if not video_id:
        raise ValueError("Could not find a YouTube video ID in the uploaded video URL.")
    try:
        youtube = get_youtube_service()
        playlist_id = _get_or_create_puzzle_playlist(youtube, playlist_title, playlist_description)
        if not _playlist_contains_video(youtube, playlist_id, video_id):
            youtube.playlistItems().insert(
                part="snippet",
                body={
                    "snippet": {
                        "playlistId": playlist_id,
                        "resourceId": {"kind": "youtube#video", "videoId": video_id},
                    }
                },
            ).execute()
        return f"https://www.youtube.com/playlist?list={playlist_id}"
    except Exception as exc:
        raise RuntimeError(f"Could not add the uploaded video to the {playlist_title} playlist: {exc}") from exc
