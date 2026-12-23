import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

PLAYLIST_FILE = "playlist.m3u"

SOURCES = [
    "https://iptv-org.github.io/iptv/countries/az.m3u",
    "https://iptv-org.github.io/iptv/countries/tr.m3u",
    "https://iptv-org.github.io/iptv/countries/ru.m3u",
]

TIMEOUT = 10           # Gec açan (8 saniyəlik) kanalları gözləmək üçün 10 saniyə
MAX_WORKERS = 50       # Sürətli paralel yoxlama (860+ kanal üçün)
MAX_NEW_CHANNELS = 30  # Bir dəfəyə maksimum yeni kanal sayı
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

def normalize_name(name):
    name = name.lower()
    name = re.sub(r'\b(hd|fhd|sd|4k|tv|azerbaijan|az|tr|ru)\b', '', name)
    name = re.sub(r'[^a-z0-9əğıöüçşа-яё]', '', name)
    return name.strip()

def check_url(url, timeout=TIMEOUT, retries=1):
    """M3U8 linkini dəqiq yoxlayır. Gec açanlar üçün 10 san gözləyir və təkrar yoxlayır."""
    if not url or not url.startswith("http"):
        return False
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS, method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    chunk = resp.read(512).decode("utf-8", errors="ignore")
                    if "#EXTM3U" in chunk or "#EXT" in chunk or len(chunk) > 20:
                        return True
        except Exception:
            if attempt < retries:
                time.sleep(1)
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
            with urllib.request.urlopen(req, timeout=15) as resp:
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

    # 1. Mövcud kanalları birinci dəfə paralel yoxla (10 saniyə gözləmə)
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        first_pass = list(executor.map(lambda e: check_url(e["url"], timeout=TIMEOUT, retries=0), local_entries))

    # 2. İlk yoxlamada açılmayanları 2-ci dəfə təkrar yoxla (12 saniyə gözləmə)
    suspect_indices = [i for i, ok in enumerate(first_pass) if not ok]
    print(f"İlk yoxlamada açılmayan (təkrar yoxlanılacaq): {len(suspect_indices)}")

    def recheck_entry(idx):
        return idx, check_url(local_entries[idx]["url"], timeout=12, retries=1)

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        recheck_results = dict(executor.map(recheck_entry, suspect_indices))

    kept_entries = []
    updated_count = 0
    kept_count = 0
    deleted_count = 0

    # Ölü kanalları yeniləməyə çalış, yenilənməyən ölü kanalları sil
    dead_indices = [idx for idx, ok in recheck_results.items() if not ok]
    dead_set = set(dead_indices)

    def try_fix_dead(idx):
        entry = local_entries[idx]
        for cand in source_pool.get(entry["key"], []):
            if cand["url"] != entry["url"] and check_url(cand["url"], timeout=8, retries=0):
                return idx, cand["url"], entry["name"]
        return idx, None, entry["name"]

    with ThreadPoolExecutor(max_workers=30) as executor:
        fixed_map = {idx: (new_url, name) for idx, new_url, name in executor.map(try_fix_dead, dead_indices)}

    for i, entry in enumerate(local_entries):
        if i not in dead_set:
            # İşləyən (tez və ya gec açılan) kanala toxunulmur
            kept_entries.append(entry)
            kept_count += 1
        else:
            new_url, name = fixed_map.get(i, (None, entry["name"]))
            if new_url:
                entry["url"] = new_url
                kept_entries.append(entry)
                updated_count += 1
                print(f"Yeniləndi: {name}")
            else:
                deleted_count += 1

    # 3. Yeni kanalları tap və 'Yeni Kanallar' qovluğuna at
    existing_keys = {e["key"] for e in kept_entries if e["key"]}
    new_candidates = []
    for key, cand_list in source_pool.items():
        if key not in existing_keys and cand_list:
            new_candidates.append(cand_list[0])
            existing_keys.add(key)

    new_candidates = new_candidates[:100]
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        new_results = list(executor.map(lambda c: check_url(c["url"], timeout=8, retries=0), new_candidates))

    new_entries = []
    for cand, ok in zip(new_candidates, new_results):
        if ok:
            cand["extinf"] = set_group_title(cand["extinf"], "Yeni Kanallar")
            new_entries.append(cand)
            if len(new_entries) >= MAX_NEW_CHANNELS:
                break

    # 4. Faylı sırasını pozmadan yadda saxla
    out_lines = [header]
    for e in kept_entries:
        out_lines.append(e["extinf"])
        out_lines.append(e["url"])
    for e in new_entries:
        out_lines.append(e["extinf"])
        out_lines.append(e["url"])

    with open(PLAYLIST_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines) + "\n")

    print(f"İşləyən (toxunulmadı / gec açanlar daxil): {kept_count}")
    print(f"Ölü olub yenilənən: {updated_count}")
    print(f"Tam ölü olub silinən: {deleted_count}")
    print(f"Yeni Kanallar papkasına əlavə olunan: {len(new_entries)}")

if __name__ == "__main__":
    main()
