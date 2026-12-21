#!/usr/bin/env python3
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re
import subprocess
import sys
from pathlib import Path
import requests

# 1. Sabit kanallar (həmişə yoxlanacaq əsas kanallar)
FIXED_CHANNELS = [
    {"name": "AZ | Biznes TV", "url": "https://www.youtube.com/live/olB4TNoVeyc"},
    {"name": "AZ | Qafqaz TV", "url": "ytsearch5:Qafqaz TV canlı"},
    {"name": "AZ | Baku TV", "url": "ytsearch5:Baku TV canlı"},
    {"name": "AZ | İctimai TV", "url": "ytsearch5:İctimai TV canlı"},
    {"name": "AZ | Real TV", "url": "ytsearch5:Real TV canlı"},
]

# 2. Azərbaycan, Türkiyə və Rusiya canlı yayım axtarışları
SEARCH_CATEGORIES = [
    # Azərbaycan kanalları
    {"tag": "AZ", "query": "ytsearch20:Azərbaycan canlı yayım TV"},
    {"tag": "AZ", "query": "ytsearch20:canlı efir xeberler azerbaycan"},
    # Türkiyə kanalları
    {"tag": "TR", "query": "ytsearch25:canlı yayın haber tv türkiye"},
    {"tag": "TR", "query": "ytsearch20:atv star tv show tv kanal d trt haber canlı yayın"},
    # Rusiya kanalları
    {"tag": "RU", "query": "ytsearch25:прямой эфир новости тв россия"},
    {"tag": "RU", "query": "ytsearch20:россия 24 рбк мир 24 нтв прямой эфир"},
]

# Musiqi, oyun, radio kimi lazımsız yayımları çıxarmaq üçün filtr
EXCLUDE_WORDS = [
    "pubg", "oyun", "game", "gta", "lofi", "relax", "sleep",
    "music", "radio", "radyo", "музыка", "радио", "сон", "стрим игр"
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


def base_cmd(has_cookies):
    cmd = [
        "yt-dlp",
        "--no-warnings",
        "--ignore-errors",
        "--js-runtimes", "deno",
        "--extractor-args", "youtube:player_client=web",
    ]
    if has_cookies:
        cmd.extend(["--cookies", str(COOKIES)])
    return cmd


def verify_m3u8(url):
    try:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        resp.raise_for_status()
        return "#EXTM3U" in resp.text[:500]
    except Exception:
        return False


def fetch_stream_by_url(yt_url, has_cookies, is_search=False):
    cmd = base_cmd(has_cookies)
    if is_search:
        cmd.extend(["--match-filter", "is_live"])
    cmd.extend(["-g", yt_url])

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
    except subprocess.TimeoutExpired:
        return None

    urls = [
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip().startswith(("https://", "http://"))
    ]
    if not urls:
        return None
    return urls[0] if verify_m3u8(urls[0]) else None


def fast_search_live_ids(tag, query, has_cookies):
    cmd = base_cmd(has_cookies) + [
        "--flat-playlist",
        "--dump-json",
        query,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return []

    found = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            info = json.loads(line)
        except json.JSONDecodeError:
            continue

        if info.get("live_status") != "is_live":
            continue

        vid_id = info.get("id")
        title = (info.get("title") or "").strip()
        uploader = (info.get("uploader") or info.get("channel") or "").strip()

        if not vid_id:
            continue

        check_text = f"{title} {uploader}".lower()
        if any(bad in check_text for bad in EXCLUDE_WORDS):
            continue

        clean_name = uploader if uploader else title[:40]
        clean_name = re.sub(r"[,|\r\n]+", " ", clean_name).strip()
        display_name = f"{tag} | {clean_name}"

        found.append({
            "id": vid_id,
            "name": display_name,
            "url": f"https://www.youtube.com/watch?v={vid_id}",
        })
    return found


def remove_old_auto_channels(lines):
    """Köhnə/görsətməyən YouTube kanallarını silir, sənin əsas kanallarına isə toxunmur."""
    cleaned = []
    i = 0
    prefixes = ("az |", "tr |", "ru |", "sport |", "yt |", "biznes tv", "qafqaz tv")
    while i < len(lines):
        line = lines[i]
        if line.startswith("#EXTINF:"):
            comma_idx = line.find(",")
            ch_name = line[comma_idx + 1:].strip().lower() if comma_idx != -1 else ""
            if ch_name.startswith(prefixes):
                i += 1
                while i < len(lines) and not lines[i].startswith("#EXTINF:"):
                    i += 1
                continue
        cleaned.append(line)
        i += 1
    return cleaned


def main():
    has_cookies = prepare_cookies()
    if MAIN_PLAYLIST.exists():
        raw_lines = MAIN_PLAYLIST.read_text(encoding="utf-8", errors="ignore").splitlines()
    else:
        raw_lines = ["#EXTM3U"]

    # Köhnə YouTube kanallarını təmizlə
    lines = remove_old_auto_channels(raw_lines)
    if not lines or not lines[0].startswith("#EXTM3U"):
        lines.insert(0, "#EXTM3U")

    success_count = 0
    seen_ids = set()
    seen_names = set()

    # 1. Sabit kanalları paralel yoxla
    def fixed_worker(ch):
        is_search = ch["url"].startswith("ytsearch")
        s_url = fetch_stream_by_url(ch["url"], has_cookies, is_search=is_search)
        return ch["name"], s_url

    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = [executor.submit(fixed_worker, ch) for ch in FIXED_CHANNELS]
        for fut in as_completed(futures):
            name, stream_url = fut.result()
            if stream_url:
                if lines and lines[-1].strip() != "":
                    lines.append("")
                lines.append(f"#EXTINF:-1,{name}")
                lines.append(stream_url)
                seen_names.add(name.lower())
                success_count += 1
                print(f"[OK] Sabit: {name}")
                if "biznes tv" in name.lower():
                    BIZNES_OUTPUT.write_text(f"#EXTM3U\n#EXTINF:-1,{name}\n{stream_url}\n", encoding="utf-8")

    # 2. Yeni Azərbaycan, Türkiyə və Rusiya canlı yayımlarını tap
    candidates = []
    for cat in SEARCH_CATEGORIES:
        items = fast_search_live_ids(cat["tag"], cat["query"], has_cookies)
        for item in items:
            if item["id"] in seen_ids or item["name"].lower() in seen_names:
                continue
            seen_ids.add(item["id"])
            seen_names.add(item["name"].lower())
            candidates.append(item)

    print(f"Yoxlanılacaq canlı yayım sayı: {len(candidates)}")

    # 3. Linkləri paralel yoxla və yalnız aktiv işləyənləri əlavə et
    def search_worker(item):
        s_url = fetch_stream_by_url(item["url"], has_cookies, is_search=False)
        return item["name"], s_url

    with ThreadPoolExecutor(max_workers=12) as executor:
        futures = [executor.submit(search_worker, item) for item in candidates]
        for fut in as_completed(futures):
            name, stream_url = fut.result()
            if stream_url:
                if lines and lines[-1].strip() != "":
                    lines.append("")
                lines.append(f"#EXTINF:-1,{name}")
                lines.append(stream_url)
                success_count += 1
                print(f"[OK] {name}")

    if success_count == 0:
        return 1

    MAIN_PLAYLIST.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Cəmi {success_count} aktiv kanal yeniləndi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
