import os
import re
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

BACKUP_SOURCES = [
    "https://iptv-org.github.io/iptv/countries/az.m3u",
    "https://iptv-org.github.io/iptv/countries/tr.m3u",
    "https://iptv-org.github.io/iptv/countries/ru.m3u",
]

def normalize_name(name):
    name = name.lower()
    name = re.sub(r"\b(hd|fhd|uhd|4k|sd|tv|channel|live)\b", "", name)
    name = re.sub(r"[^a-z0-9əğıöşüçа-яё]", "", name)
    return name.strip()

def get_channel_name(extinf):
    if "," in extinf:
        return extinf.split(",")[-1].strip()
    return extinf.strip()

def check_url(url):
    try:
        with requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True) as resp:
            if resp.status_code < 400:
                chunk = next(resp.iter_content(chunk_size=512), b"")
                if chunk:
                    text = chunk.decode("utf-8", errors="ignore")
                    ctype = resp.headers.get("content-type", "").lower()
                    return ("#EXTM3U" in text) or ctype.startswith(("video/", "application/vnd.apple", "application/x-mpegurl", "audio/")) or len(chunk) > 0
    except Exception:
        pass
    return False

def load_backup_pool():
    pool = {}
    for src in BACKUP_SOURCES:
        try:
            r = requests.get(src, headers=HEADERS, timeout=10)
            if r.status_code != 200:
                continue
            lines = [l.strip() for l in r.text.splitlines() if l.strip()]
            cur_ext = None
            for line in lines:
                if line.startswith("#EXTINF"):
                    cur_ext = line
                elif line.startswith(("http://", "https://")) and cur_ext:
                    norm = normalize_name(get_channel_name(cur_ext))
                    if norm:
                        pool.setdefault(norm, []).append(line)
                    cur_ext = None
        except Exception:
            pass
    return pool

def process_item(args):
    extinf, url, pool = args
    if check_url(url):
        return "alive", extinf, url

    # Ölüdürsə, eyni adlı kanal üçün ehtiyat bazadan işlək link axtar
    ch_name = get_channel_name(extinf)
    norm = normalize_name(ch_name)
    candidates = pool.get(norm, [])

    for cand_url in candidates:
        if cand_url != url and check_url(cand_url):
            return "repaired", extinf, cand_url

    return "dead", extinf, url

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

    print("[MƏLUMAT] Ehtiyat baza (AZ / TR / RU) yüklənir...")
    pool = load_backup_pool()
    print(f"[MƏLUMAT] Cəmi {len(items)} kanal Azərbaycan IP-si ilə yoxlanılır (bərpa rejimi)...")

    alive = []
    repaired = []
    dead = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        for status, ext, url in ex.map(process_item, [(e, u, pool) for e, u in items]):
            if status == "alive":
                alive.append((ext, url))
            elif status == "repaired":
                repaired.append((ext, url))
            else:
                dead.append((ext, url))

    print(f"[NƏTİCƏ] İşləyən: {len(alive)} | Bərpa edilən: {len(repaired)} | Silinən: {len(dead)}")

    final_list = alive + repaired
    if not final_list:
        print("[DAYANDI] Heç bir işlək kanal tapılmadı. Mövcud siyahı qorundu.")
        return

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(header + "\n")
        for ext, url in final_list:
            f.write(f"{ext}\n{url}\n")

    with open(DEAD_FILE, "w", encoding="utf-8") as f:
        for ext, url in dead:
            f.write(f"{ext}\n{url}\n")

    print(f"[HAZIR] '{OUTPUT_FILE}' yeniləndi (cəmi {len(final_list)} işlək kanal).")

if __name__ == "__main__":
    main()
