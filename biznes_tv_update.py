#!/usr/bin/env python3
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re
import subprocess
import sys
from pathlib import Path
import requests

# 0. QORUNAN KANALLAR (Bu kanalların əl ilə qoyduğun linkinə və yerinə skript TOXUNMAYACAQ)
# Həmçinin paneldə kanalın adının sonuna "★" qoysan da avtomatik qorunacaq!
LOCKED_CHANNELS = set()

YT_GROUP_NAME = "Yutubdan gələnlər"

# 1. Sabit YouTube kanalları
FIXED_CHANNELS = [
    {"name": "AZ | Biznes TV", "url": "https://youtu.be/FsZ4bLyWRO8"},
    {"name": "AZ | Baku TV", "url": "https://www.youtube.com/live/mvp2P9F5Zbo"},
    {"name": "AZ | Müsavat TV", "url": "https://www.youtube.com/live/sS00wNnDIjQ"},
    {"name": "AZ | Qafqaz TV", "url": "ytsearch1:Qafqaz TV canlı"},
    {"name": "AZ | İctimai TV", "url": "ytsearch1:İctimai TV canlı"},
    {"name": "AZ | Real TV", "url": "ytsearch1:Real TV canlı"},
    {"name": "TR | NOW TV", "url": "https://www.youtube.com/live/Src56IfFFzQ"},
    {"name": "TR | ATV", "url": "https://www.youtube.com/live/HAgaEC2CMyM"},
    {"name": "TR | Kanal D", "url": "ytsearch1:Kanal D canlı yayın"},
    {"name": "TR | STAR TV", "url": "https://www.youtube.com/live/82O6yOy_XwE"},
    {"name": "TR | SHOW TV", "url": "https://www.youtube.com/live/WxeHEn5N1vk"},
    {"name": "TR | SHOW TÜRK", "url": "https://www.youtube.com/live/cbgKyiqOljQ"},
    {"name": "TR | A2", "url": "https://www.youtube.com/live/GqkJcl5S2_A"},
    {"name": "TR | Kanal 7", "url": "https://www.youtube.com/watch?v=2ZohngcS9XA"},
    {"name": "TR | Yeşilçam", "url": "https://www.youtube.com/live/GQ6t0cq2n2c"},
    {"name": "TR | Şaban TV", "url": "https://www.youtube.com/live/AEwNCbcVDEY"},
]

# 2. YouTube canlı yayım axtarışları
SEARCH_CATEGORIES = [
    {"tag": "AZ", "query": "ytsearch10:Azərbaycan canlı yayım TV"},
    {"tag": "AZ", "query": "ytsearch10:canlı efir xeberler azerbaycan"},
    {"tag": "TR", "query": "ytsearch12:canlı yayın haber tv türkiye"},
    {"tag": "TR", "query": "ytsearch10:atv star tv show tv kanal d trt haber canlı yayın"},
    {"tag": "RU", "query": "ytsearch12:прямой эфир новости тв россия"},
    {"tag": "RU", "query": "ytsearch10:россия 24 рбк мир 24 нтв прямой эфир"},
]

# 3. Açıq IPTV və sənin əlavə etdiyin mənbələr (Loqolu mənbələr ön sıradadır)
EXTERNAL_M3U_SOURCES = [
    {"tag": "AZTR-WEB", "url": "http://31.57.108.245:8080/%D0%90%D0%B7%D0%B5%D1%80%D0%B1%D0%B0%D0%B9%D0%B4%D0%B6%D0%B0%D0%BD%D0%A2%D1%83%D1%80%D1%86%D0%B8%D1%8F_1.m3u", "limit": 200},
    {"tag": "AZ-WEB", "url": "https://iptv-org.github.io/iptv/countries/az.m3u", "limit": 40},
    {"tag": "EX-WEB", "url": "http://cyriustv.cc/P9HFDQPPG5HM.m3u", "limit": 150},
    {"tag": "EX-WEB", "url": "http://cyriustv.cc/JHZ52RBDKE7A.m3u", "limit": 150},
    {"tag": "EX-WEB", "url": "http://cyriustv.cc/CXXXU8SDFXAF.m3u", "limit": 150},
    {"tag": "EX-WEB", "url": "http://cyriustv.cc/SZYFAZKDFNKW.m3u", "limit": 150},
    {"tag": "BLIVE-WEB", "url": "https://dl.dropboxusercontent.com/scl/fi/2v6zsqqj1s7fgfo75fjam/Ferzibashirov.txt?rlkey=pl7w61tuo7pjlljv5dd6hma1b&st=lt6s8bn1&dl=1", "limit": 500},
    {"tag": "TR-WEB", "url": "https://iptv-org.github.io/iptv/countries/tr.m3u", "limit": 40},
    {"tag": "RU-WEB", "url": "https://iptv-org.github.io/iptv/countries/ru.m3u", "limit": 40},
]

EXCLUDE_WORDS = [
    "pubg", "oyun", "game", "gta", "lofi", "relax", "sleep",
    "music", "radio", "radyo", "музыка", "радио", "сон", "стрим игр"
]

BIZNES_OUTPUT = Path("biznes-tv.m3u")
MAIN_PLAYLIST = Path("playlist.m3u")
BACKUP_POOL_FILE = Path("backup_pool.json")
COOKIES = Path("cookies.txt")


def clean_branding(text):
    if not text:
        return ""
    t = re.sub(r"ᴮ⁻ˡⁱᵛᵉ|ᵇ⁻ˡⁱᵛᵉ", "", text, flags=re.IGNORECASE)
    t = re.sub(r"\bb-?live\b", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\(\s*test\s*\)", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def load_backup_pool():
    if not BACKUP_POOL_FILE.exists():
        return {}
    try:
        data = json.loads(BACKUP_POOL_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_backup_pool(pool):
    BACKUP_POOL_FILE.write_text(
        json.dumps(pool, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def add_to_pool(pool, key, name, url, logo="", group=""):
    if not key or not url:
        return
    if key not in pool:
        pool[key] = {"name": name, "logo": logo, "group": group, "urls": []}
    else:
        if not pool[key].get("logo") and logo:
            pool[key]["logo"] = logo
        if not pool[key].get("group") and group:
            pool[key]["group"] = group
    if url not in pool[key]["urls"]:
        pool[key]["urls"].append(url)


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
        "--no-check-certificates",
        "--socket-timeout", "10",
        "--js-runtimes", "deno",
    ]
    if has_cookies:
        cmd.extend(["--cookies", str(COOKIES)])
    return cmd


def verify_m3u8(url):
    if not url or not url.startswith(("http://", "https://")):
        return False
    try:
        with requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=3, stream=True) as resp:
            if resp.status_code >= 400:
                return False
            chunk = next(resp.iter_content(chunk_size=512), b"")
            if not chunk:
                return False
            text = chunk.decode("utf-8", errors="ignore")
            return ("#EXTM3U" in text) or (resp.headers.get("content-type", "").startswith(("video/", "application/")))
    except Exception:
        return False


def is_tokenized_url(url):
    if not url:
        return False
    return bool(re.search(
        r"[?&](?:token|access_token|auth|wmsauthsign|sig|signature|hdnea|hdnts|exp|expires|expire|hmac|jwt|session|sid|md5|st|hash)=",
        url.lower(),
    ))


def find_working_backup(pool_entry, exclude_url="", allow_tokenized=False):
    if not pool_entry:
        return None
    for candidate_url in pool_entry.get("urls", []):
        if candidate_url == exclude_url:
            continue
        if not allow_tokenized and is_tokenized_url(candidate_url):
            continue
        if verify_m3u8(candidate_url):
            return candidate_url
    return None


def fetch_stream_by_url(yt_url, has_cookies, is_search=False):
    cmd = base_cmd(has_cookies)
    if is_search:
        cmd.extend(["--match-filter", "is_live"])
    cmd.extend(["-f", "b[protocol^=m3u8]/96/95/94/93/92/91/b", "-g", yt_url])

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        print(f"[XƏTA-TIMEOUT] {yt_url}")
        return None

    urls = [
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip().startswith(("https://", "http://"))
    ]
    if not urls:
        err = (result.stderr or "").strip().splitlines()
        short_err = err[-1] if err else "boş cavab"
        print(f"[XƏTA-YTDLP] {yt_url} -> {short_err}")
        return None

    if "googlevideo.com" in urls[0] or ".m3u8" in urls[0]:
        return urls[0]
    if not verify_m3u8(urls[0]):
        print(f"[XƏTA-M3U8] {yt_url} -> link açılmadı")
        return None
    return urls[0]


def fast_search_live_ids(tag, query, has_cookies):
    cmd = base_cmd(has_cookies) + [
        "--flat-playlist",
        "--dump-json",
        query,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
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


def extract_attr(extinf_line, attr_name):
    m = re.search(rf'{attr_name}="([^"]*)"', extinf_line, flags=re.IGNORECASE)
    return m.group(1).strip() if m else ""


def set_attr(extinf_line, attr_name, value):
    if not value:
        return extinf_line
    if re.search(rf'{attr_name}="[^"]*"', extinf_line, flags=re.IGNORECASE):
        return re.sub(rf'{attr_name}="[^"]*"', f'{attr_name}="{value}"', extinf_line, flags=re.IGNORECASE)
    comma_idx = extinf_line.find(",")
    if comma_idx != -1:
        return f'{extinf_line[:comma_idx]} {attr_name}="{value}"{extinf_line[comma_idx:]}'
    return extinf_line


def build_extinf(name, logo="", group=""):
    parts = ["#EXTINF:-1"]
    if logo:
        parts.append(f'tvg-logo="{logo}"')
    if group:
        parts.append(f'group-title="{group}"')
    return f'{" ".join(parts)},{name}'


def fetch_external_m3u_channels():
    all_sources = list(EXTERNAL_M3U_SOURCES)
    sources_file = Path("sources.json")
    if sources_file.exists():
        try:
            extra_sources = json.loads(sources_file.read_text(encoding="utf-8"))
            if isinstance(extra_sources, list):
                all_sources.extend(extra_sources)
        except Exception:
            pass

    candidates = []
    logo_map = {}
    for src in all_sources:
        try:
            resp = requests.get(src["url"], headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
            resp.raise_for_status()
            lines = resp.text.splitlines()
        except Exception as e:
            print(f"[XƏTA-MƏNBƏ] {src['url']} -> {e}")
            continue

        count = 0
        limit = int(src.get("limit", 150))
        tag = src.get("tag", "WEB")
        current = None
        for line in lines:
            line = line.strip()
            if line.startswith("#EXTINF:"):
                comma_idx = line.find(",")
                raw_name = line[comma_idx + 1:].strip() if comma_idx != -1 else ""
                raw_name = clean_branding(re.sub(r"\s*\(.*?\)", "", raw_name))
                logo = extract_attr(line, "tvg-logo")
                group = clean_branding(extract_attr(line, "group-title")) or tag
                if raw_name and logo:
                    k = normalize_key(raw_name)
                    if k and k not in logo_map:
                        logo_map[k] = logo
                current = {"name": raw_name, "logo": logo, "group": group, "tag": tag} if raw_name else None
            elif line.startswith(("http://", "https://")) and current:
                current["stream_url"] = line
                candidates.append(current)
                current = None
                count += 1
                if count >= limit:
                    break
    return candidates, logo_map


def normalize_key(name):
    n = clean_branding(name).strip().lower()
    for p in ("blive-web |", "az-web |", "tr-web |", "ru-web |", "ex-web |", "aztr-web |", "az |", "tr |", "ru |", "sport |", "yt |"):
        if n.startswith(p):
            n = n[len(p):].strip()
            break
    n = re.sub(r"★|\(.*?\)|\[.*?\]", " ", n)
    n = re.sub(r"\b(hd|fhd|uhd|4k|sd|az|dvbc|tv|rezerv)\b", " ", n)
    n = re.sub(r"[^a-zа-яёəğıiöşü0-9]+", " ", n)
    return n.strip()


def main():
    has_cookies = prepare_cookies()
    backup_pool = load_backup_pool()

    if MAIN_PLAYLIST.exists():
        lines = MAIN_PLAYLIST.read_text(encoding="utf-8", errors="ignore").splitlines()
    else:
        lines = ["#EXTM3U"]

    if not lines or not lines[0].startswith("#EXTM3U"):
        lines.insert(0, "#EXTM3U")

    yt_streams = {}
    web_streams = {}
    seen_ids = set()

    # 1. Sabit YouTube kanalları
    def fixed_worker(idx, ch):
        is_search = ch["url"].startswith("ytsearch")
        s_url = fetch_stream_by_url(ch["url"], has_cookies, is_search=is_search)
        return idx, ch["name"], s_url

    fixed_results = {}
    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = [executor.submit(fixed_worker, idx, ch) for idx, ch in enumerate(FIXED_CHANNELS)]
        for fut in as_completed(futures):
            idx, name, stream_url = fut.result()
            if stream_url:
                fixed_results[idx] = (name, stream_url)

    for idx in sorted(fixed_results.keys()):
        name, stream_url = fixed_results[idx]
        key = normalize_key(name)
        yt_streams[key] = (name, stream_url)
        print(f"[OK] Sabit YT: {name}")
        if "biznes" in key:
            BIZNES_OUTPUT.write_text(
                f'#EXTM3U\n{build_extinf(name, group=YT_GROUP_NAME)}\n{stream_url}\n',
                encoding="utf-8",
            )

    # 2. YouTube canlı yayım axtarışları
    yt_candidates = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        search_futures = [
            executor.submit(fast_search_live_ids, cat["tag"], cat["query"], has_cookies)
            for cat in SEARCH_CATEGORIES
        ]
        for fut in as_completed(search_futures):
            for item in fut.result():
                key = normalize_key(item["name"])
                if item["id"] in seen_ids or key in yt_streams:
                    continue
                seen_ids.add(item["id"])
                yt_candidates.append(item)

    def yt_worker(item):
        s_url = fetch_stream_by_url(item["url"], has_cookies, is_search=False)
        return item["name"], s_url

    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = [executor.submit(yt_worker, item) for item in yt_candidates]
        for fut in as_completed(futures):
            name, stream_url = fut.result()
            if stream_url:
                key = normalize_key(name)
                if key not in yt_streams:
                    yt_streams[key] = (name, stream_url)
                    print(f"[OK] YT: {name}")

    # 3. Xarici mənbələri yığ: HƏR BİR FƏRQLİ m3u8 linkini backup_pool.json-da saxla!
    ext_candidates, logo_map = fetch_external_m3u_channels()
    for item in ext_candidates:
        key = normalize_key(item["name"])
        if key:
            best_logo = item["logo"] or logo_map.get(key, "")
            add_to_pool(backup_pool, key, item["name"], item["stream_url"], logo=best_logo, group=item["group"])

    def ext_worker(item):
        ok = verify_m3u8(item["stream_url"])
        return item if ok else None

    with ThreadPoolExecutor(max_workers=32) as executor:
        futures = [executor.submit(ext_worker, item) for item in ext_candidates]
        for fut in as_completed(futures):
            item = fut.result()
            if item:
                key = normalize_key(item["name"])
                if not key:
                    continue
                best_logo = item["logo"] or logo_map.get(key, "")
                # Əsas playlist üçün hər kanaldan yalnız 1 işləyən link saxla (tokensizə üstünlük ver)
                if key not in web_streams:
                    web_streams[key] = {
                        "name": item["name"],
                        "url": item["stream_url"],
                        "logo": best_logo,
                        "group": item["group"],
                    }
                    print(f"[OK] WEB ({item['group']}): {item['name']}")
                else:
                    if not web_streams[key]["logo"] and best_logo:
                        web_streams[key]["logo"] = best_logo
                    # Əvvəlki tokenli idisə, tokensiz linklə əvəz et
                    if is_tokenized_url(web_streams[key]["url"]) and not is_tokenized_url(item["stream_url"]):
                        web_streams[key]["url"] = item["stream_url"]
                        web_streams[key]["group"] = item["group"]

    save_backup_pool(backup_pool)

    if not yt_streams and not web_streams and not backup_pool:
        return 1

    # 4. SİYAHINI YERİNDƏ YENİLƏ (Eyni m3u8 dublikatı olmadan + tokenli qoruması + backup_pool bərpası)
    yt_auto_prefixes = ("az |", "tr |", "ru |", "sport |", "yt |")
    updated_lines = []
    matched_keys = set()
    used_urls = set()
    kept_user_count = 0
    fixed_count = 0
    logo_added_count = 0
    i = 0

    while i < len(lines):
        line = lines[i]
        if line.startswith("#EXTINF:"):
            comma_idx = line.find(",")
            ch_name = line[comma_idx + 1:].strip() if comma_idx != -1 else ""
            ch_lower = ch_name.lower()
            key = normalize_key(ch_name)

            url_idx = i + 1
            while url_idx < len(lines) and not lines[url_idx].strip() and not lines[url_idx].startswith("#EXTINF:"):
                url_idx += 1

            has_url = url_idx < len(lines) and lines[url_idx].startswith(("http://", "https://"))
            old_url = lines[url_idx].strip() if has_url else ""

            is_auto_yt = (f'group-title="{YT_GROUP_NAME}"' in line) or ch_lower.startswith(yt_auto_prefixes)
            if is_auto_yt and "★" not in ch_name and key not in LOCKED_CHANNELS:
                i = (url_idx + 1) if has_url else (i + 1)
                continue

            new_extinf = line
            final_url = old_url

            # Loqo əlavə et
            current_logo = extract_attr(new_extinf, "tvg-logo")
            found_logo = ""
            if key in web_streams and web_streams[key]["logo"]:
                found_logo = web_streams[key]["logo"]
            elif key in logo_map:
                found_logo = logo_map[key]
            elif key in backup_pool and backup_pool[key].get("logo"):
                found_logo = backup_pool[key]["logo"]

            if not current_logo and found_logo:
                new_extinf = set_attr(new_extinf, "tvg-logo", found_logo)
                logo_added_count += 1

            # ★ və ya LOCKED_CHANNELS — linkinə toxunma
            if "★" in ch_name or key in LOCKED_CHANNELS:
                updated_lines.append(new_extinf)
                if has_url:
                    updated_lines.append(old_url)
                    used_urls.add(old_url)
                    i = url_idx + 1
                else:
                    i += 1
                matched_keys.add(key)
                kept_user_count += 1
                continue

            # Sənin mövcud kanalının linkini yoxla; işləmirsə yalnız TOKENSİZ linklə bərpa et!
            if old_url:
                add_to_pool(backup_pool, key, ch_name, old_url, logo=current_logo or found_logo)

            matched_keys.add(key)
            if not old_url or not verify_m3u8(old_url):
                replacement = None
                if (
                    key in web_streams
                    and web_streams[key]["url"] != old_url
                    and not is_tokenized_url(web_streams[key]["url"])
                ):
                    replacement = web_streams[key]["url"]
                if not replacement and key in backup_pool:
                    replacement = find_working_backup(
                        backup_pool[key], exclude_url=old_url, allow_tokenized=False
                    )
                if replacement:
                    final_url = replacement
                    fixed_count += 1
                    print(f"[BƏRPA OLUNDU] {ch_name}")

            updated_lines.append(new_extinf)
            if final_url:
                updated_lines.append(final_url)
                used_urls.add(final_url)
            i = (url_idx + 1) if has_url else (i + 1)
            kept_user_count += 1
            continue

        updated_lines.append(line)
        i += 1

    save_backup_pool(backup_pool)

    # 5a. Sənin siyahında OLMAYAN kanallardan yalnız 1 ədəd işləyən linki əlavə et (qalan m3u8-lər backup_pool-da qalır!)
    new_web_added = 0
    for key, info in web_streams.items():
        if key not in matched_keys and info["url"] not in used_urls:
            if updated_lines and updated_lines[-1].strip() != "":
                updated_lines.append("")
            updated_lines.append(build_extinf(info["name"], logo=info["logo"], group=info["group"]))
            updated_lines.append(info["url"])
            matched_keys.add(key)
            used_urls.add(info["url"])
            new_web_added += 1

    # 5b. BÜTÜN YouTube kanallarını ən axıra ("Yutubdan gələnlər" papkasına) əlavə et
    yt_added = 0
    for key, (full_name, new_url) in yt_streams.items():
        if updated_lines and updated_lines[-1].strip() != "":
            updated_lines.append("")
        yt_logo = logo_map.get(key, "")
        updated_lines.append(build_extinf(full_name, logo=yt_logo, group=YT_GROUP_NAME))
        updated_lines.append(new_url)
        yt_added += 1

    MAIN_PLAYLIST.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
    total_backup_links = sum(len(v.get("urls", [])) for v in backup_pool.values())
    print(
        f"Yeniləndi: {kept_user_count} kanal öz yerində ({fixed_count} bərpa, {logo_added_count} loqo), "
        f"{new_web_added} yeni kanal, {yt_added} YouTube kanalı | "
        f"Ehtiyat baza (backup_pool.json): {len(backup_pool)} kanal, {total_backup_links} fərqli link."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
