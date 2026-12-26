import re
import json
import urllib.request

PLAYLIST = "playlist.m3u"
LOGOS_URL = "https://iptv-org.github.io/api/logos.json"
CHANNELS_URL = "https://iptv-org.github.io/api/channels.json"

FORCE_ALIASES = {
    "space tv": "space tv",
    "dunya tv": "dunya tv",
    "ictimai tv": "ictimai tv",
    "atv azerbaycan": "atv",
    "az tv": "aztv",
    "xezer tv": "xezer tv",
    "arb tv": "arb",
    "arb 24": "arb 24",
    "kanal s": "kanal s",
    "baku tv": "baku tv",
    "real tv": "real tv",
    "apa tv": "apa tv",
    "ayaz tv": "ayaz tv",
    "medeniyyet tv": "medeniyyet tv",
    "idman tv hd tr": "idman tv",
    "cbc sport": "cbc sport",
    "cbc sport hd": "cbc sport",
    "mtv azerbaycan": "mtv azerbaycan",
    "el tv": "el tv",
    "sirvan tv": "sirvan tv",
}

def clean_name(name):
    n = name.lower().strip()
    n = re.sub(r'^(az|tr|ru|tr-web|ru-web)\s*\|\s*', '', n)
    n = re.sub(r'\(.*?\)|\[.*?\]', '', n)
    n = re.sub(r'\b(hd|sd|fhd|geo|tr|ʜᴅ)\b', '', n)
    n = re.sub(r'\s+', ' ', n).strip()
    return FORCE_ALIASES.get(n, n)

def load_logo_map():
    print("[*] Loqo bazası yüklənir...")
    logo_map = {}
    try:
        ch_req = urllib.request.urlopen(CHANNELS_URL, timeout=15)
        channels = json.loads(ch_req.read().decode("utf-8"))
        lg_req = urllib.request.urlopen(LOGOS_URL, timeout=15)
        logos = json.loads(lg_req.read().decode("utf-8"))

        id_to_logo = {}
        for l in logos:
            cid = l.get("channel")
            url = l.get("url")
            if cid and url and cid not in id_to_logo:
                id_to_logo[cid] = url

        for c in channels:
            cid = c.get("id")
            if cid not in id_to_logo:
                continue
            cname = c.get("name", "")
            if cname:
                logo_map[clean_name(cname)] = id_to_logo[cid]
            for alt in c.get("alt_names", []):
                logo_map[clean_name(alt)] = id_to_logo[cid]
    except Exception as e:
        print(f"[XƏTA] Loqo bazası yüklənmədi: {e}")
    print(f"[OK] {len(logo_map)} kanal loqosu bazadan oxundu.")
    return logo_map

def main():
    logo_map = load_logo_map()
    if not logo_map:
        return

    with open(PLAYLIST, "r", encoding="utf-8") as f:
        lines = f.readlines()

    updated = 0
    new_lines = []
    for line in lines:
        if line.startswith("#EXTINF"):
            has_logo = re.search(r'tvg-logo="([^"]*)"', line)
            if has_logo and has_logo.group(1).strip():
                new_lines.append(line)
                continue

            parts = line.rsplit(",", 1)
            if len(parts) == 2:
                meta, ch_name = parts[0], parts[1].strip()
                key = clean_name(ch_name)
                found_logo = logo_map.get(key)
                if found_logo:
                    if has_logo:
                        meta = re.sub(r'tvg-logo="[^"]*"', f'tvg-logo="{found_logo}"', meta)
                    else:
                        meta = f'{meta} tvg-logo="{found_logo}"'
                    line = f"{meta},{ch_name}\n"
                    updated += 1
        new_lines.append(line)

    with open(PLAYLIST, "w", encoding="utf-8") as f:
        f.writelines(new_lines)

    print(f"[TAMAM] Cəmi {updated} kanala loqo əlavə edildi! (Sıralama dəyişmədi)")

if __name__ == "__main__":
    main()
