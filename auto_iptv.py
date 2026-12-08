import json
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
JSON_PATH = BASE_DIR / "channels.json"
M3U_PATH = BASE_DIR / "playlist.m3u"

MAX_WORKERS = 24
FFMPEG_TIMEOUT = 5
HEADER_TITLE = "ORXAN USTA 0508932436"
OWNER_LABEL = "ORXAN USTA 0508932436"


def load_channels(path: Path) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, dict):
        for key in ("channels", "items", "streams", "data"):
            if isinstance(data.get(key), list):
                return data[key]
        return []
    if isinstance(data, list):
        return data
    return []


def normalize_channel(item: object) -> tuple[str, str, str] | None:
    if isinstance(item, dict):
        name = (
            item.get("name")
            or item.get("title")
            or item.get("channel_name")
            or "Kanal"
        )
        url = (
            item.get("url")
            or item.get("stream_url")
            or item.get("link")
            or item.get("m3u8")
            or ""
        )
        group = item.get("group") or item.get("group-title") or "IPTV"
    elif isinstance(item, (list, tuple)) and len(item) >= 2:
        name, url = str(item[0]), str(item[1])
        group = str(item[2]) if len(item) > 2 and item[2] else "IPTV"
    else:
        return None

    name = str(name).strip() or "Kanal"
    url = str(url).strip()
    group = str(group).strip() or "IPTV"

    if not url.startswith(("http://", "https://", "rtmp://", "rtsp://")):
        return None

    if "space" in name.lower() and "tv" in name.lower():
        name = OWNER_LABEL

    return name, url, group


def is_stream_alive(url: str) -> bool:
    parsed = urlparse(url)
    if not parsed.netloc:
        return False

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-probesize",
        "500000",
        "-analyzeduration",
        "500000",
        "-i",
        url,
        "-t",
        "1",
        "-f",
        "null",
        "-",
    ]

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


def check_item(raw_item: object) -> tuple[str, str, str] | None:
    norm = normalize_channel(raw_item)
    if not norm:
        return None
    name, url, group = norm
    if is_stream_alive(url):
        return name, url, group
    return None


def main() -> None:
    if not JSON_PATH.exists():
        raise FileNotFoundError(f"channels.json tapilmadi: {JSON_PATH}")

    raw_channels = load_channels(JSON_PATH)
    print(f"Umumi kanal sayi: {len(raw_channels)}")

    working: list[tuple[str, str, str]] = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [executor.submit(check_item, ch) for ch in raw_channels]
        for fut in as_completed(futures):
            res = fut.result()
            if res:
                working.append(res)

    lines = [f'#EXTM3U xtv-name="{HEADER_TITLE}"']
    for name, url, group in working:
        safe_name = name.replace("\n", " ").replace("\r", " ")
        safe_group = group.replace('"', "")
        lines.append(f'#EXTINF:-1 group-title="{safe_group}",{safe_name}')
        lines.append(url)

    content = "\n".join(lines) + ("\n" if lines else "")
    M3U_PATH.write_text(content, encoding="utf-8")
    print(f"Islek kanal sayi: {len(working)} | Fayl: {M3U_PATH}")


if __name__ == "__main__":
    main()
