#!/usr/bin/env python3
import re
import subprocess
import sys
from pathlib import Path
import requests

LIVE_URL = "https://www.youtube.com/live/olB4TNoVeyc"
OUTPUT = Path("biznes-tv.m3u")
MAIN_PLAYLIST = Path("playlist.m3u")
COOKIES = Path("cookies.txt")
CHANNEL_NAME = "Biznes TV"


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


def update_main_playlist(stream_url):
    if not MAIN_PLAYLIST.exists():
        MAIN_PLAYLIST.write_text(
            f"#EXTM3U\n#EXTINF:-1,{CHANNEL_NAME}\n{stream_url}\n",
            encoding="utf-8",
        )
        return

    lines = MAIN_PLAYLIST.read_text(encoding="utf-8", errors="ignore").splitlines()
    new_lines = []
    updated = False
    i = 0

    while i < len(lines):
        line = lines[i]
        if line.startswith("#EXTINF:"):
            comma_idx = line.find(",")
            ch_name = line[comma_idx + 1:].strip() if comma_idx != -1 else ""
            if re.sub(r"\s+", " ", ch_name.lower()) == CHANNEL_NAME.lower():
                new_lines.append(line)
                i += 1
                # Arada #EXTVLCOPT və ya #KODIPROP varsa onları da qoru
                while i < len(lines) and lines[i].startswith("#") and not lines[i].startswith("#EXTINF:"):
                    new_lines.append(lines[i])
                    i += 1
                # Köhnə URL-i yeni URL ilə əvəz et
                new_lines.append(stream_url)
                if i < len(lines) and not lines[i].startswith("#"):
                    i += 1
                updated = True
                continue
        new_lines.append(line)
        i += 1

    # Əgər playlist.m3u-da hələ Biznes TV yoxdursa, sona əlavə et
    if not updated:
        if new_lines and new_lines[-1].strip() != "":
            new_lines.append("")
        new_lines.append(f"#EXTINF:-1,{CHANNEL_NAME}")
        new_lines.append(stream_url)

    MAIN_PLAYLIST.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def main():
    cmd = [
        "yt-dlp",
        "--no-warnings",
        "--js-runtimes", "deno",
        "--extractor-args",
        "youtube:player_client=web",
    ]

    if prepare_cookies():
        cmd.extend(["--cookies", str(COOKIES)])

    cmd.extend(["-g", LIVE_URL])

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=120
    )

    urls = [
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip().startswith(("https://", "http://"))
    ]

    if result.returncode != 0 or not urls:
        print("Biznes TV üçün yeni link alınmadı.")
        print(result.stderr[-2500:])
        return 1

    stream_url = urls[0]

    try:
        response = requests.get(
            stream_url,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=25,
        )
        response.raise_for_status()

        if "#EXTM3U" not in response.text[:500]:
            raise ValueError("M3U8 playlist təsdiqlənmədi.")

    except Exception as exc:
        print(f"M3U8 yoxlama xətası: {exc}")
        return 1

    content = (
        "#EXTM3U\n"
        f"#EXTINF:-1,{CHANNEL_NAME}\n"
        f"{stream_url}\n"
    )

    OUTPUT.write_text(content, encoding="utf-8")
    update_main_playlist(stream_url)
    print("Biznes TV M3U8 linki həm biznes-tv.m3u, həm də playlist.m3u daxilində yeniləndi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
