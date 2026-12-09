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
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

CUSTOM_ORDERED_CHANNELS = [
    # Azərbaycan (sənin sıranla, 1-ci Space TV)
    {
        "name": "Space TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://erlyvideo.izone.az:80/spacetv/mono.m3u8",
    },
    {
        "name": "Dünya TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://stream.dunyatv.az/live/dunyatv.m3u8",
    },
    {
        "name": "İctimai TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://live.itv.az/itv.m3u8",
    },
    {
        "name": "ATV Azərbaycan",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://lives.atv.az:5443/ATV_TV_STREAM/streams/atvcanli.m3u8",
    },
    {
        "name": "Az TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://109.205.166.68/server124/aztv/index3.m3u8?e=1676581573&st=AzGSZjk1DpXY1SLc1m4OvA",
    },
    {
        "name": "Xəzər TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://flussonic.izone.az:80/xezertv/mono.m3u8",
    },
    {
        "name": "ARB TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://flussonic.izone.az:80/arb/mono.m3u8",
    },
    {
        "name": "Kanal S",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://lives.atv.az:5443/KANAL-S/streams/kanals.m3u8",
    },
    {
        "name": "Kanal 17",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://85.132.78.122:8050/hls/stream/index.m3u8",
    },
    {
        "name": "ARB 24",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://flussonic.izone.az:80/arb24/mono.m3u8",
    },
    {
        "name": "Baku TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://rtmp.baku.tv/hls/bakutv.m3u8",
    },
    {
        "name": "Real TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://flussonic.izone.az:80/realtv/mono.m3u8",
    },
    {
        "name": "APA TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://stream.apa.tv/apastream/index.m3u8",
    },
    {
        "name": "Şirvan TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://a8.radyotelekom.com.tr/p/3326/hybrid/play.m3u8",
    },
    {
        "name": "FTV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://stream.ftv.az/live/ftv.m3u8",
    },
    {
        "name": "Ayaz TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://janya-ayaztv.vgcdn.net/ptnr-WebApp/title-Ayaz_TV/v1/vglive-sk-934820/main.m3u8",
    },
    {
        "name": "Azstar TV HD",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://live.livestreamtv.ca/azstar/amlst:azstar/playlist.m3u8",
    },
    {
        "name": "EL TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://85.132.53.162:1935/live/eltv/playlist.m3u8",
    },
    {
        "name": "KNTV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://cdn4.yayin.com.tr/kntv/tracks-v1a1/mono.m3u8",
    },
    {
        "name": "Show Plus",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://rtmp.showplus.tv/hls/myshow.m3u8",
    },
    {
        "name": "Kanal 65 Music",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://v2.catcast.tv/content/47437/seg-25409996-v1-a1/index.m3u8",
    },
    {
        "name": "Könül TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://cdn-konultvazerbaijan.yayin.com.tr:80/konultvazerbaijan/konultvazerbaijan/playlist.m3u8",
    },
    {
        "name": "Son Ümid TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://cdn-sonumidtv.yayin.com.tr/sonumidtv/sonumidtv/playlist.m3u8",
    },
    {
        "name": "Max TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://cdn4.yayin.com.tr/maxtv/tracks-v1a1/mono.m3u8",
    },
    {
        "name": "Mahnı TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://mahnitvonline.xyz/mahnitv/index.m3u8",
    },
    {
        "name": "Music Azerbaijan",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://cdn-sinematv.yayin.com.tr/sinematv/sinematv/playlist.m3u8",
    },
    {
        "name": "Now Music AZ",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://v2.catcast.tv/content/48694/seg-25410024-v1-a1/index.m3u8",
    },
    {
        "name": "Mədəniyyət TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://185.32.44.154/medeniyyet/index.m3u8",
    },
    {
        "name": "Sirius TV HD",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://streamsat.siriushdtv-onlineclap.workers.dev/siriustvhd.m3u8",
    },

    # Türkiyə (sənin sıranla)
    {
        "name": "Kanal 7",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/wlfyj5l.png",
        "url": "https://livetv.radyotvonline.net/kanal7live/kanal7avr/playlist.m3u8",
    },
    {
        "name": "ATV",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/atv/atv_480p.m3u8",
    },
    {
        "name": "Show Türk",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/fdZpGDj.png",
        "url": "https://rmtftbjlne.turknet.ercdn.net/bpeytmnqyp/showturk/showturk.m3u8",
    },
    {
        "name": "Show TV",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/1l7SCCu.png",
        "url": "https://rmtftbjlne.turknet.ercdn.net/bpeytmnqyp/showtv/showtv_1080p.m3u8",
    },
    {
        "name": "Kanal D",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://demiroren.daioncdn.net/kanald/kanald_1080p.m3u8?app=kanald_web",
    },
    {
        "name": "EURO D",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/x9kHsXo.png",
        "url": "https://live.duhnet.tv/S2/HLS_LIVE/eurodnp/playlist.m3u8",
    },
    {
        "name": "Star",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://dogus.daioncdn.net/startv/startv.m3u8?app=a20ac41e-bdc3-4aa1-934d-26b484480ac9",
    },
    {
        "name": "TV8",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/tr/thumb/6/68/Tv8_Yeni_Logo.png/960px-Tv8_Yeni_Logo.png",
        "url": "https://tv8.daioncdn.net/tv8/tv8.m3u8?app=7ddc255a-ef47-4e81-ab14-c0e5f2949788&ce=3",
    },
    {
        "name": "A2",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/NqHla2V.png",
        "url": "http://58.147.140.106:8000/play/a0jj/index.m3u8",
    },
    {
        "name": "TV2",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/tNKPSkO.png",
        "url": "https://freem3u.xyz/api/live/play.m3u8?vid=255",
    },
    {
        "name": "Beyaz TV",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://beyaztv-live.daioncdn.net/beyaztv/beyaztv.m3u8",
    },

    # İdman (ayrı papka / qrup)
    {
        "name": "CBC Sport",
        "group": "İdman",
        "logo": "",
        "url": "http://flussonic.izone.az:80/cbcsporthd/mono.m3u8",
    },
    {
        "name": "İdman Azərbaycan",
        "group": "İdman",
        "logo": "",
        "url": "http://flussonic.izone.az:80/idmanaz/mono.m3u8",
    },
]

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


def check_channel(
    ch: dict,
    hide_dead: bool,
    forced_name: str = "",
    forced_group: str = "",
    forced_logo: str = "",
) -> dict | None:
    name = format_name(str(ch.get("name", "Kanal")), forced_name=forced_name)
    group = forced_group or (str(ch.get("group") or "Xarici Kanallar").replace('"', "").strip() or "Xarici Kanallar")
    logo = forced_logo or str(ch.get("logo") or "").strip()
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

    playlist_title = str(cfg.get("Playlist_title") or DEFAULT_TITLE).strip() or DEFAULT_TITLE
    out_name = str(cfg.get("output_file") or "playlist.m3u").strip() or "playlist.m3u"
    out_path = BASE_DIR / out_name
    hide_dead = bool(cfg.get("hide_dead_channels", True))

    base_channels = [c for c in (cfg.get("channels") or []) if isinstance(c, dict)]
    ext_sources = [u for u in (cfg.get("external_m3u_sources") or []) if isinstance(u, str)]

    all_ext_raw = list(base_channels)
    if ext_sources:
        all_ext_raw.extend(fetch_external_m3u(ext_sources))

    custom_tasks = [
        (item, item["name"], item["group"], item.get("logo", ""), f"custom:{i}", False)
        for i, item in enumerate(CUSTOM_ORDERED_CHANNELS)
    ]

    adult_priority_tasks: list[tuple[dict, str, str, str, str, bool]] = []
    used_indices: set[int] = set()

    for slot_idx, (slot_name, slot_group, slot_aliases) in enumerate(ADULT_PRIORITY_LIST):
        for idx, item in enumerate(all_ext_raw):
            if idx in used_indices:
                continue
            if match_priority_slot(item, slot_name, slot_aliases):
                adult_priority_tasks.append((item, slot_name, slot_group, "", f"adult_priority:{slot_idx}", hide_dead))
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
    for item in sorted(sport_raw, key=sort_by_name):
        final_tasks.append((item, "", "İdman", "", "sport", False))
    for item in sorted(extra_tr_raw, key=sort_by_name):
        final_tasks.append((item, "", "Türkiyə", "", "extra_tr", hide_dead))
    for item in sorted(ru_raw, key=sort_by_name):
        final_tasks.append((item, "", "Rus", "", "ru", hide_dead))
    for item in sorted(kino_raw, key=sort_by_name):
        final_tasks.append((item, "", "Kino Kanalları", "", "kino", hide_dead))
    for item in sorted(foreign_raw, key=sort_by_name):
        final_tasks.append((item, "", "Xarici Kanallar", "", "foreign", hide_dead))

    final_tasks.extend(adult_priority_tasks)
    for item in sorted(adult_raw, key=sort_by_name):
        final_tasks.append((item, "", "18+", "", "adult", hide_dead))

    print(f"Umumi yoxlanacaq kanal sayi: {len(final_tasks)}")

    checked_results = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        for task_meta, res in zip(
            final_tasks,
            ex.map(
                lambda t: check_channel(
                    t[0],
                    t[5],
                    forced_name=t[1],
                    forced_group=t[2],
                    forced_logo=t[3],
                ),
                final_tasks,
            ),
        ):
            checked_results.append((task_meta[4], res))

    unique_working = []
    seen_priority_slots = set()
    seen_urls = set()

    for bucket_tag, res in checked_results:
        if not res:
            continue
        if bucket_tag.startswith(("custom:", "adult_priority:")):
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
