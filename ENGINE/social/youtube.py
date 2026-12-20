"""YouTube Shorts upload via the YouTube Data API v3 (official google-api-python-client).

One-time setup: put the OAuth client file from Google Cloud Console (type "Desktop app") at
SECRETS/youtube_client_secret.json, then run `python ENGINE/publish.py youtube-auth` on a machine
with a browser. It saves SECRETS/youtube_token.json (a refresh token), which the server reuses.

Quota: 10,000 units/day by default; an upload costs 1,600 and a comment 50.
Note: until the Google Cloud project passes YouTube's API audit, uploads are forced to private.
"""
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from .package import SECRETS

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",  # needed to post the comment
]
# Read-only YouTube Analytics (watch time, % viewed, retention), owner 20 Dec 2026. Asked for at sign-in only:
# posting loads the token with whatever it was granted, so an older login without it keeps posting.
ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
CLIENT_FILE = SECRETS / "youtube_client_secret.json"
TOKEN_FILE = SECRETS / "youtube_token.json"
CATEGORY_EDUCATION = "27"


def authorize():
    """Interactive, one-time: opens a browser to sign in to the channel's Google account."""
    if not CLIENT_FILE.exists():
        raise FileNotFoundError(f"Put the Google OAuth client file at {CLIENT_FILE} first")
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), SCOPES + [ANALYTICS_SCOPE])
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    TOKEN_FILE.parent.mkdir(exist_ok=True)
    TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    print(f"Saved YouTube login to {TOKEN_FILE}")


def _creds():
    if not TOKEN_FILE.exists():
        raise FileNotFoundError(f"No YouTube login at {TOKEN_FILE}; run: python ENGINE/publish.py youtube-auth")
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))  # the scopes the login was granted
    if not creds.valid:
        creds.refresh(Request())
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return creds


def _client():
    return build("youtube", "v3", credentials=_creds(), cache_discovery=False)


def has_analytics() -> bool:
    return ANALYTICS_SCOPE in (_creds().scopes or [])


def analytics_client():
    """YouTube Analytics API v2. Needs a login made after 20 Dec 2026 (youtube-auth asks for it)."""
    if not has_analytics():
        raise PermissionError("The saved YouTube login has no Analytics permission: run "
                              "python ENGINE/publish.py youtube-auth again on a machine with a browser, "
                              "then copy SECRETS/youtube_token.json to the server")
    return build("youtubeAnalytics", "v2", credentials=_creds(), cache_discovery=False)


def whoami() -> dict:
    """The channel the saved login posts to (also proves the refresh token works)."""
    items = _client().channels().list(part="snippet,status", mine=True).execute().get("items", [])
    if not items:
        raise RuntimeError("This Google account has no YouTube channel")
    ch = items[0]
    return {"id": ch["id"], "title": ch["snippet"]["title"], "handle": ch["snippet"].get("customUrl", ""),
            "long_uploads": ch.get("status", {}).get("longUploadsStatus", "")}


def _clean(text: str) -> str:
    return text.replace("<", "").replace(">", "")  # YouTube rejects angle brackets in titles/descriptions


def _fit_title(title: str) -> str:
    title = _clean(title).strip()
    if len(title) <= 100:
        return title
    cut = title[:100].rsplit(" ", 1)[0]
    return cut.strip()


def _fit_tags(hashtags) -> list:
    tags, total = [], 0
    for h in hashtags:
        t = h.lstrip("#")
        if t and total + len(t) + 1 <= 450:
            tags.append(t)
            total += len(t) + 1
    return tags


def upload(video: Path, title: str, description: str, hashtags, privacy: str = "public") -> dict:
    yt = _client()
    body = {
        "snippet": {
            "title": _fit_title(title),
            "description": _clean(description)[:4900],
            "tags": _fit_tags(hashtags),
            "categoryId": CATEGORY_EDUCATION,
            "defaultLanguage": "en",
        },
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk()
    vid = response["id"]
    return {"id": vid, "url": f"https://youtube.com/shorts/{vid}",
            "privacy": response.get("status", {}).get("privacyStatus", privacy)}


def comment(video_id: str, text: str) -> str:
    """Posts a top-level comment. The API cannot pin it; pin it by hand in YouTube Studio."""
    yt = _client()
    body = {"snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": text}}}}
    return yt.commentThreads().insert(part="snippet", body=body).execute()["id"]
