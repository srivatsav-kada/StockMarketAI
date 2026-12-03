"""Post a finished short to YouTube and/or Instagram, only after a human approves it.

  python ENGINE/publish.py youtube-auth                      one-time YouTube sign-in (opens a browser)
  python ENGINE/publish.py youtube-check                     checks the YouTube login, prints the channel
  python ENGINE/publish.py instagram-check                  checks the Instagram token, prints the account id
  python ENGINE/publish.py <date> <slot>                      preview only: shows what would be posted
  python ENGINE/publish.py <date> <slot> --approve            post to both platforms
      --youtube / --instagram     only that platform
      --privacy=public|unlisted|private   YouTube visibility (default public)
      --video-url=https://...     public URL for Instagram (e.g. S3 presigned); default uploads from disk
      --no-comment                skip posting the pinned-comment text
      --override-status           post even if status is HOLD / PREVIEW ONLY (a deliberate human decision)
      --force                     post again to a platform that already has this video

Rules (CLAUDE.md): nothing is published without human approval, so nothing posts without --approve.
HOLD (levels, pending SEBI/legal review) and PREVIEW ONLY (data problems) are refused unless overridden.
Each success is written to <slot>_v2_posted.json at once, so a re-run never double-posts.
"""
import json
import sys
from datetime import datetime, timedelta, timezone

from social import package

IST = timezone(timedelta(hours=5, minutes=30))
IG_CAPTION_MAX, IG_HASHTAG_MAX = 2200, 30


def _flag(name):
    return f"--{name}" in sys.argv


def _opt(name, default=None):
    return next((a.split("=", 1)[1] for a in sys.argv if a.startswith(f"--{name}=")), default)


def _problems(pkg, platforms):
    probs = []
    if not pkg.video.exists():
        probs.append(f"video not found: {pkg.video}")
    if "youtube" in platforms:
        if not pkg.title:
            probs.append("no title (# line) in the publishing file")
        if not pkg.youtube_description:
            probs.append("no '## YouTube description' section")
    if "instagram" in platforms:
        cap = pkg.instagram_caption
        if not cap:
            probs.append("no '## Instagram caption' section")
        elif len(cap) > IG_CAPTION_MAX:
            probs.append(f"Instagram caption is {len(cap)} chars (max {IG_CAPTION_MAX})")
        elif cap.count("#") > IG_HASHTAG_MAX:
            probs.append(f"Instagram caption has more than {IG_HASHTAG_MAX} hashtags")
    return probs


def _log_load(pkg):
    return json.loads(pkg.posted_log.read_text(encoding="utf-8")) if pkg.posted_log.exists() else {}


def _log_save(pkg, log):
    pkg.posted_log.write_text(json.dumps(log, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args[:1] == ["youtube-auth"]:
        from social import youtube
        youtube.authorize()
        return 0
    if args[:1] == ["youtube-check"]:
        from social import youtube
        import json as _json
        ch = youtube.whoami()
        tok = _json.loads(youtube.TOKEN_FILE.read_text(encoding="utf-8"))
        print(f"Login OK: {ch['title']} {ch['handle']} (channel {ch['id']}), "
              f"refresh token {'saved' if tok.get('refresh_token') else 'MISSING: run youtube-auth again'}")
        return 0
    if args[:1] == ["instagram-check"]:
        from social.instagram import Instagram
        env = package.load_env()
        me = Instagram(env, need_user=False).whoami()
        print(f"Token OK: @{me.get('username')} ({me.get('account_type')}), user id {me.get('user_id')}")
        if env.get("IG_USER_ID") != str(me.get("user_id")):
            print(f"Put this in .env:  IG_USER_ID={me.get('user_id')}")
        return 0
    if len(args) < 2:
        print(__doc__)
        return 1
    date_str, slot = args[0], args[1]
    platforms = [p for p in ("youtube", "instagram") if _flag(p)] or ["youtube", "instagram"]
    pkg = package.load(date_str, slot)

    print(f"Video:    {pkg.video} ({'found' if pkg.video.exists() else 'MISSING'})")
    print(f"Status:   {pkg.status or '(none)'}")
    print(f"Title:    {pkg.title}")
    print(f"Targets:  {', '.join(platforms)}")
    print(f"Comment:  {'(none)' if not pkg.pinned_comment or _flag('no-comment') else pkg.pinned_comment.splitlines()[0] + ' ...'}")

    probs = _problems(pkg, platforms)
    if probs:
        print("BLOCKED: " + "; ".join(probs))
        return 2
    if pkg.blocked_reason and not _flag("override-status"):
        print(f"BLOCKED: {pkg.blocked_reason}. Nothing posted. "
              "Only a human decision can release it: re-run with --override-status.")
        return 2
    if not _flag("approve"):
        print("PREVIEW ONLY: nothing posted. Watch the video, then re-run with --approve to post.")
        return 0

    log = _log_load(pkg)
    failures = []
    for platform in platforms:
        if platform in log and not _flag("force"):
            print(f"{platform}: already posted at {log[platform].get('posted_at')} -> {log[platform].get('url')} (use --force to post again)")
            continue
        try:
            if platform == "youtube":
                from social import youtube
                result = youtube.upload(pkg.video, pkg.title, pkg.youtube_description, pkg.hashtags,
                                        privacy=_opt("privacy", "public"))
                post_comment = lambda text: youtube.comment(result["id"], text)
            else:
                from social.instagram import Instagram
                ig = Instagram(package.load_env())
                result = ig.publish_reel(pkg.video, pkg.instagram_caption, video_url=_opt("video-url"))
                post_comment = lambda text: ig.comment(result["id"], text)
            result["posted_at"] = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
            log[platform] = result
            _log_save(pkg, log)  # save before anything else can fail
            print(f"{platform}: POSTED -> {result.get('url')}" + (f" ({result['privacy']})" if result.get("privacy") else ""))
            if pkg.pinned_comment and not _flag("no-comment"):
                try:
                    log[platform]["comment_id"] = post_comment(pkg.pinned_comment)
                    _log_save(pkg, log)
                    print(f"{platform}: comment posted (pin it by hand; the API can't pin)")
                except Exception as e:  # a missing comment never undoes a post
                    print(f"{platform}: WARN comment not posted: {e}")
        except Exception as e:
            failures.append(platform)
            print(f"{platform}: FAILED: {e}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
