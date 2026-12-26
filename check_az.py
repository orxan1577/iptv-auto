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
    # --- AZƏRBAYCAN ---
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
    "cbc sport": "cbc sport",
    "cbc sport hd": "cbc sport",
    "mtv azerbaycan": "mtv",
    "az live tv": "az live",
    "sirvan tv": "sirvan",
    "vilayet tv": "vilayet",
    "biznes tv": "biznes",
    "el tv": "el tv",
    "azstar tv hd": "azstar",
    "azstar tv": "azstar",
    "now music az": "now music",
    "music azerbaijan": "music azerbaijan",

    # --- TÜRKİYƏ (Əsas + GEO + HD) ---
    "now": "now",
    "now hd": "now",
    "now tv": "now",
    "trt 1": "trt 1",
    "trt 1 hd": "trt 1",
    "trt 1(geo)": "trt 1",
    "trt 2": "trt 2",
    "trt avaz": "trt avaz",
    "trt turk": "trt turk",
    "trt belgesel": "trt belgesel",
    "trt haber": "trt haber",
    "trt cocuk": "trt cocuk",
    "trt spor": "trt spor",
    "trt spor hd": "trt spor",
    "trt spor sd": "trt spor",
    "trt spor yildiz": "trt spor yildiz",
    "atv": "atv",
    "atv hd": "atv",
    "atv tr (geo)": "atv",
    "star": "star",
    "star hd": "star",
    "star tv": "star",
    "star (geo)": "star",
    "euro star tv": "euro star",
    "kanal d": "kanal d",
    "kanal d hd": "kanal d",
    "kanal d(geo)": "kanal d",
    "d euro": "euro d",
    "euro d": "euro d",
    "tv 8": "tv8",
    "tv 8 hd": "tv8",
    "tv 8 geo": "tv8",
    "tv 8(geo)": "tv8",
    "tv 8.5 hd": "tv8.5",
    "show tv": "show tv",
    "show tv hd": "show tv",
    "show (geo)": "show tv",
    "show turk": "show turk",
    "showmax": "show max",
    "show max(geo)": "show max",
    "teve 2": "teve2",
    "teve 2 hd": "teve2",
    "teve 2(geo)": "teve2",
    "a2": "a2",
    "a2 tv hd": "a2",
    "a2 (geo)": "a2",
    "a2tv": "a2",
    "kanal 7": "kanal 7",
    "kanal 7 hd": "kanal 7",
    "kanal 7 (geo)": "kanal 7",
    "kanal 7 avrupa": "kanal 7 avrupa",
    "beyaz tv": "beyaz tv",
    "beyaz (geo)": "beyaz tv",
    "360": "360",
    "360 hd": "360",
    "360 tr (geo)": "360",
    "ntv tr": "ntv",
    "ntv tr (geo)": "ntv",
    "haberturk": "haberturk",
    "haberturk hd": "haberturk",
    "haberturk tv": "haberturk",
    "24 tv": "24 tv",
    "24 tv hd": "24 tv",
    "global haber tv tr": "haber global",
    "haber global": "haber global",
    "sozcu tv": "sozcu tv",
    "tv 100": "tv100",
    "tv 100 hd": "tv100",
    "cnn turk": "cnn turk",
    "cnn turk geo": "cnn turk",
    "halk tv": "halk tv",
    "bloomberg": "bloomberg ht",
    "bloomberg ht": "bloomberg ht",
    "cnbc-e": "cnbc-e",
    "power turk": "powerturk",
    "powerturk taptaze tv": "powerturk taptaze",
    "powerturk slow tv": "powerturk slow",
    "powerturk akustik tv": "powerturk akustik",
    "nr 1": "number 1",
    "a haber": "a haber",
    "a haber geo": "a haber",
    "a spor": "a spor",
    "a spor sd": "a spor",
    "a spor hevc .b": "a spor",
    "a para": "a para",
    "a news": "a news",
    "kral pop": "kral pop",
    "dream turk hd tr": "dream turk",
    "ekol tv": "ekol tv",
    "akit tv": "akit tv",
    "meltem tv": "meltem tv",
    "ulke tv": "ulke tv",
    "tgrt haber": "tgrt haber",
    "tgrt haber tv": "tgrt haber",
    "tgrt belgesel": "tgrt belgesel",
    "tabii tv": "tabii",
    "kanal avrupa": "kanal avrupa",
    "dmax": "dmax",
    "dmax geo": "dmax",
    "tlc": "tlc",
    "tlc tr": "tlc",
    "tlc geo": "tlc",
    "yaban tv": "yaban tv",
    "yaban tv geo": "yaban tv",
    "ciftci tv": "ciftci tv",
    "cartoon network tr": "cartoon network",
    "cartoon network tr geo": "cartoon network",
    "minika cocuk": "minika cocuk",
    "minika cocuk geo": "minika cocuk",
    "minikago": "minika go",
    "fb tv": "fb tv",
    "ht spor": "ht spor",
    "krt tv": "krt tv",

    # --- İDMAN (beIN / S Sport / Tabii / Match) ---
    "beinsports haber": "bein sports haber",
    "bn sports 1 hd": "bein sports 1",
    "bn sports 1 sd stabil": "bein sports 1",
    "bn sports 1 +": "bein sports 1",
    "bn sports 1 feed matchtime": "bein sports 1",
    "bn sports 2 tr": "bein sports 2",
    "bn sports 2 hd tr": "bein sports 2",
    "bn sports 3 hd tr": "bein sports 3",
    "bn sports 4 hd tr": "bein sports 4",
    "bn sports 5 fhd": "bein sports 5",
    "s sport 1 hd": "s sport 1",
    "s sport 1 sd": "s sport 1",
    "s sport 2 hd": "s sport 2",
    "s sport 2 sd": "s sport 2",
    "tabii spor": "tabii spor",
    "tabii spor 1": "tabii spor 1",
    "tabii spor 2": "tabii spor 2",
    "tabii spor 3": "tabii spor 3",
    "tabii spor 4": "tabii spor 4",
    "tabii spor 5": "tabii spor 5",
    "tabii spor 6": "tabii spor 6",
    "eurosport 1 hd": "eurosport 1",
    "eurosport 2 hd": "eurosport 2",
    "setanta sports 1": "setanta sports 1",
    "setanta sports 2": "setanta sports 2",

    # --- RUSİYA (Əsas + GEO) ---
    "россия 1": "россия 1",
    "россия 1 sd": "россия 1",
    "россия 1 geo": "россия 1",
    "россия 24": "россия 24",
    "россия 24 geo": "россия 24",
    "россия к": "россия к",
    "россия к geo": "россия к",
    "первый канал": "первый канал",
    "первый hd": "первый канал",
    "первый канал hd geo": "первый канал",
    "нтв": "нтв",
    "нтв sd": "нтв",
    "нтв geo": "нтв",
    "стс": "стс",
    "тнт": "тнт",
    "тнт geo": "тнт",
    "тнт4 hd": "тнт4",
    "тнт4 hd geo": "тнт4",
    "рен тв hd": "рен тв",
    "рен тв hd geo": "рен тв",
    "пятница! hd": "пятница",
    "пятница! hd geo": "пятница",
    "пятый канал": "пятый канал",
    "пятый канал geo": "пятый канал",
    "домашний": "домашний",
    "домашний geo": "домашний",
    "мир": "мир",
    "мир tv": "мир",
    "мир geo": "мир",
    "мир 24": "мир 24",
    "мир 24 geo": "мир 24",
    "рбк hd": "рбк",
    "рбк hd geo": "рбк",
    "звезда": "звезда",
    "твц": "твц",
    "тв центр": "твц",
    "твц geo": "твц",
    "че": "че",
    "че geo": "че",
    "суббота": "суббота",
    "ю тв": "ю",
    "матч! тв hd": "матч тв",
    "матч! sd": "матч тв",
    "матч! боец": "матч боец",
    "матч! страна": "матч страна",
    "матч! арена hd": "матч арена",
    "матч! игра hd": "матч игра",
    "матч! футбол 1 hd": "матч футбол 1",
    "матч! футбол 2 hd": "матч футбол 2",
    "матч! футбол 3 hd": "матч футбол 3",
    "матч! премьер hd": "матч премьер",
    "euronews россия": "euronews russian",
    "euronews russian": "euronews russian",
    "animal planet": "animal planet",
    "animal planet geo": "animal planet",
    "national geographic": "national geographic",
    "nat geo wild hd": "nat geo wild",
    "discovery science": "discovery science",
    "discovery science geo": "discovery science",
    "discovery hd": "discovery",
    "viju nature": "viju nature",
    "viju history": "viju history",
    "viju+explore": "viju explore",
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