import argparse
import json
import mimetypes
import os
import re
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from db import init_db, save_clip, search_by_sframe

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER_ID = "1VI2s9AFr2mBmN4vzsyZEYPt0vh10woZp"
CLIPS_DIR = Path("clips")
TIME_PATTERN = re.compile(r"^\d{2,}:[0-5]\d$")


def get_credentials() -> Credentials:
    """Load cached OAuth credentials or run the local browser flow."""
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                "credentials.json", SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open("token.json", "w") as token:
            token.write(creds.to_json())

    return creds


def load_and_validate_metadata(clips_dir: Path) -> dict[str, list[dict]]:
    """Load clips_dir/metadata.json and validate files, timestamps, and sframes."""
    metadata_path = clips_dir / "metadata.json"
    if not metadata_path.is_file():
        raise FileNotFoundError(f"Metadata file not found: {metadata_path}")

    with metadata_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict) or not data:
        raise ValueError("metadata.json must be a non-empty JSON object mapping filenames to segments.")

    for filename, segments in data.items():
        file_path = clips_dir / filename
        if not file_path.is_file():
            raise FileNotFoundError(f"Clip listed in metadata.json does not exist: {file_path}")

        if not isinstance(segments, list) or not segments:
            raise ValueError(f"{filename}: value must be a non-empty list of segments.")

        for idx, seg in enumerate(segments, start=1):
            if not isinstance(seg, dict):
                raise ValueError(f"{filename} segment #{idx}: must be an object.")

            start_time = seg.get("start_time")
            end_time = seg.get("end_time")
            sframe = seg.get("sframe")

            if not isinstance(start_time, str) or not TIME_PATTERN.match(start_time):
                raise ValueError(f"{filename} segment #{idx}: invalid start_time {start_time!r} (expected MM:SS).")
            if not isinstance(end_time, str) or not TIME_PATTERN.match(end_time):
                raise ValueError(f"{filename} segment #{idx}: invalid end_time {end_time!r} (expected MM:SS).")
            if not isinstance(sframe, list) or not all(isinstance(s, str) for s in sframe):
                raise ValueError(f"{filename} segment #{idx}: sframe must be a list of strings.")

    return data


def upload_file(service, file_path: Path, folder_id: str) -> str | None:
    """Upload a single file to the target Google Drive folder and return its file ID."""
    mimetype = mimetypes.guess_type(file_path)[0] or "video/mp4"
    file_metadata = {"name": file_path.name, "parents": [folder_id]}
    media = MediaFileUpload(str(file_path), mimetype=mimetype, resumable=True)

    try:
        uploaded = (
            service.files()
            .create(body=file_metadata, media_body=media, fields="id")
            .execute()
        )
        return uploaded.get("id")
    except HttpError as error:
        print(f"Failed to upload {file_path.name}: {error}")
        return None


def upload_clips(clips_dir: Path = CLIPS_DIR, folder_id: str = FOLDER_ID) -> None:
    """Validate metadata.json, upload all clips to Drive, and record them in SQLite."""
    metadata = load_and_validate_metadata(clips_dir)
    init_db()

    creds = get_credentials()
    service = build("drive", "v3", credentials=creds)

    total = len(metadata)
    for idx, (filename, segments) in enumerate(metadata.items(), start=1):
        file_path = clips_dir / filename
        print(f"[{idx}/{total}] Uploading {filename}...")
        file_id = upload_file(service, file_path, folder_id)

        if file_id:
            save_clip(file_id, segments)
            print(f"  -> Uploaded (ID: {file_id}) and saved {len(segments)} segment(s) to SQLite.")
        else:
            print(f"  -> Skipped saving {filename} to SQLite due to upload error.")


def search_clips(tag: str) -> None:
    """Search SQLite for segments matching an sframe tag."""
    init_db()
    results = search_by_sframe(tag)
    if not results:
        print(f"No clips found for sframe: {tag!r}")
        return

    print(f"Found {len(results)} matching segment(s) for {tag!r}:")
    for row in results:
        drive_id = row["drive_file_id"]
        print(
            f"  - {row['start_time']} -> {row['end_time']} | "
            f"ID: {drive_id} | https://drive.google.com/file/d/{drive_id}/view"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload clips to Google Drive and search metadata in SQLite.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    upload_parser = subparsers.add_parser("upload", help="Upload clips listed in metadata.json to Drive")
    upload_parser.add_argument(
        "--dir",
        type=Path,
        default=CLIPS_DIR,
        help="Path to the clips folder containing metadata.json (default: clips)",
    )

    search_parser = subparsers.add_parser("search", help="Search clips by sframe tag")
    search_parser.add_argument("sframe", help="Special frame keyword to search for (e.g. lava)")

    args = parser.parse_args()
    if args.command == "upload":
        upload_clips(clips_dir=args.dir)
    elif args.command == "search":
        search_clips(args.sframe)


if __name__ == "__main__":
    main()
