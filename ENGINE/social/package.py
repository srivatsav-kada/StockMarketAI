"""Load what gets posted: the rendered video plus the publishing file the owner reviewed.

The text posted is exactly what is in V2/10_PUBLISHING/<slot>_v2.md (title, YouTube description,
Instagram caption, pinned comment, status), so what the human approved is what goes out.
Secrets come from environment variables, falling back to a git-ignored .env file at the repo root.
"""
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECRETS = ROOT / "SECRETS"


def load_env() -> dict:
    env = {}
    dotenv = ROOT / ".env"
    if dotenv.exists():
        for line in dotenv.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    env.update(os.environ)  # real environment variables win (AWS Secrets Manager on the server)
    return env


def day_dir(date_str: str) -> Path:
    d = datetime.strptime(date_str, "%Y-%m-%d")
    return ROOT / "DAILY_PRODUCTION" / str(d.year) / f"{d.month:02d}_{d.strftime('%B')}" / date_str


@dataclass
class PostPackage:
    date: str
    slot: str
    video: Path
    publishing_md: Path
    posted_log: Path
    title: str
    youtube_description: str
    instagram_caption: str
    pinned_comment: str
    hashtags: list
    status: str

    @property
    def blocked_reason(self):
        """Statuses that must not be posted without an explicit human override."""
        s = self.status.upper()
        if s.startswith("HOLD"):
            return f"status is HOLD ({self.status})"
        if s.startswith("PREVIEW"):
            return f"status is PREVIEW ONLY ({self.status})"
        return None


def _sections(md: str) -> dict:
    out, current, buf = {}, None, []
    for line in md.splitlines():
        if line.startswith("## "):
            if current:
                out[current] = "\n".join(buf).strip()
            current, buf = line[3:].strip().lower(), []
        elif current:
            buf.append(line)
    if current:
        out[current] = "\n".join(buf).strip()
    return out


def load(date_str: str, slot: str, version: str = "v2") -> PostPackage:
    base = day_dir(date_str) / version.upper()
    video = base / "08_RENDERED_VIDEOS" / f"{slot}_{version}.mp4"
    md_path = base / "10_PUBLISHING" / f"{slot}_{version}.md"
    if not md_path.exists():
        raise FileNotFoundError(f"No publishing file: {md_path}")
    md = md_path.read_text(encoding="utf-8")
    title = next((l[2:].strip() for l in md.splitlines() if l.startswith("# ")), "")
    sec = _sections(md)
    pinned = next((v for k, v in sec.items() if k.startswith("pinned comment")), "")
    hashtags = re.findall(r"#\w+", sec.get("hashtags", ""))
    return PostPackage(
        date=date_str, slot=slot, video=video, publishing_md=md_path,
        posted_log=base / "10_PUBLISHING" / f"{slot}_{version}_posted.json",
        title=title, youtube_description=sec.get("youtube description", ""),
        instagram_caption=sec.get("instagram caption", ""), pinned_comment=pinned,
        hashtags=hashtags, status=sec.get("status", "").strip(),
    )
