"""Instagram Reels publishing via the Instagram Graph API (content publishing), using requests.

Needs (environment variables or .env):
  IG_USER_ID        Instagram professional account id
  IG_ACCESS_TOKEN   long-lived token with instagram_content_publish (expires ~60 days; refresh it)
  IG_GRAPH_VERSION  optional, default v23.0
  IG_GRAPH_HOST     optional, default graph.facebook.com (graph.instagram.com for "Instagram Login" apps)

Flow: create a REELS container -> upload the video (a public URL, or a direct resumable upload
from disk) -> wait until processing is FINISHED -> media_publish -> read the permalink.
"""
import time
from pathlib import Path

import requests


class InstagramError(RuntimeError):
    pass


class Instagram:
    def __init__(self, env: dict, need_user: bool = True):
        required = ("IG_USER_ID", "IG_ACCESS_TOKEN") if need_user else ("IG_ACCESS_TOKEN",)
        missing = [k for k in required if not env.get(k)]
        if missing:
            raise InstagramError(f"Missing {', '.join(missing)} (set them in the environment or .env)")
        self.user = env.get("IG_USER_ID", "")
        self._token = env["IG_ACCESS_TOKEN"]
        self.version = env.get("IG_GRAPH_VERSION", "v23.0")
        self.base = f"https://{env.get('IG_GRAPH_HOST', 'graph.facebook.com')}/{self.version}"

    # -- low level (the token goes in the body/header, never in a URL, so errors can't leak it) --
    def _check(self, r: requests.Response) -> dict:
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code >= 400 or "error" in data:
            err = data.get("error", {})
            raise InstagramError(f"HTTP {r.status_code}: {err.get('message', r.text[:300])} "
                                 f"(code {err.get('code')}, subcode {err.get('error_subcode')})")
        return data

    def _post(self, path: str, **params) -> dict:
        return self._check(requests.post(f"{self.base}/{path}", data={**params, "access_token": self._token}, timeout=60))

    def _get(self, path: str, **params) -> dict:
        return self._check(requests.get(f"{self.base}/{path}", params=params,
                                        headers={"Authorization": f"Bearer {self._token}"}, timeout=60))

    def whoami(self) -> dict:
        """Which account the token reaches. Instagram Login token (IGAA..): /me. Facebook token (EAA..): the IG user id."""
        if "graph.instagram.com" in self.base:
            return self._get("me", fields="user_id,username,account_type")
        if not self.user:
            raise InstagramError("Facebook-login token: set IG_USER_ID (the Instagram business account id) in .env")
        info = self._get(self.user, fields="id,username")
        return {"user_id": info.get("id"), "username": info.get("username"), "account_type": "professional"}

    # -- publishing --
    def publish_reel(self, video: Path, caption: str, video_url: str = None) -> dict:
        if video_url:
            container = self._post(f"{self.user}/media", media_type="REELS", video_url=video_url,
                                   caption=caption, share_to_feed="true")["id"]
        else:
            created = self._post(f"{self.user}/media", media_type="REELS", upload_type="resumable",
                                 caption=caption, share_to_feed="true")
            container = created["id"]
            data = video.read_bytes()
            # Use the upload address Instagram returns: a URL built with an older API version
            # fails with ProcessingFailedError (seen 4 Dec 2026: returned uri was v27.0).
            upload_url = created.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{self.version}/{container}"
            self._check(requests.post(
                upload_url,
                headers={"Authorization": f"OAuth {self._token}", "offset": "0", "file_size": str(len(data))},
                data=data, timeout=600))
        self._wait_until_ready(container)
        media_id = self._post(f"{self.user}/media_publish", creation_id=container)["id"]
        permalink = self._get(media_id, fields="permalink").get("permalink")
        return {"id": media_id, "url": permalink}

    def _wait_until_ready(self, container: str, timeout_s: int = 900):
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            info = self._get(container, fields="status_code,status")
            code = info.get("status_code")
            if code in ("FINISHED", "PUBLISHED"):
                return
            if code in ("ERROR", "EXPIRED"):
                raise InstagramError(f"Instagram could not process the video: {code} {info.get('status', '')}")
            time.sleep(10)
        raise InstagramError("Instagram is still processing after 15 minutes; check the account before retrying")

    def comment(self, media_id: str, text: str) -> str:
        """Posts a comment on the Reel. Pinning is not available through the API."""
        return self._post(f"{media_id}/comments", message=text)["id"]
