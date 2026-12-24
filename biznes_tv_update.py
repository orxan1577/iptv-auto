#!/usr/bin/env python3
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse, urlunparse
import requests

# 0. QORUNAN KANALLAR (Bu kanalların əl ilə qoyduğun linkinə və yerinə skript TOXUNMAYACAQ)
# Həmçinin paneldə kanalın adının sonuna "★" qoysan da avtomatik qorunacaq!
LOCKED_CHANNELS = set()

# 1. Sabit YouTube kanalları (öz yerində qalır, amma linki hər saat yenilənir)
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

EXCLUDE_WORDS = [
    "pubg", "oyun", "game", "gta", "lofi", "relax", "sleep",
    "music", "radio", "radyo", "музыка", "радио", "сон", "стрим игр"
]

BIZNES_OUTPUT = Path("biznes-tv.m3u")
MAIN_PLAYLIST = Path("playlist.m3u")
SOURCES_FILE = Path("sources.json")
BACKUP_POOL_FILE = Path("backup_pool.json")
COOKIES = Path("cookies.txt")

_VERIFY_CACHE = {}


def clean_branding(text):
    if not text:
        return ""
    t = re.sub(r"ᴮ⁻ˡⁱᵛᵉ|ᵇ⁻ˡⁱᵛᵉ", "", text, flags=re.IGNORECASE)
    t = re.sub(r"\bb-?live\b", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\(\s*test\s*\)", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def normalize_url(url):
    """M3U8 linklərini müqayisə üçün təmizləyir."""
    if not url:
        return ""
    url = url.strip()
    try:
        p = urlparse(url)
        query = re.sub(r"checkedby:[^&]+&?", "", p.query).strip("&")
        return urlunparse(("", p.netloc.lower(), p.path.rstrip("/"), p.params, query, ""))
    except Exception:
        return url.lower().rstrip("/")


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
    n_url = normalize_url(url)
    if key not in pool:
        pool[key] = {"name": name, "logo": logo, "group": group, "urls": []}
    else:
        if not pool[key].get("logo") and logo:
            pool[key]["logo"] = logo
        if not pool[key].get("group") and group:
            pool[key]["group"] = group
    existing_norm = {normalize_url(u) for u in pool[key]["urls"]}
    if n_url not in existing_norm:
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
    if url in _VERIFY_CACHE:
        return _VERIFY_CACHE[url]
    ok = False
    try:
        with requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=2, stream=True) as resp:
            if resp.status_code < 400:
                chunk = next(resp.iter_content(chunk_size=512), b"")
                if chunk:
                    text = chunk.decode("utf-8", errors="ignore")
                    ok = ("#EXTM3U" in text) or (resp.headers.get("content-type", "").startswith(("video/", "application/")))
    except Exception:
        ok = False
    _VERIFY_CACHE[url] = ok
    return ok


def is_tokenized_url(url):
    if not url:
        return False
    return bool(re.search(
        r"[?&](?:token|access_token|auth|wmsauthsign|sig|signature|hdnea|hdnts|exp|expires|expire|hmac|jwt|session|sid|md5|st|hash)=",
        url.lower(),
    ))


def find_working_backup(pool_entry, exclude_url=""):
    if not pool_entry:
        return None
    excl_norm = normalize_url(exclude_url)
    urls = pool_entry.get("urls", [])

    # Əvvəlcə tokensiz, sonra tokenli linkləri yoxlayırıq
    non_tokenized = [u for u in urls if not is_tokenized_url(u)]
    tokenized = [u for u in urls if is_tokenized_url(u)]

    found = None
    dead_tokenized = set()

    # 1. Tokensizləri yoxla
    for candidate_url in non_tokenized:
        if normalize_url(candidate_url) == excl_norm:
            continue
        if verify_m3u8(candidate_url):
            found = candidate_url
            break

    # 2. Tokenliləri yoxla: işləyirsə əvəz et, işləmirsə bazadan silmək üçün işarələ
    for candidate_url in tokenized:
        if normalize_url(candidate_url) == excl_norm:
            if not verify_m3u8(candidate_url):
                dead_tokenized.add(candidate_url)
            continue
        if verify_m3u8(candidate_url):
            if not found:
                found = candidate_url
        else:
            dead_tokenized.add(candidate_url)

    # İşləməyən tokenli linkləri arxa bazadan sil
    if dead_tokenized:
        pool_entry["urls"] = [u for u in urls if u not in dead_tokenized]

    return found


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


def normalize_key(name):
    n = clean_branding(name).strip().lower()
    # Azərbaycan / Türk hərflərini sadələşdirir (Showtürk == Showturk, Türkiyə == Turkiye)
    n = n.translate(str.maketrans("əğıöşüç", "egiosuc"))
    # "TR:", "AZ:", "RU:", "EN:", "TR |", "AZ |" kimi ölkə prefikslərini silir
    n = re.sub(r"^(blive-web|az-web|tr-web|ru-web|ex-web|aztr-web|az|tr|ru|uk|cz|de|us|en|sport|yt|ge|lt)\s*[:|\-]\s*", "", n)
    # (1080p), [Geo-blocked], (GEO), ★ kimi hissələri silir
    n = re.sub(r"★|\(.*?\)|\[.*?\]", " ", n)
    # Vergül və nöqtəni rəqəmlər arasında birləşdirir (8,5 == 8.5)
    n = re.sub(r"(\d)[,.](\d)", r"\1\2", n)
    # sinema == cinema eyniləşdirməsi (ATV CINEMA TV == AZ: ATV Sinema)
    n = re.sub(r"\bsinema\b", "cinema", n)
    # Bütün lazımsız keyfiyyət və ölkə sözlərini silir
    n = re.sub(r"\b(hd|fhd|uhd|4k|sd|hq|az|tr|ru|ge|lt|tv|rezerv|orig|original|high|low|backup|alt|yeni|geo|plus|dvbc|turkiye|turkey)\b", " ", n)
    # Yalnız hərf və rəqəmləri saxla, boşluqları tam sil
    n = re.sub(r"[^a-zа-яё0-9]+", "", n)
    return n.strip()


def assign_category(name, old_group=""):
    """Bütün köhnə papkaları silib kanalları 7 təmiz papkaya bölür."""
    n = (name or "").lower()
    g = (old_group or "").lower()
    text = f"{n} {g}"

    # 1. Futbol / İdman
    if any(k in text for k in (
        "sport", "spor", "futbol", "football", "soccer", "match", "матч",
        "idman", "cbc sport", "bein", "tabii spor", "s sport", "tivibu spor",
        "a spor", "trt spor", "eurospor", "eurosport", "setanta", "dazn", "fubo",
        "sky sport", "bt sport", "tnt sport", "eleven", "arena sport", "v sport"
    )):
        return "Futbol"

    # 2. Türk Sinema
    if "playercinema" in text:
        return "Türk Sinema"

    tr_keywords = ("tr:", "tr |", "tr-", "türk", "turk", "türkiye", "turkiye",
                   "sinema", "yesilcam", "yeşilçam", "saban", "şaban", "dizi")
    is_tr_hint = any(k in text for k in tr_keywords) or any(
        k in n for k in (
            "atv", "show", "star tv", "kanal d", "kanal 7", "now tv", "fox",
            "tv8", "tv 8", "trt", "beyaz", "haberturk", "habertürk", "a haber",
            "cnn turk", "cnn türk", "ntv", "sozcu", "sözcü", "teve2", "a2",
            "360", "tlc", "dmax", "tv100", "halk tv", "tele1", "krt",
            "sinema tv", "sinema aksiyon", "sinema komedi", "sinema aile", "sinema yerli"
        )
    )
    if any(k in text for k in ("sinema", "yeşilçam", "yesilcam", "şaban", "saban", "dizi", "filmbox", "movie", "cinema")) and is_tr_hint:
        return "Türk Sinema"

    # 3. Rus Kino
    has_cyrillic = bool(re.search(r"[а-яё]", n))
    is_ru_hint = has_cyrillic or any(k in text for k in ("ru:", "ru |", "ru-", "rus", "россия", "russia"))
    if is_ru_hint and any(k in text for k in (
        "кино", "фильм", "сериал", "kino", "film", "cinema", "movie", "viju",
        "дом кино", "наше новое", "родное кино", "победа", "tv1000", "тв1000",
        "премьера", "комедия", "хит", "боевик", "фантастика", "мелодрама", "драма"
    )):
        return "Rus Kino"

    # 4. Azərbaycan
    if any(k in text for k in (
        "az:", "az |", "az-", "azərbaycan", "azerbaycan", "azerbaijan",
        "aztv", "ictimai", "içtimai", "itv", "xezer", "xəzər", "khazar",
        "space", "arb", "baku tv", "real tv", "biznes tv", "musavat", "müsavat",
        "qafqaz", "dunyatv", "dünya tv", "kanal s", "lider", "medeniyyet",
        "mədəniyyət", "mtv az", "el tv", "apa tv", "xeber", "xəbər", "orxan"
    )):
        return "Azərbaycan"

    # 5. Türk
    if is_tr_hint:
        return "Türk"

    # 6. Rus
    if is_ru_hint:
        return "Rus"

    # 7. Xarici (qalan bütün kanallar)
    return "Xarici"


def load_user_sources():
    if not SOURCES_FILE.exists():
        print("[MƏLUMAT] sources.json tapılmadı — yalnız admin paneldən əlavə etdiyin mənbələr yoxlanılır.")
        return []
    try:
        data = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [s for s in data if isinstance(s, dict) and str(s.get("url", "")).startswith(("http://", "https://"))]
    except Exception as e:
        print(f"[XƏTA-SOURCES] sources.json oxunmadı -> {e}")
    return []


def fetch_user_m3u_channels(user_sources):
    candidates = []
    logo_map = {}
    for src in user_sources:
        url = src["url"].strip()
        try:
            resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
            resp.raise_for_status()
            lines = resp.text.splitlines()
        except Exception as e:
            print(f"[XƏTA-MƏNBƏ] {url} -> {e}")
            continue

        count = 0
        limit = int(src.get("limit", 150))
        tag = str(src.get("tag", "WEB")).strip() or "WEB"
        current = None
        for line in lines:
            line = line.strip()
            if line.startswith("#EXTINF:"):
                comma_idx = line.find(",")
                raw_name = line[comma_idx + 1:].strip() if comma_idx != -1 else ""
                raw_name = clean_branding(re.sub(r"\s*\(.*?\)", "", raw_name))
                logo = extract_attr(line, "tvg-logo")
                raw_group = clean_branding(extract_attr(line, "group-title")) or tag
                group = assign_category(raw_name, raw_group)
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


def main():
    has_cookies = prepare_cookies()
    backup_pool = load_backup_pool()
    user_sources = load_user_sources()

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
                f'#EXTM3U\n{build_extinf(name, group="Azərbaycan")}\n{stream_url}\n',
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

    # 3. Xarici M3U mənbələri — 50-50 paralel yoxlama!
    ext_candidates, logo_map = fetch_user_m3u_channels(user_sources)
    for item in ext_candidates:
        key = normalize_key(item["name"])
        if key:
            best_logo = item["logo"] or logo_map.get(key, "")
            add_to_pool(backup_pool, key, item["name"], item["stream_url"], logo=best_logo, group=item["group"])

    def ext_worker(item):
        ok = verify_m3u8(item["stream_url"])
        return item if ok else None

    with ThreadPoolExecutor(max_workers=50) as executor:
        futures = [executor.submit(ext_worker, item) for item in ext_candidates]
        for fut in as_completed(futures):
            item = fut.result()
            if item:
                key = normalize_key(item["name"])
                if not key:
                    continue
                best_logo = item["logo"] or logo_map.get(key, "")
                if key not in web_streams:
                    web_streams[key] = {
                        "name": item["name"],
                        "url": item["stream_url"],
                        "logo": best_logo,
                        "group": item["group"],
                    }
                    print(f"[OK] ({item['group']}): {item['name']}")
                else:
                    if not web_streams[key]["logo"] and best_logo:
                        web_streams[key]["logo"] = best_logo
                    if is_tokenized_url(web_streams[key]["url"]) and not is_tokenized_url(item["stream_url"]):
                        web_streams[key]["url"] = item["stream_url"]
                        web_streams[key]["group"] = item["group"]

    save_backup_pool(backup_pool)

    if not yt_streams and not web_streams and not backup_pool:
        print("[DAYANDI] Heç bir işlək kanal tapılmadı. Mövcud siyahı qorundu.")
        return 1

    # Köhnə siyahıdakı bütün M3U8 linklərini 50-50 paralel yoxlayıb keşə yazırıq
    old_urls_to_check = set()
    for l in lines:
        ls = l.strip()
        if ls.startswith(("http://", "https://")) and ls not in _VERIFY_CACHE:
            old_urls_to_check.add(ls)

    if old_urls_to_check:
        print(f"[SÜRƏTLİ YOXLAMA] {len(old_urls_to_check)} köhnə link 50-50 paralel yoxlanılır...")
        with ThreadPoolExecutor(max_workers=50) as executor:
            list(executor.map(verify_m3u8, old_urls_to_check))

    # 4. SİYAHINI YERİNDƏ YENİLƏ (Təkrarları backup_pool-a atır + 7 təmiz papkaya bölür)
    updated_lines = []
    matched_keys = set()
    used_norm_urls = set()
    kept_user_count = 0
    dedup_moved_count = 0
    fixed_count = 0
    removed_token_count = 0
    logo_added_count = 0
    i = 0

    while i < len(lines):
        line = lines[i]
        if line.startswith("#EXTINF:"):
            comma_idx = line.find(",")
            ch_name = line[comma_idx + 1:].strip() if comma_idx != -1 else ""
            key = normalize_key(ch_name)
            old_group = extract_attr(line, "group-title")
            new_group = assign_category(ch_name, old_group)

            url_idx = i + 1
            while url_idx < len(lines) and not lines[url_idx].strip() and not lines[url_idx].startswith("#EXTINF:"):
                url_idx += 1

            has_url = url_idx < len(lines) and lines[url_idx].startswith(("http://", "https://"))
            old_url = lines[url_idx].strip() if has_url else ""
            old_norm_url = normalize_url(old_url)

            # Köhnə papkanı silib yeni 7 papkadan birini yazırıq
            new_extinf = set_attr(line, "group-title", new_group)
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

            # ★ və ya LOCKED_CHANNELS — linkinə toxunma, heç vaxt silmə
            if "★" in ch_name or key in LOCKED_CHANNELS:
                updated_lines.append(new_extinf)
                if has_url:
                    updated_lines.append(old_url)
                    used_norm_urls.add(old_norm_url)
                    i = url_idx + 1
                else:
                    i += 1
                matched_keys.add(key)
                kept_user_count += 1
                continue

            # Biznes TV və digər YouTube kanalları artıq siyahıdadırsa, yerində saxlayıb linkini yenilə!
            if key in yt_streams and key not in matched_keys:
                _, yt_url = yt_streams[key]
                updated_lines.append(new_extinf)
                updated_lines.append(yt_url)
                matched_keys.add(key)
                used_norm_urls.add(normalize_url(yt_url))
                kept_user_count += 1
                i = (url_idx + 1) if has_url else (i + 1)
                continue

            # Hər halda mövcud linki ehtiyat bazaya əlavə et
            if old_url:
                add_to_pool(backup_pool, key, ch_name, old_url, logo=current_logo or found_logo, group=new_group)

            # TƏKRAR YOXLAMASI: Eyni M3U8 linki və ya eyni kanal artıq siyahıdadırsa, ehtiyata at
            if (old_norm_url and old_norm_url in used_norm_urls) or (key and key in matched_keys):
                dedup_moved_count += 1
                i = (url_idx + 1) if has_url else (i + 1)
                continue

            is_token_ch = is_tokenized_url(old_url)
            matched_keys.add(key)

            if not old_url or not verify_m3u8(old_url):
                # Əgər ölən köhnə link tokenlidirsə, arxa bazadan da sil
                if is_token_ch and key in backup_pool:
                    backup_pool[key]["urls"] = [
                        u for u in backup_pool[key].get("urls", [])
                        if normalize_url(u) != old_norm_url
                    ]

                replacement = None
                if (
                    key in web_streams
                    and normalize_url(web_streams[key]["url"]) != old_norm_url
                    and normalize_url(web_streams[key]["url"]) not in used_norm_urls
                ):
                    replacement = web_streams[key]["url"]
                if not replacement and key in backup_pool:
                    replacement = find_working_backup(backup_pool[key], exclude_url=old_url)
                if replacement:
                    final_url = replacement
                    fixed_count += 1
                    print(f"[BƏRPA OLUNDU] {ch_name}")
                elif is_token_ch:
                    removed_token_count += 1
                    print(f"[SİLİNDİ-TOKENLİ] {ch_name}")
                    i = (url_idx + 1) if has_url else (i + 1)
                    continue

            updated_lines.append(new_extinf)
            if final_url:
                updated_lines.append(final_url)
                used_norm_urls.add(normalize_url(final_url))
            i = (url_idx + 1) if has_url else (i + 1)
            kept_user_count += 1
            continue

        updated_lines.append(line)
        i += 1

    save_backup_pool(backup_pool)

    # 5a. Sənin siyahında OLMAYAN, amma sources.json mənbələrində işlək olan kanalları əlavə et
    new_web_added = 0
    for key, info in web_streams.items():
        n_url = normalize_url(info["url"])
        if key not in matched_keys and n_url not in used_norm_urls:
            if updated_lines and updated_lines[-1].strip() != "":
                updated_lines.append("")
            updated_lines.append(build_extinf(info["name"], logo=info["logo"], group=info["group"]))
            updated_lines.append(info["url"])
            matched_keys.add(key)
            used_norm_urls.add(n_url)
            new_web_added += 1

    # 5b. Siyahıda OLMAYAN YouTube kanallarını öz uyğun papkalarına əlavə et
    yt_added = 0
    for key, (full_name, new_url) in yt_streams.items():
        if key in matched_keys:
            continue
        if updated_lines and updated_lines[-1].strip() != "":
            updated_lines.append("")
        yt_logo = logo_map.get(key, "")
        yt_group = assign_category(full_name)
        updated_lines.append(build_extinf(full_name, logo=yt_logo, group=yt_group))
        updated_lines.append(new_url)
        matched_keys.add(key)
        yt_added += 1

    MAIN_PLAYLIST.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
    total_backup_links = sum(len(v.get("urls", [])) for v in backup_pool.values())
    print(
        f"Yeniləndi (7 təmiz papka): {kept_user_count} unikal kanal öz yerində "
        f"({dedup_moved_count} təkrar ehtiyata atıldı, {fixed_count} bərpa, "
        f"{removed_token_count} ölü tokenli silindi, {logo_added_count} loqo), "
        f"{new_web_added} yeni kanal, {yt_added} YouTube kanalı | "
        f"Ehtiyat baza (backup_pool.json): {len(backup_pool)} kanal, {total_backup_links} fərqli link."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
