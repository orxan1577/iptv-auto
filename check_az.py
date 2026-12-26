import os
import re
import difflib
import requests
from concurrent.futures import ThreadPoolExecutor

PLAYLIST_FILE = "playlist.m3u"
DEAD_FILE = "dead_channels.txt"
TIMEOUT = 5
MAX_WORKERS = 8

HEADERS = {
    "User-Agent": "Televizo/1.9.9.1 (Linux; Android 15)",
    "Accept": "*/*",
}

BACKUP_SOURCES = [
    "https://iptv-org.github.io/iptv/countries/az.m3u",
    "https://iptv-org.github.io/iptv/countries/tr.m3u",
    "https://iptv-org.github.io/iptv/countries/ru.m3u",
    "https://iptv-org.github.io/iptv/index.m3u",
]


FORCE_ALIASES = {
    # Azərbaycan kanalları
    "space tv": "space",
    "dunya tv": "dunya",
    "ictimai tv": "ictimai",
    "atv azerbaycan": "atv",
    "az tv": "az",
    "xezer tv": "xezer",
    "arb tv": "arb",
    "arb 24": "arb 24",
    "kanal s": "kanal s",
    "baku tv": "baku",
    "real tv": "real",
    "apa tv": "apa",
    "ayaz tv": "ayaz",
    "medeniyyet tv": "medeniyyet",
    "idman tv hd tr": "idman",
    "cbc sport hd": "cbc sport",
    "mtv azerbaycan": "mtv",
    # Türk kanalları (şəkillərdən)
    "cnbc-e": "cnbc-e",
    "power turk": "powerturk",
    "nr 1": "number 1",
    "a haber": "a haber",
    "kral pop": "kral pop",
    "dream turk hd tr": "dream turk",
    "atv tr (geo)": "atv",
    "trt 2": "trt 2",
    "ekol tv": "ekol",
    "akit tv": "akit",
    "meltem tv": "meltem",
    "ulke tv": "ulke",
    "tgrt haber": "tgrt haber",
    "tgrt belgesel": "tgrt belgesel",
    "tabii tv": "tabii",
    "star (geo)": "star",
    "kanal d(geo)": "kanal d",
    "trt 1(geo)": "trt 1",
    "show (geo)": "show",
    "beyaz (geo)": "beyaz",
    "tv 8 geo": "tv8",
    "tv 8(geo)": "tv8",
    "kanal 7 (geo)": "kanal 7",
    "360 tr (geo)": "360",
    "teve 2(geo)": "teve2",
    "a2 (geo)": "a2",
    "show max(geo)": "show max",
}

def normalize_name(name):
    low = name.lower().strip()
    if low in FORCE_ALIASES:
        return FORCE_ALIASES[low]
    name = name.lower()
    name = re.sub(r"\(.*?\)|\[.*?\]", "", name)
    name = re.sub(r"\b(hd|fhd|uhd|4k|sd|tv|channel|live|azerbaijan|tr|ru)\b", "", name)
    name = re.sub(r"[^a-z0-9əğıöşüçа-яё]", "", name)
    return name.strip()

def get_channel_name(extinf):
    return extinf.split(",")[-1].strip() if "," in extinf else extinf.strip()

def parse_m3u(path):
    if not os.path.exists(path):
        return "#EXTM3U", []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        lines = [l.strip() for l in f if l.strip()]
    header = "#EXTM3U"
    items = []
    cur_ext = None
    for line in lines:
        if line.startswith("#EXTM3U"):
            header = line
        elif line.startswith("#EXTINF"):
            cur_ext = line
        elif line.startswith(("http://", "https://")) and cur_ext:
            items.append((cur_ext, line))
            cur_ext = None
    return header, items

def check_url(url, retries=2):
    for attempt in range(retries):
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
            r = requests.get(src, headers=HEADERS, timeout=12)
            if r.status_code != 200:
                continue
            cur_ext = None
            for line in r.text.splitlines():
                line = line.strip()
                if line.startswith("#EXTINF"):
                    cur_ext = line
                elif line.startswith(("http://", "https://")) and cur_ext:
                    norm = normalize_name(get_channel_name(cur_ext))
                    if norm and line not in pool.setdefault(norm, []):
                        pool[norm].append(line)
                    cur_ext = None
        except Exception:
            pass
    return pool

def find_working_replacement(extinf, bad_url, pool, pool_keys):
    norm = normalize_name(get_channel_name(extinf))
    if not norm:
        return None

    # 1. Dəqiq ad uyğunluğu
    candidates = list(pool.get(norm, []))

    # 2. Ağıllı (fuzzy) ad uyğunluğu — bütün kanallar üçün
    if not candidates:
        matches = difflib.get_close_matches(norm, pool_keys, n=5, cutoff=0.72)
        for m in matches:
            candidates.extend(pool[m])

    for cand in candidates:
        if cand != bad_url and check_url(cand):
            return cand
    return None

def main():
    header, playlist_items = parse_m3u(PLAYLIST_FILE)
    _, old_dead_items = parse_m3u(DEAD_FILE)

    print(f"[1/3] '{PLAYLIST_FILE}' içindəki {len(playlist_items)} kanal yoxlanılır...")

    alive = []
    dead_now = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        statuses = list(ex.map(lambda x: check_url(x[1]), playlist_items))

    for item, ok in zip(playlist_items, statuses):
        if ok:
            alive.append(item)
        else:
            dead_now.append(item)

    print(f"      İşləyən: {len(alive)} | Yeni ölü: {len(dead_now)} | Köhnə ölü: {len(old_dead_items)}")

    # Bütün ölü kanalları birləşdir (təkrarsız)
    seen_dead = set()
    all_dead = []
    for ext, url in dead_now + old_dead_items:
        key = normalize_name(get_channel_name(ext))
        if key not in seen_dead:
            seen_dead.add(key)
            all_dead.append((ext, url))

    repaired = []
    still_dead = []

    if all_dead:
        print(f"[2/3] Ehtiyat baza yüklənir (AZ / TR / RU / Ümumi)...")
        pool = load_backup_pool()
        pool_keys = list(pool.keys())
        print(f"      Bazada {len(pool_keys)} kanal var. {len(all_dead)} ölü kanal bərpa edilir...")

        existing_urls = {u for _, u in alive}

        def try_repair(item):
            ext, url = item
            new_url = find_working_replacement(ext, url, pool, pool_keys)
            return (ext, new_url) if new_url else None

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
            results = list(ex.map(try_repair, all_dead))

        for item, res in zip(all_dead, results):
            if res and res[1] not in existing_urls:
                repaired.append(res)
                existing_urls.add(res[1])
                print(f"  [BƏRPA] {get_channel_name(res[0])}")
            else:
                still_dead.append(item)

    print(f"[3/3] YEKUN: İşləyən: {len(alive)} | Bərpa edilən: {len(repaired)} | Hələ ölü: {len(still_dead)}")

    final_list = alive + repaired
    if not final_list:
        print("[DAYANDI] Heç bir işlək kanal tapılmadı. Mövcud siyahı qorundu.")
        return

    with open(PLAYLIST_FILE, "w", encoding="utf-8") as f:
        f.write(header + "\n")
        for ext, url in final_list:
            f.write(f"{ext}\n{url}\n")

    with open(DEAD_FILE, "w", encoding="utf-8") as f:
        for ext, url in still_dead:
            f.write(f"{ext}\n{url}\n")

    print(f"[HAZIR] '{PLAYLIST_FILE}' yeniləndi (cəmi {len(final_list)} işlək kanal).")

if __name__ == "__main__":
    main()