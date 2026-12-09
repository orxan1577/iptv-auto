import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse, urljoin
import requests

BASE_DIR = Path(__file__).resolve().parent
JSON_PATH = BASE_DIR / "channels.json"

MAX_WORKERS = 32
FFMPEG_TIMEOUT = 6
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

ADULT_PRIORITY_LIST = [
    ("Redlight HD", "18+", ["redlight hd", "redlight"]),
    ("Private TV", "18+", ["private tv", "private hd", "private"]),
    ("Dorcel TV", "18+", ["dorcel tv", "dorcel hd", "dorcel"]),
    ("Playboy TV", "18+", ["playboy tv", "playboy"]),
    ("Blue Hustler", "18+", ["blue hustler", "hustler hd", "hustler tv", "hustler"]),
    ("Brazzers TV Europe", "18+", ["brazzers tv europe", "brazzers tv", "brazzers"]),
]

SPORT_KEYWORDS = [
    "sport", "sports", "spor", "idman", "cbc sport", "cbc spor",
    "a spor", "aspor", "fb tv", "gs tv", "beşiktaş", "besiktas",
    "sports tv", "tjk", "setanta", "bein sports", "матч", "match",
]

KNOWN_EXTRA_TR_KEYWORDS = [
    "trt ", "a haber", "ahaber", "habertürk", "haberturk",
    "cnn türk", "cnn turk", "ntv", "halk tv", "szc", "sözcü", "sozcu", "tele1",
    "krt", "flash", "beyaz", "360", "tlc", "dmax", "nat geo", "national geographic",
    "disney", "minika", "cartoon network", "trt çocuk", "trt cocuk",
    "kral pop", "kral tv", "power",
]

KINO_KEYWORDS = [
    "kino", "cinema", "film", "movie", "movies", "boxoffice", "box office",
    "action", "drama", "comedy", "horror", "thriller", "sci-fi", "classic",
    "sinema", "dizi",
]

RU_KEYWORDS = [
    "russia", "россия", "первый", "нтв", "тнт", "стс", "рен тв", "рен",
    "мир", "звезда", "твц", "пятница", "ю", "2x2", "суббота",
    "карусель", "мульт", "домашний", "спас", "ru ", " ру",
]

ADULT_KEYWORDS = [
    "redlight", "private", "dorcel", "playboy", "hustler", "brazzers",
    "penthouse", "vivid", "hentai",
]

M3U8_RE = re.compile(r"""https?://[^\s"'<>\\]+\.m3u8(?:[^\s"'<>\\]*)?""", re.I)


def normalize_text(s: str) -> str:
    s = (s or "").lower().replace("i̇", "i").replace("ı", "i")
    s = re.sub(r"[^a-z0-9əğüşöç\s\.\+]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def format_name(raw_name: str, forced_name: str = "") -> str:
    if forced_name:
        return forced_name.strip()
    return (raw_name or "Kanal").replace("\n", " ").replace("\r", " ").strip() or "Kanal"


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
            r = requests.get(m3u_url, headers={"User-Agent": DEFAULT_UA}, timeout=12)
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


def find_replacement_url(
    name: str,
    referer: str,
    current_urls: list[str],
    fallback_candidates: dict[str, list[str]] | None,
) -> str | None:
    if not fallback_candidates:
        return None

    norm_name = normalize_text(name)
    if not norm_name:
        return None

    tried = set(current_urls)
    candidate_pool: list[str] = []

    for key, urls in fallback_candidates.items():
        if not key or key.startswith("__"):
            continue
        if key == norm_name or (len(norm_name) >= 3 and (norm_name in key or key in norm_name)):
            candidate_pool.extend(urls)

    for cand in candidate_pool:
        if not isinstance(cand, str):
            continue
        u = cand.strip()
        if not is_valid_url(u) or u in tried:
            continue
        tried.add(u)
        if is_stream_alive(u, referer or u):
            return u

    return None


def check_channel(
    ch: dict,
    forced_name: str = "",
    forced_group: str = "",
    forced_logo: str = "",
    fallback_candidates: dict[str, list[str]] | None = None,
) -> dict | None:
    name = format_name(str(ch.get("name", "Kanal")), forced_name=forced_name)
    group = forced_group or (str(ch.get("group") or "Xarici Kanallar").replace('"', "").strip() or "Xarici Kanallar")
    logo = forced_logo or str(ch.get("logo") or "").strip()
    referer = str(ch.get("referer") or ch.get("page_url") or ch.get("official_url") or "").strip()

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

    for u in valid_links:
        if is_stream_alive(u, referer):
            return {
                "name": name,
                "group": group,
                "logo": logo,
                "referer": referer if is_valid_url(referer) else "",
                "url": u,
            }

    replacement = find_replacement_url(name, referer, valid_links, fallback_candidates)
    if replacement:
        return {
            "name": name,
            "group": group,
            "logo": logo,
            "referer": referer if is_valid_url(referer) else "",
            "url": replacement,
        }

    return None


def match_priority_slot(item: dict, slot_name: str, slot_aliases: list[str]) -> bool:
    candidates = [normalize_text(str(item.get("name", "")))]
    aliases = item.get("aliases")
    if isinstance(aliases, list):
        for a in aliases:
            if isinstance(a, str):
                candidates.append(normalize_text(a))

    norm_aliases = [normalize_text(x) for x in [slot_name] + slot_aliases if normalize_text(x)]
    for cand in candidates:
        if not cand:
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

    if any(re.search(rf"(?:^|\s){re.escape(k)}(?:$|\s)", combined) for k in ADULT_KEYWORDS):
        return "adult"
    if any(k in combined for k in SPORT_KEYWORDS):
        return "sport"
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

    out_name = str(cfg.get("output_file") or "playlist.m3u").strip() or "playlist.m3u"
    out_path = BASE_DIR / out_name

    custom_ordered = [c for c in (cfg.get("channels") or []) if isinstance(c, dict)]
    ext_sources = [
        u for u in (cfg.get("external_m3u_sources") or cfg.get("sources") or [])
        if isinstance(u, str)
    ]
    portals = [u for u in (cfg.get("portals") or []) if isinstance(u, str)]

    fallback_by_name: dict[str, list[str]] = {}
    for p_url in portals:
        try:
            r = requests.get(p_url, headers={"User-Agent": DEFAULT_UA, "Referer": p_url}, timeout=10)
            if r.status_code == 200 and r.text:
                for m in M3U8_RE.findall(r.text):
                    u = urljoin(p_url, m.replace("\\/", "/"))
                    fallback_by_name.setdefault("__portal__", []).append(u)
        except Exception:
            pass

    all_ext_raw: list[dict] = []
    if ext_sources:
        all_ext_raw.extend(fetch_external_m3u(ext_sources))

    for item in all_ext_raw:
        k = normalize_text(str(item.get("name", "")))
        links = item.get("links") if isinstance(item.get("links"), list) else ([item.get("url")] if item.get("url") else [])
        if k:
            for l in links:
                if isinstance(l, str) and is_valid_url(l):
                    fallback_by_name.setdefault(k, []).append(l.strip())

    # Hər kanalın öz sabit mövqeyini qorumaq üçün tag veririk
    custom_tasks = [
        (item, item["name"], item.get("group", "Azərbaycan"), item.get("logo", ""), f"custom:{i:05d}")
        for i, item in enumerate(custom_ordered)
    ]

    adult_priority_tasks: list[tuple[dict, str, str, str, str]] = []
    used_indices: set[int] = set()

    for slot_idx, (slot_name, slot_group, slot_aliases) in enumerate(ADULT_PRIORITY_LIST):
        for idx, item in enumerate(all_ext_raw):
            if idx in used_indices:
                continue
            if match_priority_slot(item, slot_name, slot_aliases):
                adult_priority_tasks.append((item, slot_name, slot_group, "", f"adult_priority:{slot_idx:05d}"))
                used_indices.add(idx)

    sport_raw = []
    extra_tr_raw = []
    ru_raw = []
    kino_raw = []
    foreign_raw = []
    adult_raw = []

    for idx, item in enumerate(all_ext_raw):
        if idx in used_indices:
            continue
        bucket = classify_secondary_bucket(item)
        if bucket == "sport":
            sport_raw.append(item)
        elif bucket == "extra_tr":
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

    final_tasks = list(custom_tasks)
    for seq, item in enumerate(sorted(sport_raw, key=sort_by_name)):
        final_tasks.append((item, "", "İdman", "", f"sport:{seq:05d}"))
    for seq, item in enumerate(sorted(extra_tr_raw, key=sort_by_name)):
        final_tasks.append((item, "", "Türkiyə", "", f"extra_tr:{seq:05d}"))
    for seq, item in enumerate(sorted(ru_raw, key=sort_by_name)):
        final_tasks.append((item, "", "Rus", "", f"ru:{seq:05d}"))
    for seq, item in enumerate(sorted(kino_raw, key=sort_by_name)):
        final_tasks.append((item, "", "Kino Kanalları", "", f"kino:{seq:05d}"))
    for seq, item in enumerate(sorted(foreign_raw, key=sort_by_name)):
        final_tasks.append((item, "", "Xarici Kanallar", "", f"foreign:{seq:05d}"))

    final_tasks.extend(adult_priority_tasks)
    for seq, item in enumerate(sorted(adult_raw, key=sort_by_name)):
        final_tasks.append((item, "", "18+", "", f"adult:{seq:05d}"))

    print(f"Umumi yoxlanacaq kanal sayi: {len(final_tasks)}")

    checked_results = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        for task_meta, res in zip(
            final_tasks,
            ex.map(
                lambda t: check_channel(
                    t[0],
                    forced_name=t[1],
                    forced_group=t[2],
                    forced_logo=t[3],
                    fallback_candidates=fallback_by_name,
                ),
                final_tasks,
            ),
        ):
            if res:
                res["_order_key"] = task_meta[4]
                checked_results.append(res)

    # İşlək kanalları öz orijinal sıra açarına görə yerləşdiririk
    checked_results.sort(key=lambda x: x["_order_key"])

    unique_working = []
    seen_slots = set()
    seen_urls = set()

    for res in checked_results:
        order_key = res["_order_key"]
        if order_key.startswith(("custom:", "adult_priority:")):
            if order_key in seen_slots or res["url"] in seen_urls:
                continue
            seen_slots.add(order_key)
            seen_urls.add(res["url"])
            unique_working.append(res)
        else:
            if res["url"] in seen_urls:
                continue
            seen_urls.add(res["url"])
            unique_working.append(res)

    lines = ["#EXTM3U"]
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
