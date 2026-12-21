#!/usr/bin/env python3
import re
import subprocess
import sys
from pathlib import Path
import requests

# Kanallar: "url" yerinə birbaşa link VƏ YA "ytsearch5:Kanal adı canlı" yaza bilərsən
CHANNELS = [
    {"name": "Biznes TV", "url": "https://www.youtube.com/live/olB4TNoVeyc"},
    {"name": "Qafqaz TV", "url": "ytsearch5:Qafqaz TV canlı"},
]

BIZNES_OUTPUT = Path("biznes-tv.m3u")
MAIN_PLAYLIST = Path("playlist.m3u")
COOKIES = Path("cookies.txt")


def prepare_cookies():
    if not COOKIES.exists():
        return False
    raw = COOKIES.read_text(encoding="utf-8", errors="ignore").strip()
    if not raw:
        return False
    if raw.startswith("# Netscape") or raw.startswith("# HTTP Cookie"):
        return True
    lines = ["# Netscape HTTP Cookie File"]
    for part in raw.split(";"):
        part = part.strip()
        if "=" in part:
            name, val = part.split("=", 1)
            lines.append(f".youtube.com\tTRUE\t/\tTRUE\t1800000000\t{name.strip()}\t{val.strip()}")
    if len(lines) > 1:
        COOKIES.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return True
    return False


def fetch_stream_url(yt_query, has_cookies):
    cmd = [
        "yt-dlp",
        "--no-warnings",
        "--js-runtimes", "deno",
        "--extractor-args", "youtube:player_client=web",
    ]
    if yt_query.startswith("ytsearch"):
        cmd.extend(["--match-filter", "is_live"])
    if has_cookies:
        cmd.extend(["--cookies", str(COOKIES)])
    cmd.extend(["-g", yt_query])

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    urls = [
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip().startswith(("https://", "http://"))
    ]
    if result.returncode != 0 or not urls:
        return None, result.stderr[-1000:] or "Canlı yayım tapılmadı"

    stream_url = urls[0]
    try:
        resp = requests.get(stream_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=25)
        resp.raise_for_status()
        if "#EXTM3U" not in resp.text[:500]:
            return None, "M3U8 təsdiqlənmədi"
    except Exception as exc:
        return None, str(exc)

    return stream_url, None


def update_playlist_channel(lines, channel_name, stream_url):
    new_lines = []
    updated = False
    i = 0
    target_norm = re.sub(r"\s+", " ", channel_name.lower()).strip()

    while i < len(lines):
        line = lines[i]
        if line.startswith("#EXTINF:"):
            comma_idx = line.find(",")
            ch_name = line[comma_idx + 1:].strip() if comma_idx != -1 else ""
            if re.sub(r"\s+", " ", ch_name.lower()).strip() == target_norm:
                new_lines.append(line)
                i += 1
                while i < len(lines) and lines[i].startswith("#") and not lines[i].startswith("#EXTINF:"):
                    new_lines.append(lines[i])
                    i += 1
                new_lines.append(stream_url)
                if i < len(lines) and not lines[i].startswith("#"):
                    i += 1
                updated = True
                continue
        new_lines.append(line)
        i += 1

    if not updated:
        if new_lines and new_lines[-1].strip() != "":
            new_lines.append("")
        new_lines.append(f"#EXTINF:-1,{channel_name}")
        new_lines.append(stream_url)

    return new_lines


def main():
    has_cookies = prepare_cookies()
    if MAIN_PLAYLIST.exists():
        lines = MAIN_PLAYLIST.read_text(encoding="utf-8", errors="ignore").splitlines()
    else:
        lines = ["#EXTM3U"]

    success_count = 0
    for ch in CHANNELS:
        name = ch["name"]
        yt_query = ch["url"]
        stream_url, err = fetch_stream_url(yt_query, has_cookies)
        if not stream_url:
            print(f"[XƏTA] {name}: {err}")
            continue

        lines = update_playlist_channel(lines, name, stream_url)
        success_count += 1
        print(f"[OK] {name} yeniləndi.")

        if name.lower() == "biznes tv":
            BIZNES_OUTPUT.write_text(f"#EXTM3U\n#EXTINF:-1,{name}\n{stream_url}\n", encoding="utf-8")

    if success_count == 0:
        return 1

    MAIN_PLAYLIST.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
