import re
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor

PLAYLIST_FILE = "playlist.m3u"

# GitHub-da rəsmi, daim yenilənən açıq IPTV mənbələri (AZ, TR, RU)
SOURCES = [
    "https://iptv-org.github.io/iptv/countries/az.m3u",
    "https://iptv-org.github.io/iptv/countries/tr.m3u",
    "https://iptv-org.github.io/iptv/countries/ru.m3u",
]

TIMEOUT = 6
HEADERS = {"User-Agent": "Mozilla/5.0"}

def normalize_name(name):
    """Kanal adlarını müqayisə etmək üçün təmizləyir (məs: 'ATV HD' -> 'atv')."""
    name = name.lower()
    name = re.sub(r'\b(hd|fhd|sd|4k|tv|azerbaijan|az|tr|ru)\b', '', name)
    name = re.sub(r'[^a-z0-9əğıöüçşа-яё]', '', name)
    return name.strip()

def check_url(url):
    """M3U8 linkinin işləyib-işləmədiyini yoxlayır."""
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
    """M3U mətnini (#EXTINF və URL) cütlərinə ayırır."""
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
            # Kanal adını çıxar
            name = extinf.split(",")[-1].strip() if "," in extinf else "Bilinməyən"
            entries.append({"extinf": extinf, "url": url, "name": name, "key": normalize_name(name)})
            i += 2 if url else 1
        else:
            i += 1
    return header, entries

def fetch_sources():
    """GitHub mənbələrindən kanalları çəkir."""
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
    """Kanalı 'Yeni Kanallar' qovluğuna (group-title) salır."""
    if 'group-title="' in extinf:
        return re.sub(r'group-title="[^"]*"', f'group-title="{group_name}"', extinf)
    parts = extinf.split(",", 1)
    if len(parts) == 2:
        return f'{parts[0]} group-title="{group_name}",{parts[1]}'
    return extinf

def main():
    # 1. Mövcud playlist.m3u faylını oxu
    try:
        with open(PLAYLIST_FILE, "r", encoding="utf-8") as f:
            local_text = f.read()
    except FileNotFoundError:
        local_text = "#EXTM3U"

    header, local_entries = parse_m3u(local_text)
    print(f"Mövcud kanal sayı: {len(local_entries)}")

    # 2. GitHub mənbələrini endir
    source_pool = fetch_sources()
    existing_keys = {e["key"] for e in local_entries if e["key"]}

    # 3. Mövcud kanalları paralel yoxla
    with ThreadPoolExecutor(max_workers=15) as executor:
        alive_results = list(executor.map(lambda e: check_url(e["url"]), local_entries))

    updated_count = 0
    kept_count = 0

    for entry, is_alive in zip(local_entries, alive_results):
        if is_alive:
            # GÖSTƏRƏN KANALA QƏTİYYƏN TOXUNMUR
            kept_count += 1
            continue

        # Göstərməyən kanal üçün GitHub mənbələrindən yeni işlək link axtar
        candidates = source_pool.get(entry["key"], [])
        for cand in candidates:
            if cand["url"] != entry["url"] and check_url(cand["url"]):
                print(f"Yeniləndi: {entry['name']}")
                entry["url"] = cand["url"]
                updated_count += 1
                break

    # 4. Siyahıda olmayan YENİ kanalları tap və 'Yeni Kanallar' papkasına at
    new_entries = []
    for key, cand_list in source_pool.items():
        if key not in existing_keys:
            for cand in cand_list:
                if check_url(cand["url"]):
                    cand["extinf"] = set_group_title(cand["extinf"], "Yeni Kanallar")
                    new_entries.append(cand)
                    existing_keys.add(key)
                    break

    # 5. Faylı sırasını pozmadan yadda saxla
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
