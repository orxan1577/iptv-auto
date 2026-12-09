import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
import requests

BASE_DIR = Path(__file__).resolve().parent
JSON_PATH = BASE_DIR / "channels.json"

MAX_WORKERS = 32
FFMPEG_TIMEOUT = 6
DEFAULT_TITLE = "ORXAN USTA 0508932436"
OWNER_LABEL = "ORXAN USTA 0508932436"
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

ORDERED_PRIORITY_LIST = [
    # 1. Azərbaycan kanalları (dəqiq sıra)
    ("Space TV", "Azərbaycan", ["space tv hd", "space tv"]),
    ("Dünya TV", "Azərbaycan", ["dunya tv", "dünya tv", "dunya tv hd", "dünya tv hd"]),
    ("İctimai TV", "Azərbaycan", ["ictimai tv hd", "ictimai tv", "i̇ctimai tv", "i ctimai tv", "itv"]),
    ("Azad Azərbaycan", "Azərbaycan", ["atv azerbaijan hd", "atv azerbaijan", "azad azərbaycan", "azad azerbaycan", "atv azərbaycan", "atv azerbaycan", "atv az"]),
    ("AzTV", "Azərbaycan", ["aztv hd", "aztv", "az tv", "azərbaycan tv", "azerbaycan tv"]),
    ("Xəzər", "Azərbaycan", ["xazar tv hd", "xazar tv", "xəzər", "xezer", "xəzər tv", "xezer tv", "khazar"]),
    ("ARB", "Azərbaycan", ["arb hd", "arb tv", "arb"]),
    ("Kanal S", "Azərbaycan", ["kanal s hd", "kanal s", "kanals"]),
    ("Kəpəz", "Azərbaycan", ["kəpəz tv", "kepez tv", "kəpəz", "kepez"]),
    ("Qafqaz", "Azərbaycan", ["qafqaz tv", "qafqaz"]),
    ("Şirvan TV", "Azərbaycan", ["şirvan tv", "sirvan tv", "şirvan", "sirvan"]),
    ("ELTV", "Azərbaycan", ["eltv hd", "eltv", "el tv"]),
    ("Naxçıvan TV", "Azərbaycan", ["naxçıvan tv", "naxcivan tv", "naxçıvan", "naxcivan"]),
    ("1TV", "Azərbaycan", ["1tv hd", "1tv", "1 tv", "bir tv"]),
    ("FTV", "Azərbaycan", ["ftv hd", "ftv", "f tv"]),
    ("Araz TV", "Azərbaycan", ["araz tv hd", "araz tv"]),
    ("Real TV", "Azərbaycan", ["real tv hd", "real tv"]),
    ("Baku TV", "Azərbaycan", ["baku tv hd", "baku tv", "bakutv"]),
    ("ARB 24", "Azərbaycan", ["arb24 hd", "arb 24 hd", "arb 24", "arb24"]),
    ("MTV", "Azərbaycan", ["mtv azerbaijan", "mtv azərbaycan", "mtv azerbaycan", "mtv"]),
    ("Balacan TV", "Azərbaycan", ["balacan tv", "balacan"]),
    ("Mədəniyyət", "Azərbaycan", ["medeniyyet tv hd", "mədəniyyət tv", "medeniyyet tv", "mədəniyyət", "medeniyyet"]),
    ("İdman Azərbaycan", "Azərbaycan", ["idman tv hd", "idman tv", "i̇dman azərbaycan", "idman azerbaycan", "i̇dman tv"]),
    ("CBC SPOR", "Azərbaycan", ["cbc sport tv hd", "cbc sport hd", "cbc sport", "cbc spor", "cbcsport"]),
    ("ARB Günəş", "Azərbaycan", ["arb gunes hd", "arb günəş", "arb gunes", "arb gunesh"]),

    # 2. Türkiyə kanalları (dəqiq sıra)
    ("Kanal 7", "Türkiyə", ["kanal7 hd", "kanal 7 hd", "kanal7", "kanal 7"]),
    ("Kanal 7 Avrupa", "Türkiyə", ["kanal7 avrupa", "kanal 7 avrupa", "kanal 7 euro"]),
    ("ATV", "Türkiyə", ["atv hd", "atv türkiye", "atv turkiye", "atv"]),
    ("ATV Avrupa", "Türkiyə", ["atv avrupa", "atv euro"]),
    ("Show Türk", "Türkiyə", ["show türk hd", "show turk hd", "show türk", "show turk", "showturk"]),
    ("Show Max", "Türkiyə", ["show max", "showmax"]),
    ("Show TV", "Türkiyə", ["show tv hd", "show tv"]),
    ("Kanal D", "Türkiyə", ["kanal d hd", "kanal d", "kanald"]),
    ("EURO D", "Türkiyə", ["euro d", "eurod"]),
    ("Star", "Türkiyə", ["star tv hd", "star tv"]),
    ("EUROSTAR", "Türkiyə", ["eurostar", "euro star"]),
    ("TV8", "Türkiyə", ["tv8 hd", "tv 8 hd", "tv8", "tv 8"]),
    ("TV8.5", "Türkiyə", ["tv8.5 hd", "tv8. 5", "tv8.5", "tv 8.5", "tv8 5"]),
    ("A2", "Türkiyə", ["a2 hd", "a2 tv", "a2"]),
    ("TV2", "Türkiyə", ["tv2 hd", "tv2", "tv 2", "teve2"]),
    ("Beyaz TV", "Türkiyə", ["beyaz tv hd", "beyaz tv"]),
    ("TRT 1", "Türkiyə", ["trt 1 hd", "trt1 hd", "trt 1", "trt1"]),
    ("Sine5", "Türkiyə", ["sine5", "sine 5"]),
]

KNOWN_EXTRA_TR_KEYWORDS = [
    "trt ", "a haber", "ahaber", "a spor", "aspor", "habertürk", "haberturk",
    "cnn türk", "cnn turk", "ntv", "halk tv", "szc", "sözcü", "sozcu", "tele1",
    "krt", "flash", "beyaz", "360", "tlc", "dmax", "nat geo", "national geographic",
    "disney", "minika", "cartoon network", "trt çocuk", "trt cocuk", "tjk", "fb tv",
    "gs tv", "beşiktaş", "besiktas", "sports tv", "kral pop", "kral tv", "power",
]

KINO_KEYWORDS = [
    "kino", "cinema", "film", "movie", "movies", "boxoffice", "box office",
    "action", "drama", "comedy", "horror", "thriller", "sci-fi", "classic",
    "sinema", "dizi",
]

RU_KEYWORDS = [
    "russia", "россия", "первый", "нтв", "тнт", "стс", "рен тв", "рен",
    "матч", "мир", "звезда", "твц", "пятница", "ю", "2x2", "суббота",
    "карусель", "мульт", "домашний", "спас", "ru ", " ру",
]

ADULT_KEYWORDS = [
    "xxx", "adult", "erotic", "erotik", "porn", "18+", "hustler", "private",
    "brazzers", "penthouse", "playboy", "redlight", "dorcel", "vivid", "sex",
    "babes", "fetish", "hentai", "cam4", "chaturbate",
]


def normalize_text(s: str) -> str:
    s = (s or "").lower().replace("i̇", "i").replace("ı", "i")
    s = re.sub(r"[^a-z0-9əğüşöç\s\.\+]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def format_name(raw_name: str, forced_name: str = "") -> str:
    if forced_name:
        clean = forced_name.strip()
    else:
        clean = (raw_name or "Kanal").replace("\n", " ").replace("\r", " ").strip() or "Kanal"
    norm = normalize_text(clean)
    if "space" in norm and ("tv" in norm or norm == "space"):
        return OWNER_LABEL
    return clean


def parse_m3u_text(text: str) -> list[dict]:
    items = []
    cur_name = "Kanal"
    cur_group = "Xarici Kanallar"
    cur_logo = ""
    cur_referer = ""

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#EXTINF:"):
            group_m = re.search(r'group-title="([^"]*)"', line)
            logo_m = re.search(r'tvg-logo="([^"]*)"', line)
            ref_m = re.search(r'http-referrer="([^"]*)"', line)
            cur_group = group_m.group(1).strip() if group_m and group_m.group(1).strip() else "Xarici Kanallar"
            cur_logo = logo_m.group(1).strip() if logo_m else ""
            cur_referer = ref_m.group(1).strip() if ref_m else ""
            name_part = line.split(",", 1)[1].strip() if "," in line else "Kanal"
            cur_name = name_part or "Kanal"
        elif not line.startswith("#"):
            if line.startswith(("http://", "https://", "rtmp://", "rtsp://")):
                items.append({
                    "name": cur_name,
                    "group": cur_group,
                    "logo": cur_logo,
                    "referer": cur_referer,
                    "links": [line],
                })
            cur_name = "Kanal"
            cur_group = "Xarici Kanallar"
            cur_logo = ""
            cur_referer = ""
    return items


def fetch_external_m3u(urls: list[str]) -> list[dict]:
    collected = []
    for m3u_url in urls:
        if not isinstance(m3u_url, str) or not m3u_url.startswith(("http://", "https://")):
            continue
        try:
            r = requests.get(m3u_url, headers={"User-Agent": DEFAULT_UA}, timeout=10)
            if r.status_code == 200 and r.text:
                parsed = parse_m3u_text(r.text)
                print(f"Xarici M3U ({m3u_url}): {len(parsed)} kanal")
                collected.extend(parsed)
        except Exception as e:
            print(f"Xarici M3U xetasi ({m3u_url}): {e}")
    return collected


def is_valid_url(u: str) -> bool:
    if not isinstance(u, str):
        return False
    u = u.strip()
    if not u or "YENI_" in u:
        return False
    if not u.startswith(("http://", "https://", "rtmp://", "rtsp://")):
        return False
    p = urlparse(u)
    return bool(p.netloc)


def is_stream_alive(url: str, referer: str = "") -> bool:
    headers = {"User-Agent": DEFAULT_UA}
    if referer and is_valid_url(referer):
        headers["Referer"] = referer

    if url.startswith(("http://", "https://")):
        try:
            resp = requests.get(url, headers=headers, stream=True, timeout=4, allow_redirects=True)
            if resp.status_code in (200, 206):
                chunk = next(resp.iter_content(chunk_size=1024), b"")
                resp.close()
                if len(chunk) > 0:
                    return True
        except Exception:
            pass

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-user_agent",
        DEFAULT_UA,
    ]
    if referer and is_valid_url(referer):
        cmd.extend(["-headers", f"Referer: {referer}\r\n"])
    cmd.extend(["-i", url, "-t", "1", "-f", "null", "-"])

    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=FFMPEG_TIMEOUT,
        )
        return proc.returncode == 0
    except Exception:
        return False


def check_channel(ch: dict, hide_dead: bool, forced_name: str = "", forced_group: str = "") -> dict | None:
    name = format_name(str(ch.get("name", "Kanal")), forced_name=forced_name)
    group = forced_group or (str(ch.get("group") or "Xarici Kanallar").replace('"', "").strip() or "Xarici Kanallar")
    logo = str(ch.get("logo") or "").strip()
    referer = str(ch.get("referer") or ch.get("page_url") or "").strip()

    raw_links = ch.get("links")
    if not isinstance(raw_links, list):
        single = ch.get("url") or ch.get("stream_url") or ch.get("link") or ""
        raw_links = [single] if single else []

    valid_links = []
    seen = set()
    for l in raw_links:
        if isinstance(l, str):
            u = l.strip()
            if is_valid_url(u) and u not in seen:
                seen.add(u)
                valid_links.append(u)

    if not valid_links:
        return None

    if not hide_dead:
        return {
            "name": name,
            "group": group,
            "logo": logo,
            "referer": referer if is_valid_url(referer) else "",
            "url": valid_links[0],
        }

    for u in valid_links:
        if is_stream_alive(u, referer):
            return {
                "name": name,
                "group": group,
                "logo": logo,
                "referer": referer if is_valid_url(referer) else "",
                "url": u,
            }
    return None


def is_wrong_slot_match(cand: str, slot_name: str) -> bool:
    s_norm = normalize_text(slot_name)
    if s_norm in ("dünya tv", "dunya tv"):
        non_az_markers = ["news", "pakistan", "urdu", "arabic", "persian", "farsi", "hindi", "bangla", "iran"]
        if any(m in cand for m in non_az_markers):
            return True
    if s_norm == "arb":
        if "arb 24" in cand or "arb24" in cand or "gunes" in cand or "günəş" in cand:
            return True
    if s_norm == "1tv":
        if "nr1" in cand or "1+1" in cand:
            return True
    return False


def match_priority_slot(item: dict, slot_name: str, slot_aliases: list[str]) -> bool:
    candidates = [normalize_text(str(item.get("name", "")))]
    aliases = item.get("aliases")
    if isinstance(aliases, list):
        for a in aliases:
            if isinstance(a, str):
                candidates.append(normalize_text(a))

    norm_aliases = [normalize_text(x) for x in [slot_name] + slot_aliases if normalize_text(x)]
    for cand in candidates:
        if not cand or is_wrong_slot_match(cand, slot_name):
            continue
        for na in norm_aliases:
            if cand == na or re.search(rf"(?:^|\s){re.escape(na)}(?:$|\s)", cand):
                return True
    return False


def classify_secondary_bucket(item: dict) -> str:
    name_norm = normalize_text(str(item.get("name", "")))
    grp_norm = normalize_text(str(item.get("group", "")))
    url_norm = normalize_text(str((item.get("links") or [""])[0] if isinstance(item.get("links"), list) else item.get("url", "")))
    combined = f"{name_norm} {grp_norm}"

    if any(k in combined for k in ADULT_KEYWORDS) or re.search(r"(?:^|\s)xxx(?:$|\s)", combined):
        return "adult"
    if any(k in combined for k in KINO_KEYWORDS):
        return "kino"
    if any(k in combined for k in KNOWN_EXTRA_TR_KEYWORDS) or "tr.m3u" in url_norm or "türkiyə" in grp_norm or "turkiye" in grp_norm or "turkey" in grp_norm:
        return "extra_tr"
    if any(k in combined for k in RU_KEYWORDS) or re.search(r"[а-яё]", str(item.get("name", "")).lower()) or "ru.m3u" in url_norm or "russia" in grp_norm:
        return "ru"
    return "foreign"


def main() -> None:
    if not JSON_PATH.exists():
        raise FileNotFoundError(f"channels.json tapilmadi: {JSON_PATH}")

    with open(JSON_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    playlist_title = str(cfg.get("Playlist_title") or DEFAULT_TITLE).strip() or DEFAULT_TITLE
    out_name = str(cfg.get("output_file") or "playlist.m3u").strip() or "playlist.m3u"
    out_path = BASE_DIR / out_name
    hide_dead = bool(cfg.get("hide_dead_channels", True))

    base_channels = [c for c in (cfg.get("channels") or []) if isinstance(c, dict)]
    ext_sources = [u for u in (cfg.get("external_m3u_sources") or []) if isinstance(u, str)]

    all_raw = list(base_channels)
    if ext_sources:
        all_raw.extend(fetch_external_m3u(ext_sources))

    ordered_tasks: list[tuple[dict, str, str, str]] = []
    used_indices: set[int] = set()

    for slot_idx, (slot_name, slot_group, slot_aliases) in enumerate(ORDERED_PRIORITY_LIST):
        matched_candidates = []
        for idx, item in enumerate(all_raw):
            if idx in used_indices:
                continue
            if match_priority_slot(item, slot_name, slot_aliases):
                matched_candidates.append((idx, item))
        for idx, item in matched_candidates:
            ordered_tasks.append((item, slot_name, slot_group, f"priority:{slot_idx}"))
            used_indices.add(idx)

    extra_tr_raw = []
    ru_raw = []
    kino_raw = []
    foreign_raw = []
    adult_raw = []

    for idx, item in enumerate(all_raw):
        if idx in used_indices:
            continue
        bucket = classify_secondary_bucket(item)
        if bucket == "extra_tr":
            extra_tr_raw.append(item)
        elif bucket == "ru":
            ru_raw.append(item)
        elif bucket == "kino":
            kino_raw.append(item)
        elif bucket == "adult":
            adult_raw.append(item)
        else:
            foreign_raw.append(item)

    sort_by_name = lambda x: (normalize_text(str(x.get("name", ""))), str(x.get("name", "")))

    final_tasks = list(ordered_tasks)
    for item in sorted(extra_tr_raw, key=sort_by_name):
        final_tasks.append((item, "", "Türkiyə", "extra_tr"))
    for item in sorted(ru_raw, key=sort_by_name):
        final_tasks.append((item, "", "Rus", "ru"))
    for item in sorted(kino_raw, key=sort_by_name):
        final_tasks.append((item, "", "Kino Kanalları", "kino"))
    for item in sorted(foreign_raw, key=sort_by_name):
        final_tasks.append((item, "", "Xarici Kanallar", "foreign"))
    for item in sorted(adult_raw, key=sort_by_name):
        final_tasks.append((item, "", "18+", "adult"))

    print(f"Umumi yoxlanacaq kanal sayi: {len(final_tasks)}")

    checked_results = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        for task_meta, res in zip(
            final_tasks,
            ex.map(
                lambda t: check_channel(t[0], hide_dead, forced_name=t[1], forced_group=t[2]),
                final_tasks,
            ),
        ):
            checked_results.append((task_meta[3], res))

    unique_working = []
    seen_priority_slots = set()
    seen_urls = set()

    for bucket_tag, res in checked_results:
        if not res:
            continue
        if bucket_tag.startswith("priority:"):
            if bucket_tag in seen_priority_slots or res["url"] in seen_urls:
                continue
            seen_priority_slots.add(bucket_tag)
            seen_urls.add(res["url"])
            unique_working.append(res)
        else:
            if res["url"] in seen_urls:
                continue
            seen_urls.add(res["url"])
            unique_working.append(res)

    lines = [f'#EXTM3U xtv-name="{playlist_title}"']
    for item in unique_working:
        extinf = f'#EXTINF:-1 group-title="{item["group"]}"'
        if item["logo"]:
            extinf += f' tvg-logo="{item["logo"]}"'
        extinf += f',{item["name"]}'
        lines.append(extinf)
        if item["referer"]:
            lines.append(f'#EXTVLCOPT:http-referrer={item["referer"]}')
        lines.append(item["url"])

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Islek kanal sayi: {len(unique_working)} | Fayl: {out_path}")


if __name__ == "__main__":
    main()
