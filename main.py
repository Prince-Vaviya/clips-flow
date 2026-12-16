import os
import google.auth
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/drive.file"]

def get_credentials():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
        # If there are no (valid) credentials available, let the user log in.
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


def upload_file():
    creds = get_credentials()
    FOLDER_ID = "1VI2s9AFr2mBmN4vzsyZEYPt0vh10woZp"
    FILE_NAME = "clip1.mp4"
    CONTENT_TYPE = "video/mp4"


    try:
        service = build("drive", "v3", credentials=creds)
        file_metadata = {"name": FILE_NAME, "parents":[FOLDER_ID]}
        media = MediaFileUpload(FILE_NAME, mimetype = CONTENT_TYPE)

        file = (
            service.files()
            .create(body=file_metadata, media_body=media, fields="id")
            .execute()
        )
        print(f'File ID: {file.get("id")}')

    except HttpError as error:
        print(f"An error occurred: {error}")
        file = None

    return file.get("id") if file else None

if __name__ == "__main__":
    upload_file()
