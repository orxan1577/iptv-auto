import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

PLAYLIST_FILE = "playlist.m3u"

SOURCES = [
    "https://iptv-org.github.io/iptv/countries/az.m3u",
    "https://iptv-org.github.io/iptv/countries/tr.m3u",
    "https://iptv-org.github.io/iptv/countries/ru.m3u",
]

TIMEOUT = 3
MAX_WORKERS = 40
MAX_NEW_CHANNELS = 30  # Bir dəfəyə maksimum 30 yeni kanal əlavə et
HEADERS = {"User-Agent": "Mozilla/5.0"}

def normalize_name(name):
    name = name.lower()
    name = re.sub(r'\b(hd|fhd|sd|4k|tv|azerbaijan|az|tr|ru)\b', '', name)
    name = re.sub(r'[^a-z0-9əğıöüçşа-яё]', '', name)
    return name.strip()

def check_url(url):
    if not url or not url.startswith("http"):
        return False
    try:
        req = urllib.request.Request(url, headers=HEADERS, method="GET")
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            if resp.status == 200:
                chunk = resp.read(256).decode("utf-8", errors="ignore")
                return "#EXTM3U" in chunk or "#EXT" in chunk or len(chunk) > 10
    except Exception:
        pass
    return False

def parse_m3u(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    header = "#EXTM3U"
    entries = []
    i = 0
    while i < len(lines):
        if lines[i].startswith("#EXTM3U"):
            header = lines[i]
            i += 1
            continue
        if lines[i].startswith("#EXTINF"):
            extinf = lines[i]
            url = lines[i + 1] if i + 1 < len(lines) and not lines[i + 1].startswith("#") else ""
            name = extinf.split(",")[-1].strip() if "," in extinf else "Bilinməyən"
            entries.append({"extinf": extinf, "url": url, "name": name, "key": normalize_name(name)})
            i += 2 if url else 1
        else:
            i += 1
    return header, entries

def fetch_sources():
    pool = {}
    for src in SOURCES:
        try:
            req = urllib.request.Request(src, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=12) as resp:
                text = resp.read().decode("utf-8", errors="ignore")
                _, entries = parse_m3u(text)
                for e in entries:
                    if e["key"] and e["url"]:
                        pool.setdefault(e["key"], []).append(e)
        except Exception as err:
            print(f"Mənbə oxunmadı ({src}): {err}")
    return pool

def set_group_title(extinf, group_name="Yeni Kanallar"):
    if 'group-title="' in extinf:
        return re.sub(r'group-title="[^"]*"', f'group-title="{group_name}"', extinf)
    parts = extinf.split(",", 1)
    if len(parts) == 2:
        return f'{parts[0]} group-title="{group_name}",{parts[1]}'
    return extinf

def main():
    try:
        with open(PLAYLIST_FILE, "r", encoding="utf-8") as f:
            local_text = f.read()
    except FileNotFoundError:
        local_text = "#EXTM3U"

    header, local_entries = parse_m3u(local_text)
    print(f"Mövcud kanal sayı: {len(local_entries)}")

    source_pool = fetch_sources()
    existing_keys = {e["key"] for e in local_entries if e["key"]}

    # 1. Mövcud kanalları paralel yoxla
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        alive_results = list(executor.map(lambda e: check_url(e["url"]), local_entries))

    updated_count = 0
    kept_count = 0
    dead_entries = []

    for entry, is_alive in zip(local_entries, alive_results):
        if is_alive:
            kept_count += 1
        else:
            dead_entries.append(entry)

    # 2. Ölü kanalları paralel yenilə
    def try_fix(entry):
        for cand in source_pool.get(entry["key"], []):
            if cand["url"] != entry["url"] and check_url(cand["url"]):
                entry["url"] = cand["url"]
                return entry["name"]
        return None

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        fixed = list(executor.map(try_fix, dead_entries))
    for name in fixed:
        if name:
            print(f"Yeniləndi: {name}")
            updated_count += 1

    # 3. Yeni kanalları paralel yoxla (limitli sayda, çox sürətli)
    new_candidates = []
    for key, cand_list in source_pool.items():
        if key not in existing_keys and cand_list:
            new_candidates.append(cand_list[0])
            existing_keys.add(key)

    new_candidates = new_candidates[:120]  # İlk 120 yeni namizədi yoxla
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        new_results = list(executor.map(lambda c: check_url(c["url"]), new_candidates))

    new_entries = []
    for cand, ok in zip(new_candidates, new_results):
        if ok:
            cand["extinf"] = set_group_title(cand["extinf"], "Yeni Kanallar")
            new_entries.append(cand)
            if len(new_entries) >= MAX_NEW_CHANNELS:
                break

    # 4. Faylı sırasını pozmadan yadda saxla
    out_lines = [header]
    for e in local_entries:
        out_lines.append(e["extinf"])
        out_lines.append(e["url"])
    for e in new_entries:
        out_lines.append(e["extinf"])
        out_lines.append(e["url"])

    with open(PLAYLIST_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines) + "\n")

    print(f"İşləyən (toxunulmadı): {kept_count}")
    print(f"Ölü olub yenilənən: {updated_count}")
    print(f"Yeni Kanallar papkasına əlavə olunan: {len(new_entries)}")

if __name__ == "__main__":
    main()
