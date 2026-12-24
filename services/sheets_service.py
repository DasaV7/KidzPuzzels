import json

import gspread
import streamlit as st
from google.oauth2.service_account import Credentials

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
]
REQUIRED_HEADERS = ["Question", "OptionA", "OptionB", "OptionC", "Correct", "Category"]
DEFAULT_SPREADSHEET_NAME = "Birthday Video Names"
DEFAULT_WORKSHEET_NAME = "Puzzels"
DEFAULT_WORD_GAME_WORKSHEET_NAME = "WordGame"
WORD_GAME_HEADERS = ["Word", "Category", "Difficulty", "Clue1", "Clue2", "Clue3", "ScrambledWord", "FunFact"]
WORD_GAME_REQUIRED = ["Word", "Category", "Difficulty"]
# Accepted spellings of each WordGame column header (compared without case, spaces, or punctuation).
WORD_GAME_ALIASES = {
    "Word": ("word", "answer"),
    "Category": ("category",),
    "Difficulty": ("difficulty", "level", "levels"),
    "Clue1": ("clue1", "clue01", "hint1"),
    "Clue2": ("clue2", "clue02", "hint2"),
    "Clue3": ("clue3", "clue03", "hint3"),
    "ScrambledWord": ("scrambledword", "scrambled", "scramble"),
    "FunFact": ("funfact", "fact"),
}


def get_sheets_client():
    """Connect using the same [sheets].service_account secret pattern as HBD_Songs."""
    try:
        raw = st.secrets["sheets"]["service_account"]
        if isinstance(raw, str):
            info = json.loads(raw)
        elif isinstance(raw, dict):
            info = dict(raw)
        else:
            info = {key: raw[key] for key in raw}
        if isinstance(info.get("private_key"), str):
            info["private_key"] = info["private_key"].replace("\\n", "\n").strip()
        credentials = Credentials.from_service_account_info(info, scopes=SCOPES)
        return gspread.authorize(credentials)
    except Exception as exc:
        raise RuntimeError(f"Could not connect to Google Sheets: {exc}") from exc


def get_questions(worksheet_name=None):
    """Read and validate question rows from the configured Google spreadsheet."""
    try:
        sheets_config = st.secrets["sheets"]
        spreadsheet_id = str(sheets_config.get("spreadsheet_id", "")).strip()
        spreadsheet_name = str(
            sheets_config.get("spreadsheet_name", DEFAULT_SPREADSHEET_NAME)
        ).strip()
        worksheet_name = worksheet_name or sheets_config.get(
            "questions_worksheet", DEFAULT_WORKSHEET_NAME
        )
        client = get_sheets_client()
        spreadsheet = (
            client.open_by_key(spreadsheet_id)
            if spreadsheet_id
            else client.open(spreadsheet_name)
        )
        worksheet = spreadsheet.worksheet(worksheet_name)
        rows = worksheet.get_all_records()
    except Exception as exc:
        raise RuntimeError(f"Could not read puzzle questions from Google Sheets: {exc}") from exc

    if not rows:
        raise ValueError(f"The '{worksheet_name}' worksheet has no question rows.")
    headers = [str(header).strip() for header in rows[0].keys()]
    missing_headers = [header for header in REQUIRED_HEADERS if header not in headers]
    if missing_headers:
        raise ValueError("Missing Google Sheet columns: " + ", ".join(missing_headers))
    clean_rows = []
    for row_number, raw in enumerate(rows, start=2):
        row = {key: str(raw.get(key, "")).strip() for key in REQUIRED_HEADERS}
        if not any(row.values()):
            continue
        missing_values = [key for key, value in row.items() if not value]
        if missing_values:
            raise ValueError(f"Sheet row {row_number} has empty values in: {', '.join(missing_values)}")
        choices = [row[key].casefold() for key in ("OptionA", "OptionB", "OptionC")]
        if len(set(choices)) != 3:
            raise ValueError(f"Sheet row {row_number} must have three distinct answer options.")
        if row["Correct"].casefold() not in choices:
            raise ValueError(f"Sheet row {row_number}: Correct must match one of the three options.")
        clean_rows.append(row)
    if len(clean_rows) < 10:
        raise ValueError(f"At least 10 valid questions are required; found {len(clean_rows)}.")
    return clean_rows


def _normalize_header(header) -> str:
    return "".join(char for char in str(header).casefold() if char.isalnum())


def get_word_game_rows(worksheet_name=None):
    """Read word-game rows (Word, Category, Difficulty, Clue1-3, ScrambledWord, FunFact) from the "WordGame" sheet."""
    try:
        sheets_config = st.secrets["sheets"]
        spreadsheet_id = str(sheets_config.get("spreadsheet_id", "")).strip()
        spreadsheet_name = str(sheets_config.get("spreadsheet_name", DEFAULT_SPREADSHEET_NAME)).strip()
        worksheet_name = worksheet_name or sheets_config.get(
            "word_game_worksheet", DEFAULT_WORD_GAME_WORKSHEET_NAME
        )
        client = get_sheets_client()
        spreadsheet = (
            client.open_by_key(spreadsheet_id) if spreadsheet_id else client.open(spreadsheet_name)
        )
        rows = spreadsheet.worksheet(worksheet_name).get_all_records()
    except Exception as exc:
        raise RuntimeError(f"Could not read word game rows from Google Sheets: {exc}") from exc
    return parse_word_game_rows(rows, worksheet_name)


def parse_word_game_rows(rows, worksheet_name=DEFAULT_WORD_GAME_WORKSHEET_NAME):
    """Return rows keyed by WORD_GAME_HEADERS; blank optional cells stay empty (rows are filtered per round type)."""
    if not rows:
        raise ValueError(f"The '{worksheet_name}' worksheet has no word rows.")
    by_normalized = {_normalize_header(header): header for header in rows[0].keys()}
    column_for = {}
    for header, aliases in WORD_GAME_ALIASES.items():
        match = next((by_normalized[alias] for alias in aliases if alias in by_normalized), None)
        if match is not None:
            column_for[header] = match
    missing_headers = [header for header in WORD_GAME_HEADERS if header not in column_for]
    if missing_headers:
        raise ValueError("Missing WordGame sheet columns: " + ", ".join(missing_headers))

    clean_rows = []
    for row_number, raw in enumerate(rows, start=2):
        row = {header: str(raw.get(column_for[header], "")).strip() for header in WORD_GAME_HEADERS}
        if not any(row.values()):
            continue
        missing_values = [key for key in WORD_GAME_REQUIRED if not row[key]]
        if missing_values:
            raise ValueError(f"WordGame row {row_number} has empty values in: {', '.join(missing_values)}")
        clean_rows.append(row)
    return clean_rows
