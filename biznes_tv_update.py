#!/usr/bin/env python3
import subprocess
import sys
from pathlib import Path
import requests

LIVE_URL = "https://www.youtube.com/live/olB4TNoVeyc"
OUTPUT = Path("biznes-tv.m3u")
COOKIES = Path("cookies.txt")

def main():
    cmd = [
        "yt-dlp",
        "--no-warnings",
        "--js-runtimes", "deno",
        "--extractor-args",
        "youtube:player_client=web",
    ]

    # Əgər cookies.txt faylı mövcuddursa, avtomatik əlavə edir
    if COOKIES.exists() and COOKIES.stat().st_size > 0:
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
        "#EXTINF:-1,Biznes TV\n"
        f"{stream_url}\n"
    )

    OUTPUT.write_text(content, encoding="utf-8")
    print("Biznes TV M3U8 linki yeniləndi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
