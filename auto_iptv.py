
import json
import re
import shutil
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, urljoin

# ======================================================
# ƏSAS TƏNZİMLƏMƏLƏR
# ======================================================

BASE_DIR = Path(__file__).resolve().parent

INPUT_FILE = BASE_DIR / "channels.json"
CACHE_FILE = BASE_DIR / "known_channels.json"
OUTPUT_DIR = BASE_DIR / "playlists"
BACKUP_DIR = BASE_DIR / "backups"

MAX_CHANNELS = 1000
MAX_EUROPE_CHANNELS = 20
MAX_WORKERS = 10
TIMEOUT = 8
MAX_PORTAL_PAGES = 25

CHECK_STREAMS = True

# Əvvəl istifadə etdiyin portal ünvanlarını bura yaz.
# Yalnız açıq və istifadəsinə icazə verilən portallar.
PORTAL_URLS = [
    # "https://portal-adresi.example/",
]

PUBLIC_M3U_SOURCES = [
    "https://iptv-org.github.io/iptv/index.m3u",
]

OFFICIAL_M3U_SOURCES = [
    # Rəsmi açıq M3U ünvanlarını bura əlavə et.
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

ARABIC_SCRIPT = re.compile(r"[\u0600-\u06FF]")

EUROPE_ALIASES = {
    "das erste": ["ARD", "ARD Das Erste"],
    "tve": ["La 1", "La1", "TVE La 1"],
    "canal 24 horas": ["24 Horas", "24H"],
    "srf info": ["SRF Zwei Info"],
    "srf 1": ["SRF1"],
    "svt1": ["SVT 1"],
    "čt24": ["CT24", "CT 24"]
}

# ======================================================
# FAYL ƏMƏLİYYATLARI
# ======================================================

def load_json(path, default):
    try:
        if path.exists():
            with path.open("r", encoding="utf-8") as f:
                return json.load(f)
    except (OSError, json.JSONDecodeError) as error:
        print("[XƏBƏRDARLIQ]", path.name, error)

    return default


def save_json(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")

    with temp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    temp.replace(path)


def create_backup():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    files = [
        INPUT_FILE,
        CACHE_FILE,
        OUTPUT_DIR / "playlist.m3u"
    ]

    for path in files:
        if path.exists():
            try:
                shutil.copy2(
                    path,
                    BACKUP_DIR / f"{path.stem}_{stamp}{path.suffix}"
                )
            except OSError as error:
                print("[BACKUP XƏTASI]", error)


# ======================================================
# MƏTN VƏ KANAL EMALI
# ======================================================

def clean_text(value, limit=180):
    value = str(value or "")
    value = value.replace("\r", " ")
    value = value.replace("\n", " ")
    value = value.replace("\t", " ")
    value = re.sub(r"\s+", " ", value)
    return value.strip()[:limit]


def normalize_name(value):
    value = clean_text(value).casefold()
    value = re.sub(
        r"[^a-z0-9а-яёçğıöşüčćžšáéíóúñ ]",
        "",
        value
    )
    return re.sub(r"\s+", " ", value).strip()


def valid_url(url):
    try:
        parsed = urlparse(str(url).strip())

        return (
            parsed.scheme in ("http", "https")
            and bool(parsed.netloc)
        )

    except Exception:
        return False


def normalize_group(value):
    value = clean_text(value).casefold()

    aliases = {
        "azərbaycan": "Azərbaycan",
        "azerbaijan": "Azərbaycan",
        "azerbaijani": "Azərbaycan",
        "azerbaycan": "Azərbaycan",
        "türkiyə": "Türkiyə",
        "turkey": "Türkiyə",
        "turkish": "Türkiyə",
        "rusiya": "Rusiya",
        "russia": "Rusiya",
        "russian": "Rusiya",
        "football": "Futbol",
        "sport": "Futbol",
        "sports": "Futbol",
        "futbol": "Futbol",
        "europe football": "Avropa futbol",
        "european football": "Avropa futbol",
        "avropa futbol": "Avropa futbol",
        "europe": "Avropa",
        "avropa": "Avropa",
        "animals": "Heyvanlar aləmi",
        "nature": "Heyvanlar aləmi",
        "heyvanlar aləmi": "Heyvanlar aləmi",
        "turkish cinema": "Türk kino",
        "turk kino": "Türk kino",
        "türk kino": "Türk kino",
        "russian cinema": "Rus kino",
        "rus kino": "Rus kino",
        "kino kanalları": "Digər",
        "other": "Digər",
        "digər": "Digər"
    }

    for group in GROUPS:
        if value == group.casefold():
            return group

    return aliases.get(value, "Digər")


def normalize_channel(item):
    if not isinstance(item, dict):
        return None

    name = clean_text(
        item.get("name")
        or item.get("title")
        or item.get("channel")
        or item.get("tvg-name")
    )

    url = str(
        item.get("url")
        or item.get("link")
        or item.get("stream")
        or ""
    ).strip()

    if not name or not valid_url(url):
        return None

    return {
        "name": name,
        "url": url,
        "group": normalize_group(
            item.get("group")
            or item.get("category")
            or item.get("group-title")
        ),
        "country": clean_text(
            item.get("country")
            or item.get("tvg-country")
        ).upper(),
        "language": clean_text(
            item.get("language")
            or item.get("tvg-language")
        ).lower()
    }


def read_json_channels(path):
    data = load_json(path, [])

    if isinstance(data, dict):
        data = data.get("channels", [])

    if not isinstance(data, list):
        print("[XƏBƏRDARLIQ] JSON siyahı formatında deyil.")
        return []

    result = []

    for item in data:
        channel = normalize_channel(item)

        if channel:
            result.append(channel)

    return result


# ======================================================
# M3U OXUMA
# ======================================================

def parse_attributes(line):
    result = {}

    pattern = r'([\w-]+)=("([^"]*)"|([^\s]+))'

    for match in re.finditer(pattern, line):
        key = match.group(1).lower()

        value = (
            match.group(3)
            if match.group(3) is not None
            else match.group(4)
        )

        result[key] = value

    return result


def parse_m3u_text(content):
    result = []
    pending = None

    for raw in content.splitlines():
        line = raw.strip()

        if not line:
            continue

        if line.startswith("#EXTINF:"):
            attrs = parse_attributes(line)

            display_name = line.rsplit(",", 1)[-1].strip()

            name = (
                display_name
                or attrs.get("tvg-name", "")
            )

            pending = {
                "name": name,
                "url": "",
                "group": attrs.get("group-title", ""),
                "country": attrs.get("tvg-country", ""),
                "language": attrs.get("tvg-language", "")
            }

            continue

        if line.startswith("#"):
            continue

        if pending and valid_url(line):
            pending["url"] = line

            channel = normalize_channel(pending)

            if channel:
                result.append(channel)

            pending = None

    return result


def read_old_playlist():
    path = OUTPUT_DIR / "playlist.m3u"

    if not path.exists():
        return []

    try:
        content = path.read_text(
            encoding="utf-8-sig",
            errors="replace"
        )

        return parse_m3u_text(content)

    except OSError as error:
        print("[XƏBƏRDARLIQ] Köhnə playlist oxunmadı:", error)
        return []


# ======================================================
# M3U MƏNBƏLƏRİ
# ======================================================

def fetch_text(url, timeout=15, max_bytes=20000000):
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 IPTV-Playlist-Builder"
        }
    )

    with urlopen(request, timeout=timeout) as response:
        content = response.read(max_bytes)

    return content.decode("utf-8-sig", errors="replace")


def fetch_m3u_source(source):
    try:
        print("[M3U] Oxunur:", source)

        content = fetch_text(source)

        return parse_m3u_text(content)

    except Exception as error:
        print("[M3U XƏTASI]", source, error)
        return []


def fetch_all_m3u():
    result = []

    sources = (
        PUBLIC_M3U_SOURCES
        + OFFICIAL_M3U_SOURCES
    )

    for source in sources:
        result.extend(fetch_m3u_source(source))

    return result


# ======================================================
# PORTAL AXTARIŞI
# ======================================================

def fetch_page(url):
    try:
        content = fetch_text(
            url,
            timeout=TIMEOUT,
            max_bytes=2000000
        )

        return content

    except Exception:
        return ""


def scan_portal(start_url):
    result = []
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

        # Yalnız səhifədə açıq görünən M3U8 ünvanları.
        matches = re.findall(
            r"""https?://[^\s"'<>]+?\.m3u8(?:\?[^\s"'<>]*)?""",
            html,
            flags=re.IGNORECASE
        )

        for number, url in enumerate(matches, 1):
            url = url.rstrip("),;]")

            if valid_url(url):
                result.append({
                    "name": f"Portal kanalı {number}",
                    "url": url,
                    "group": "Digər",
                    "country": "",
                    "language": ""
                })

        # Portalın öz daxilindəki səhifələri tapır.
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

    return result


def scan_all_portals():
    result = []

    for portal in PORTAL_URLS:
        print("[PORTAL] Yoxlanır:", portal)
        result.extend(scan_portal(portal))

    return result


# ======================================================
# KANALLARIN QRUPLAŞDIRILMASI
# ======================================================

def contains_any(text, words):
    value = normalize_name(text)

    return any(
        normalize_name(word) in value
        for word in words
    )


def match_europe_channel(name):
    value = normalize_name(name)

    for official_name in EUROPE_CHANNELS:

        if value == normalize_name(official_name):
            return official_name

        aliases = EUROPE_ALIASES.get(
            official_name.casefold(),
            []
        )

        for alias in aliases:
            if value == normalize_name(alias):
                return official_name

    return None


def infer_group(channel):
    name = channel["name"]

    country = channel.get("country", "").upper()
    language = channel.get("language", "").lower()

    text = (
        name + " " + channel.get("group", "")
    )

    # Avropanın seçilmiş ümumi kanalları
    europe_name = match_europe_channel(name)

    if europe_name:
        channel["name"] = europe_name
        channel["group"] = "Avropa"
        return channel

    # Futbol
    if contains_any(text, SPORT_WORDS):

        if country in EUROPE_COUNTRIES:
            channel["group"] = "Avropa futbol"
            return channel

        if country in {"TR", "RU"}:
            channel["group"] = "Futbol"
            return channel

        if contains_any(text, [
            "bein sports",
            "trt spor",
            "a spor",
            "s sport",
            "match tv",
            "match!"
        ]):
            channel["group"] = "Futbol"
            return channel

    # Heyvanlar
    if contains_any(text, ANIMAL_WORDS):
        channel["group"] = "Heyvanlar aləmi"
        return channel

    # Türk kino
    if contains_any(text, TURK_CINEMA_WORDS):
        channel["group"] = "Türk kino"
        return channel

    # Rus kino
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

    return None


def classify_new_channel(channel):
    name = channel["name"]
    language = channel.get("language", "").lower()

    # Ərəb yazılışlı yeni kanalları əlavə etmə.
    if ARABIC_SCRIPT.search(name):
        return None

    # Ümumi ingilis dilli kanalları əlavə etmə.
    # Avropa siyahısındakı seçilmiş kanallar bu filtrdən əvvəl tanınır.
    if language in {"ar", "ara", "en", "eng"}:
        return None

    return infer_group(dict(channel))


def preserve_old_channel(channel):
    # Əvvəlki kanallara yeni dil filtri tətbiq edilmir.
    # Mövcud qrup məlumatı qorunur.
    channel = dict(channel)

    if channel.get("group") in GROUPS:
        return channel

    inferred = infer_group(channel)

    if inferred:
        return inferred

    channel["group"] = "Digər"

    return channel


# ======================================================
# TƏKRARLAR VƏ LİMİTLƏR
# ======================================================

def remove_duplicates(channels):
    result = []
    seen_urls = set()

    for channel in channels:

        # Yalnız eyni URL təkrar sayılır.
        # Eyni adda başqa URL-li kanal silinmir.
        key = channel["url"].strip().casefold()

        if key in seen_urls:
            continue

        seen_urls.add(key)
        result.append(channel)

    return result


def apply_limits(channels):
    result = []
    europe_count = 0

    for channel in channels:

        if len(result) >= MAX_CHANNELS:
            break

        if channel["group"] == "Avropa":

            if europe_count >= MAX_EUROPE_CHANNELS:
                continue

            europe_count += 1

        result.append(channel)

    return result


# ======================================================
# YAYIM YOXLAMASI
# ======================================================

def check_stream(channel):
    """
    Yoxlama yalnız məlumat üçündür.
    Nəticə False olsa belə kanal silinmir.
    """

    try:
        request = Request(
            channel["url"],
            headers={
                "User-Agent": "Mozilla/5.0",
                "Range": "bytes=0-4095"
            }
        )

        with urlopen(request, timeout=TIMEOUT) as response:

            content = response.read(4096)

            content_type = response.headers.get(
                "Content-Type", ""
            ).lower()

            if response.status not in (200, 206):
                return False

            if not content:
                return False

            if (
                ".m3u8" in channel["url"].lower()
                or "mpegurl" in content_type
            ):
                return b"#EXTM3U" in content[:2048]

            return True

    except (
        HTTPError,
        URLError,
        TimeoutError,
        OSError,
        ValueError
    ):
        return False


def report_stream_status(channels):
    if not CHECK_STREAMS or not channels:
        return

    print("\nYayımlar yoxlanılır.")
    print("Diqqət: yoxlama kanalları silməyəcək.")

    success = 0
    failed = 0

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = [
            executor.submit(check_stream, channel)
            for channel in channels
        ]

        total = len(futures)

        for index, future in enumerate(
            as_completed(futures), 1
        ):

            try:
                if future.result():
                    success += 1
                else:
                    failed += 1

            except Exception:
                failed += 1

            print(
                f"Yoxlama: {index}/{total}",
                end="\r"
            )

    print()
    print("Cavab verən:", success)
    print("Təsdiqlənməyən:", failed)
    print("Heç biri avtomatik silinməyib.")


# ======================================================
# M3U YARADILMASI
# ======================================================

def m3u_escape(value):
    return (
        clean_text(value)
        .replace('"', "'")
        .replace(",", " ")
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

    temp = path.with_suffix(
        path.suffix + ".tmp"
    )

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

    # Ümumi playlist
    create_m3u(
        channels,
        OUTPUT_DIR / "playlist.m3u"
    )

    # Ayrı qruplar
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

        create_m3u(
            group_channels,
            OUTPUT_DIR / f"{safe_name}.m3u"
        )

        print(
            f"{group}: {len(group_channels)} kanal"
        )


# ======================================================
# ƏSAS PROQRAM
# ======================================================

def main():

    print("=" * 55)
    print("       IPTV AVTOMATİK KANAL PROQRAMI")
    print("=" * 55)

    create_backup()

    original = read_json_channels(INPUT_FILE)
    cached = read_json_channels(CACHE_FILE)
    old_playlist = read_old_playlist()

    print("channels.json:", len(original))
    print("known_channels.json:", len(cached))
    print("Köhnə playlist:", len(old_playlist))

    # ƏVVƏLKİ KANALLAR QORUNUR
    existing = [
        preserve_old_channel(channel)
        for channel in (
            original + cached + old_playlist
        )
    ]

    existing = remove_duplicates(existing)

    print(
        "Qorunan köhnə kanallar:",
        len(existing)
    )

    # AÇIQ M3U MƏNBƏLƏRİ
    public_channels = fetch_all_m3u()

    print(
        "Açıq M3U namizədləri:",
        len(public_channels)
    )

    # PORTALLAR
    portal_channels = scan_all_portals()

    print(
        "Portal namizədləri:",
        len(portal_channels)
    )

    # YENİ KANALLARIN QRUPLAŞDIRILMASI
    new_channels = []

    for channel in public_channels + portal_channels:

        classified = classify_new_channel(channel)

        if classified:
            new_channels.append(classified)

    new_channels = remove_duplicates(new_channels)

    print(
        "Uyğun yeni kanallar:",
        len(new_channels)
    )

    # ƏVVƏLKİ KANALLAR BİRİNCİ SAXLANIR
    combined = remove_duplicates(
        existing + new_channels
    )

    combined = apply_limits(combined)

    if not combined:
        print("Kanal tapılmadı. Fayllar dəyişdirilmədi.")
        return

    # YOXLAMA YALNIZ MƏLUMAT ÜÇÜNDÜR
    report_stream_status(combined)

    # BÜTÜN SAXLANAN KANALLAR PLAYLISTƏ YAZILIR
    create_playlists(combined)

    # CACHE DƏ BÜTÜN KANALLARI SAXLAYIR
    save_json(CACHE_FILE, combined)

    print("\n" + "=" * 55)
    print("PROQRAM TAMAMLANDI")
    print("Ümumi kanal:", len(combined))
    print("Maksimum limit:", MAX_CHANNELS)

    print(
        "Avropa ümumi:",
        sum(
            1 for c in combined
            if c["group"] == "Avropa"
        )
    )

    print(
        "Avropa futbol:",
        sum(
            1 for c in combined
            if c["group"] == "Avropa futbol"
        )
    )

    print("Nəticə:", OUTPUT_DIR)
    print("Backup:", BACKUP_DIR)

    print("=" * 55)


if __name__ == "__main__":
    main()
