
import json
import re
import shutil
import time
from pathlib import Path
from datetime import datetime
from urllib.request import Request, urlopen
from urllib.parse import urlparse, urljoin, parse_qs
from urllib.error import URLError, HTTPError
from concurrent.futures import ThreadPoolExecutor, as_completed

# =====================================================
# ƏSAS TƏNZİMLƏMƏLƏR
# =====================================================

BASE_DIR = Path(__file__).resolve().parent

INPUT_FILE = BASE_DIR / "channels.json"
CACHE_FILE = BASE_DIR / "known_channels.json"
OUTPUT_DIR = BASE_DIR / "playlists"
BACKUP_DIR = BASE_DIR / "backups"

MAX_CHANNELS = 1000
MAX_EUROPE_CHANNELS = 20
MAX_WORKERS = 12
TIMEOUT = 8
MAX_PORTAL_PAGES = 25

# Əvvəlki kodundakı portal ünvanlarını buraya əlavə et.
# Yalnız açıq və istifadəsinə icazə verilən səhifələr.
PORTAL_URLS = [
    # "https://portal-unvani.example/",
]

# Açıq ictimai M3U siyahısı.
# Bu, yayımçıların rəsmi siyahısı deyil, icma siyahısıdır.
PUBLIC_M3U_SOURCES = [
    "https://iptv-org.github.io/iptv/index.m3u"
]

# Yayımçıların özlərinin təqdim etdiyi açıq M3U ünvanlarını
# bu siyahıya əlavə edə bilərsən.
OFFICIAL_M3U_SOURCES = [
    # "https://official-source.example/channels.m3u"
]

GROUPS = [
    "Azərbaycan",
    "Türkiyə",
    "Rusiya",
    "Futbol",
    "Avropa futbol",
    "Avropa",
    "Heyvanlar aləmi",
    "Türk kino",
    "Rus kino",
    "Digər"
]

# Avropa qovluğuna yalnız bu 20 kanal adı qəbul edilir.
EUROPE_CHANNELS = [
    "ARTE",
    "ZDF",
    "Das Erste",
    "France 24",
    "TV5MONDE",
    "Rai News 24",
    "Rai 1",
    "RTP 1",
    "RTP 3",
    "TVE",
    "Canal 24 Horas",
    "NOS",
    "BVN",
    "ORF 1",
    "ORF 2",
    "SRF 1",
    "SRF info",
    "ČT24",
    "TVP Info",
    "SVT1"
]

# Avropa ölkələrinin ISO kodları
EUROPE_COUNTRIES = {
    "AT", "BE", "BG", "CH", "CY", "CZ", "DE",
    "DK", "EE", "ES", "FI", "FR", "GB", "GR",
    "HR", "HU", "IE", "IS", "IT", "LT", "LU",
    "LV", "MT", "NL", "NO", "PL", "PT", "RO",
    "RS", "SE", "SI", "SK", "UA"
}

SPORT_WORDS = [
    "sport", "sports", "futbol", "football",
    "soccer", "eurosport", "arena sport",
    "sport klub", "sky sport", "sport tv",
    "match tv", "match!", "bein sports",
    "trt spor", "a spor", "s sport",
    "dazn", "canal+ sport", "tnt sports"
]

ANIMAL_WORDS = [
    "animal", "animals", "nature", "wildlife",
    "nat geo wild", "national geographic wild",
    "animal planet", "discovery nature"
]

TURK_CINEMA_WORDS = [
    "turk sinema", "turkish cinema",
    "turk kino", "yesilcam", "yeşilçam"
]

RUS_CINEMA_WORDS = [
    "russian cinema", "rus kino",
    "кино", "киноканал", "фильм"
]

ARABIC_WORDS = [
    "arabic", "arab", "العربية",
    "السعودية", "مصر", "دبي"
]

# =====================================================
# FAYL ƏMƏLİYYATLARI
# =====================================================

def load_json(path, default):
    try:
        if path.exists():
            with path.open("r", encoding="utf-8") as file:
                return json.load(file)
    except (OSError, json.JSONDecodeError):
        print("JSON oxunmadı:", path.name)

    return default


def save_json(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")

    with temp.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)

    temp.replace(path)


def create_backup():
    playlist = OUTPUT_DIR / "playlist.m3u"

    if not playlist.exists():
        return

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    shutil.copy2(
        playlist,
        BACKUP_DIR / f"playlist_{stamp}.m3u"
    )


# =====================================================
# MƏTN VƏ KANAL EMALI
# =====================================================

def clean_text(value):
    value = str(value or "").strip()
    value = re.sub(r"[\r\n\t]", " ", value)
    return value[:150]


def normalize_name(value):
    value = clean_text(value).casefold()
    value = re.sub(r"[^a-z0-9а-яёçğıöşüčćžšáéíóúñ ]", "", value)
    return re.sub(r"\s+", " ", value).strip()


def normalize_channel(item):
    if not isinstance(item, dict):
        return None

    name = clean_text(
        item.get("name")
        or item.get("title")
        or item.get("channel")
    )

    url = str(
        item.get("url")
        or item.get("link")
        or item.get("stream")
        or ""
    ).strip()

    if not name or not url:
        return None

    if not url.startswith(("http://", "https://")):
        return None

    # Giriş və qoruma parametrləri tələb edən linkləri qəbul etmirik.
    query = parse_qs(urlparse(url).query)

    protected_params = {
        "token", "access_token", "auth",
        "authorization", "signature", "password"
    }

    if any(key.lower() in protected_params for key in query):
        return None

    return {
        "name": name,
        "url": url,
        "group": clean_text(item.get("group") or item.get("category")),
        "country": clean_text(item.get("country") or ""),
        "language": clean_text(item.get("language") or "")
    }


def read_channels():
    data = load_json(INPUT_FILE, [])

    if isinstance(data, dict):
        data = data.get("channels", [])

    if not isinstance(data, list):
        print("channels.json formatı düzgün deyil.")
        return []

    result = []

    for item in data:
        channel = normalize_channel(item)

        if channel:
            result.append(channel)

    return result


def read_cache():
    data = load_json(CACHE_FILE, [])

    if not isinstance(data, list):
        return []

    result = []

    for item in data:
        channel = normalize_channel(item)

        if channel:
            result.append(channel)

    return result


# =====================================================
# M3U OXUMA
# =====================================================

def parse_m3u_attributes(line):
    return dict(
        re.findall(r'([\w-]+)="([^"]*)"', line)
    )


def parse_m3u_text(content):
    result = []
    lines = content.splitlines()

    for index, line in enumerate(lines):
        line = line.strip()

        if not line.startswith("#EXTINF:"):
            continue

        if index + 1 >= len(lines):
            continue

        url = lines[index + 1].strip()

        if not url.startswith(("http://", "https://")):
            continue

        attributes = parse_m3u_attributes(line)

        name = line.rsplit(",", 1)[-1].strip()

        if not name:
            name = attributes.get("tvg-name", "")

        channel = {
            "name": name,
            "url": url,
            "group": attributes.get("group-title", ""),
            "country": attributes.get("tvg-country", ""),
            "language": attributes.get("tvg-language", "")
        }

        channel = normalize_channel(channel)

        if channel:
            result.append(channel)

    return result


def fetch_m3u_source(source):
    try:
        request = Request(
            source,
            headers={"User-Agent": "Mozilla/5.0"}
        )

        with urlopen(request, timeout=15) as response:
            content = response.read().decode(
                "utf-8", errors="replace"
            )

        return parse_m3u_text(content)

    except Exception as error:
        print("M3U mənbəsi oxunmadı:", source)
        return []


def fetch_all_m3u_sources():
    result = []

    sources = (
        PUBLIC_M3U_SOURCES
        + OFFICIAL_M3U_SOURCES
    )

    for source in sources:
        print("M3U mənbəsi yoxlanılır:", source)
        result.extend(fetch_m3u_source(source))

    return result


# =====================================================
# PORTAL AXTARIŞI
# =====================================================

def fetch_page(url):
    try:
        request = Request(
            url,
            headers={"User-Agent": "Mozilla/5.0"}
        )

        with urlopen(request, timeout=TIMEOUT) as response:
            content_type = response.headers.get(
                "Content-Type", ""
            ).lower()

            if "text/html" not in content_type:
                return ""

            return response.read(2_000_000).decode(
                "utf-8", errors="ignore"
            )

    except Exception:
        return ""


def scan_portal(start_url):
    found = []
    visited = set()
    queue = [start_url]

    start_host = urlparse(start_url).netloc

    while queue and len(visited) < MAX_PORTAL_PAGES:
        page_url = queue.pop(0)

        if page_url in visited:
            continue

        if urlparse(page_url).netloc != start_host:
            continue

        visited.add(page_url)

        html = fetch_page(page_url)

        if not html:
            continue

        # Açıq M3U8 ünvanları
        matches = re.findall(
            r'https?://[^\s"\'<>]+?\.m3u8(?:\?[^\s"\'<>]*)?',
            html,
            flags=re.IGNORECASE
        )

        for url in matches:
            url = url.rstrip("),;")

            if "token=" in url.lower():
                continue

            found.append({
                "name": "Portal yayımı",
                "url": url,
                "group": "",
                "country": "",
                "language": ""
            })

        # Eyni portal daxilində səhifələr
        links = re.findall(
            r'href=["\']([^"\']+)["\']',
            html,
            flags=re.IGNORECASE
        )

        for link in links:
            absolute = urljoin(page_url, link)
            parsed = urlparse(absolute)

            if (
                parsed.scheme in ("http", "https")
                and parsed.netloc == start_host
                and absolute not in visited
                and absolute not in queue
            ):
                queue.append(absolute)

    return found


def scan_all_portals():
    result = []

    for portal in PORTAL_URLS:
        print("Portal yoxlanılır:", portal)
        result.extend(scan_portal(portal))

    return result


# =====================================================
# KANALLARIN QRUPLAŞDIRILMASI
# =====================================================

def contains_any(text, words):
    text = normalize_name(text)

    return any(
        normalize_name(word) in text
        for word in words
    )


def classify_channel(channel):
    name = channel["name"]
    group = channel.get("group", "")
    country = channel.get("country", "").upper()
    language = channel.get("language", "").lower()

    text = (
        name + " " + group
    ).casefold()

    # Əvvəlcə Avropanın seçilmiş 20 ümumi kanalı
    normalized = normalize_name(name)

    for europe_name in EUROPE_CHANNELS:
        if normalized == normalize_name(europe_name):
            channel["group"] = "Avropa"
            return channel

    # Ərəb ümumi kanallarını qəbul etmə
    if contains_any(text, ARABIC_WORDS):
        return None

    # Futbol kanalları
    if contains_any(text, SPORT_WORDS):
        if country in EUROPE_COUNTRIES:
            channel["group"] = "Avropa futbol"
        elif country in {"TR", "RU"}:
            channel["group"] = "Futbol"
        elif any(
            word in text
            for word in [
                "bein sports", "trt spor",
                "a spor", "s sport",
                "match tv", "match!"
            ]
        ):
            channel["group"] = "Futbol"
        else:
            return None

        return channel

    # Heyvanlar və təbiət
    if contains_any(text, ANIMAL_WORDS):
        channel["group"] = "Heyvanlar aləmi"
        return channel

    # Kino qrupları
    if contains_any(text, TURK_CINEMA_WORDS):
        channel["group"] = "Türk kino"
        return channel

    if contains_any(text, RUS_CINEMA_WORDS):
        channel["group"] = "Rus kino"
        return channel

    # Azərbaycan
    if country == "AZ" or language in {"az", "aze"}:
        channel["group"] = "Azərbaycan"
        return channel

    # Türkiyə
    if country == "TR" or language in {"tr", "tur"}:
        channel["group"] = "Türkiyə"
        return channel

    # Rusiya
    if country == "RU" or language in {"ru", "rus"}:
        channel["group"] = "Rusiya"
        return channel

    # Ölkə məlumdursa Avropa futbolu xaricində
    # yalnız seçilmiş Avropa kanalları qəbul edilir.
    return None


def classify_all(channels):
    result = []

    for channel in channels:
        classified = classify_channel(channel)

        if classified:
            result.append(classified)

    return result


# =====================================================
# TƏKRARLAR VƏ LİMİTLƏR
# =====================================================

def remove_duplicates(channels):
    result = []
    seen_urls = set()
    seen_names = set()

    for channel in channels:
        url_key = channel["url"].strip().lower()
        name_key = normalize_name(channel["name"])

        if url_key in seen_urls:
            continue

        if name_key in seen_names:
            continue

        seen_urls.add(url_key)
        seen_names.add(name_key)

        result.append(channel)

    return result


def apply_limits(channels):
    result = []
    europe_count = 0

    for channel in channels:
        group = channel["group"]

        if group == "Avropa":
            if europe_count >= MAX_EUROPE_CHANNELS:
                continue

            europe_count += 1

        result.append(channel)

        if len(result) >= MAX_CHANNELS:
            break

    return result


# =====================================================
# YAYIMLARIN YOXLAMASI
# =====================================================

def check_stream(channel):
    try:
        request = Request(
            channel["url"],
            headers={
                "User-Agent": "Mozilla/5.0",
                "Range": "bytes=0-65535"
            }
        )

        with urlopen(request, timeout=TIMEOUT) as response:
            content = response.read(65536)
            content_type = response.headers.get(
                "Content-Type", ""
            ).lower()

            if response.status not in (200, 206):
                return None

            if not content:
                return None

            if (
                ".m3u8" in channel["url"].lower()
                or "mpegurl" in content_type
            ):
                if b"#EXTM3U" not in content[:4096]:
                    return None

            return channel

    except (
        HTTPError,
        URLError,
        TimeoutError,
        OSError,
        ValueError
    ):
        return None


def validate_channels(channels):
    working = []

    print("\nYoxlanacaq kanal sayı:", len(channels))

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {
            executor.submit(check_stream, channel): channel
            for channel in channels
        }

        total = len(futures)
        finished = 0

        for future in as_completed(futures):
            finished += 1

            try:
                result = future.result()

                if result:
                    working.append(result)
                    print("[İŞLƏYİR]", result["name"])

            except Exception:
                pass

            print(
                f"Yoxlanıldı: {finished}/{total}",
                end="\r"
            )

    print()

    return remove_duplicates(working)


# =====================================================
# M3U FAYLLARININ YARADILMASI
# =====================================================

def m3u_escape(value):
    return (
        str(value)
        .replace('"', "'")
        .replace("\n", " ")
        .replace("\r", " ")
        .strip()
    )


def create_m3u(channels, path):
    lines = ["#EXTM3U"]

    for channel in channels:
        name = m3u_escape(channel["name"])
        group = m3u_escape(channel["group"])
        url = channel["url"]

        lines.append(
            f'#EXTINF:-1 tvg-name="{name}" group-title="{group}",{name}'
        )

        lines.append(url)

    temp = path.with_suffix(path.suffix + ".tmp")

    temp.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8"
    )

    temp.replace(path)


def create_playlists(channels):
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # Ümumi siyahı
    create_m3u(
        channels,
        OUTPUT_DIR / "playlist.m3u"
    )

    # Hər qrup üçün ayrıca siyahı
    for group in GROUPS:
        group_channels = [
            channel
            for channel in channels
            if channel["group"] == group
        ]

        safe_name = re.sub(
            r'[\\/:*?"<>|]',
            "_",
            group
        )

        if group_channels:
            create_m3u(
                group_channels,
                OUTPUT_DIR / f"{safe_name}.m3u"
            )

        print(
            f"{group}: {len(group_channels)} kanal"
        )


# =====================================================
# ƏSAS PROQRAM
# =====================================================

def main():
    print("=" * 50)
    print("        IPTV AVTOMATİK KANAL PROQRAMI")
    print("=" * 50)

    original = read_channels()
    cached = read_cache()

    print("channels.json:", len(original))
    print("Yaddaş:", len(cached))

    public_channels = fetch_all_m3u_sources()
    print("Açıq M3U kanalları:", len(public_channels))

    portal_channels = scan_all_portals()
    print("Portal nəticələri:", len(portal_channels))

    all_candidates = remove_duplicates(
        original
        + public_channels
        + portal_channels
        + cached
    )

    print(
        "Ümumi namizədlər:",
        len(all_candidates)
    )

    classified = classify_all(all_candidates)

    classified = remove_duplicates(classified)
    classified = apply_limits(classified)

    print(
        "Qruplaşdırılmış kanallar:",
        len(classified)
    )

    working = validate_channels(classified)

    working = remove_duplicates(working)
    working = apply_limits(working)

    if not working:
        print("İşlək kanal tapılmadı.")
        return

    create_backup()
    create_playlists(working)

    save_json(CACHE_FILE, working)

    print("\n" + "=" * 50)
    print("PROQRAM TAMAMLANDI")
    print("İşlək kanal:", len(working))
    print("Ümumi limit:", MAX_CHANNELS)
    print("Avropa limiti:", MAX_EUROPE_CHANNELS)
    print("Nəticə:", OUTPUT_DIR)
    print("=" * 50)


if __name__ == "__main__":
    main()
