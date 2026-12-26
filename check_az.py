import os
import requests
from concurrent.futures import ThreadPoolExecutor

INPUT_FILE = "playlist.m3u"
OUTPUT_FILE = "playlist.m3u"
DEAD_FILE = "dead_channels.txt"
TIMEOUT = 6
MAX_WORKERS = 15

HEADERS = {
    "User-Agent": "Televizo/1.9.9.1 (Linux; Android 15)",
    "Accept": "*/*",
}

def check_url(item):
    extinf, url = item
    ok = False
    try:
        with requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True) as resp:
            if resp.status_code < 400:
                chunk = next(resp.iter_content(chunk_size=512), b"")
                if chunk:
                    text = chunk.decode("utf-8", errors="ignore")
                    ctype = resp.headers.get("content-type", "").lower()
                    ok = ("#EXTM3U" in text) or ctype.startswith(("video/", "application/vnd.apple", "application/x-mpegurl", "audio/")) or len(chunk) > 0
    except Exception:
        ok = False
    return ok, extinf, url

def main():
    if not os.path.exists(INPUT_FILE):
        print(f"[XƏTA] {INPUT_FILE} tapılmadı!")
        return

    with open(INPUT_FILE, "r", encoding="utf-8", errors="ignore") as f:
        lines = [line.strip() for line in f if line.strip()]

    header = "#EXTM3U"
    items = []
    current_ext = None

    for line in lines:
        if line.startswith("#EXTM3U"):
            header = line
        elif line.startswith("#EXTINF"):
            current_ext = line
        elif line.startswith(("http://", "https://")):
            if current_ext:
                items.append((current_ext, line))
                current_ext = None

    print(f"[MƏLUMAT] Cəmi {len(items)} kanal Azərbaycan IP-si ilə yoxlanılır...")

    alive = []
    dead = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        for ok, ext, url in ex.map(check_url, items):
            if ok:
                alive.append((ext, url))
            else:
                dead.append((ext, url))

    print(f"[NƏTİCƏ] İşləyən: {len(alive)} | İşləməyən (silinən): {len(dead)}")

    if not alive:
        print("[DAYANDI] Heç bir işlək kanal tapılmadı. Mövcud siyahı qorundu.")
        return

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(header + "\n")
        for ext, url in alive:
            f.write(f"{ext}\n{url}\n")

    with open(DEAD_FILE, "w", encoding="utf-8") as f:
        for ext, url in dead:
            f.write(f"{ext}\n{url}\n")

    print(f"[HAZIR] Təmiz siyahı '{OUTPUT_FILE}' faylına yazıldı.")
    print(f"[LOG] Silinən kanallar '{DEAD_FILE}' faylında saxlanıldı.")

if __name__ == "__main__":
    main()
