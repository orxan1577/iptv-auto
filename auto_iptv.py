
import json
import re
import time
import shutil
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

BASE_DIR = Path(__file__).resolve().parent
INPUT_FILE = BASE_DIR / "channels.json"
CACHE_FILE = BASE_DIR / "known_channels.json"
OUTPUT_DIR = BASE_DIR / "playlists"

MAX_CHANNELS = 1000
MAX_WORKERS = 12
TIMEOUT = 8

GROUPS = [
    "Azərbaycan",
    "Türkiyə",
    "Rusiya",
    "Futbol",
    "Heyvanlar aləmi",
    "Türk kino",
    "Rus kino",
    "Digər"
]

GROUP_ALIASES = {
    "az": "Azərbaycan",
    "azerbaijan": "Azərbaycan",
    "azerbaijani": "Azərbaycan",
    "turkey": "Türkiyə",
    "turkish": "Türkiyə",
    "tr": "Türkiyə",
    "russia": "Rusiya",
    "russian": "Rusiya",
    "ru": "Rusiya",
    "football": "Futbol",
    "sport": "Futbol",
    "sports": "Futbol",
    "animal": "Heyvanlar aləmi",
    "animals": "Heyvanlar aləmi",
    "nature": "Heyvanlar aləmi",
    "turkish cinema": "Türk kino",
    "turk kino": "Türk kino",
    "russian cinema": "Rus kino",
    "rus kino": "Rus kino",
}

def load_json(path, default):
    try:
        if path.exists():
            with path.open("r", encoding="utf-8") as f:
                return json.load(f)
    except (OSError, json.JSONDecodeError):
        print(f"JSON oxunmadı: {path.name}")
    return default


def save_json(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    temp.replace(path)


def normalize_group(value):
    value = str(value or "").strip()
    low = value.lower()

    if low in GROUP_ALIASES:
        return GROUP_ALIASES[low]

    for group in GROUPS:
        if value.casefold() == group.casefold():
            return group

    return "Digər"


def clean_text(value):
    value = str(value or "").strip()
    value = re.sub(r"[\r\n\t]", " ", value)
    return value[:150]


def normalize_channel(item):
    if not isinstance(item, dict):
        return None

    name = clean_text(
        item.get("name") or item.get("title") or item.get("channel")
    )
    url = str(
        item.get("url") or item.get("link") or item.get("stream") or ""
    ).strip()

    group = normalize_group(
        item.get("group") or item.get("category") or item.get("group-title")
    )

    if not name or not url:
        return None

    if not url.startswith(("http://", "https://")):
        return None

    return {
        "name": name,
        "url": url,
        "group": group
    }


def read_channels():
    data = load_json(INPUT_FILE, [])

    if isinstance(data, dict):
        data = data.get("channels", [])

    if not isinstance(data, list):
        print("channels.json formatı düzgün deyil.")
        return []

    channels = []

    for item in data:
        channel = normalize_channel(item)
        if channel:
            channels.append(channel)

    return channels


def read_cache():
    data = load_json(CACHE_FILE, [])

    if isinstance(data, list):
        return [
            channel for item in data
            if (channel := normalize_channel(item))
        ]

    return []


def check_stream(channel):
    url = channel["url"]

    try:
        request = Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 IPTV-Playlist-Checker",
                "Range": "bytes=0-65535"
            }
        )

        with urlopen(request, timeout=TIMEOUT) as response:
            status = response.status
            content = response.read(65536)
            content_type = response.headers.get(
                "Content-Type", ""
            ).lower()

            if status not in (200, 206):
                return None

            if not content:
                return None

            # HLS playlist yoxlaması
            if (
                ".m3u8" in url.lower()
                or "mpegurl" in content_type
            ):
                if b"#EXTM3U" not in content[:4096]:
                    return None

            return channel

    except (HTTPError, URLError, TimeoutError, OSError, ValueError):
        return None


def remove_duplicates(channels):
    result = []
    seen_urls = set()
    seen_names = set()

    for channel in channels:
        url_key = channel["url"].strip().lower()
        name_key = channel["name"].strip().casefold()

        if url_key in seen_urls or name_key in seen_names:
            continue

        seen_urls.add(url_key)
        seen_names.add(name_key)
        result.append(channel)

        if len(result) >= MAX_CHANNELS:
            break

    return result


def validate_channels(channels):
    print(f"\nYoxlanacaq kanal sayı: {len(channels)}")

    working = []
    total = len(channels)

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {
            executor.submit(check_stream, channel): channel
            for channel in channels
        }

        finished = 0

        for future in as_completed(futures):
            finished += 1

            try:
                result = future.result()
                if result:
                    working.append(result)
                    print(
                        f"[İŞLƏYİR] {result['name']}"
                    )
            except Exception:
                pass

            print(
                f"Yoxlanıldı: {finished}/{total}",
                end="\r"
            )

    print()
    return remove_duplicates(working)


def m3u_escape(value):
    return str(value).replace('"', "'").replace("\n", " ").strip()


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
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Ümumi siyahı
    create_m3u(
        channels,
        OUTPUT_DIR / "playlist.m3u"
    )

    # Hər qrup üçün ayrıca siyahı
    for group in GROUPS:
        group_channels = [
            c for c in channels
            if c["group"] == group
        ]

        if group_channels:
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


def create_backup():
    playlist = OUTPUT_DIR / "playlist.m3u"

    if not playlist.exists():
        return

    backup_dir = BASE_DIR / "backups"
    backup_dir.mkdir(exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    shutil.copy2(
        playlist,
        backup_dir / f"playlist_{stamp}.m3u"
    )


def main():
    print("=" * 45)
    print("       IPTV KANAL YOXLAMA PROQRAMI")
    print("=" * 45)

    if not INPUT_FILE.exists():
        print("channels.json faylı tapılmadı!")
        print("Əvvəl channels.json faylını yarat.")
        return

    original = read_channels()
    cached = read_cache()

    # Əvvəlki yaddaş və yeni kanallar birləşdirilir
    all_channels = remove_duplicates(
        original + cached
    )

    if not all_channels:
        print("Yoxlanacaq kanal yoxdur.")
        return

    print(f"Ümumi namizəd: {len(all_channels)}")

    working = validate_channels(all_channels)

    if not working:
        print("İşlək kanal tapılmadı.")
        return

    create_backup()
    create_playlists(working)
    save_json(CACHE_FILE, working)

    print("\n" + "=" * 45)
    print(f"İşlək kanallar: {len(working)}")
    print(f"Maksimum limit: {MAX_CHANNELS}")
    print(f"Nəticə qovluğu: {OUTPUT_DIR}")
    print("Hazırdır!")
    print("=" * 45)


if __name__ == "__main__":
    main()
