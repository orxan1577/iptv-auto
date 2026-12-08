import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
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


def parse_m3u_text(text: str) -> list[dict]:
    items = []
    cur_name = "Kanal"
    cur_group = "Xarici IPTV"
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
            cur_group = group_m.group(1).strip() if group_m and group_m.group(1).strip() else "Xarici IPTV"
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
            cur_group = "Xarici IPTV"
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


def format_name(raw_name: str) -> str:
    clean = (raw_name or "Kanal").replace("\n", " ").replace("\r", " ").strip() or "Kanal"
    if "space" in clean.lower() and "tv" in clean.lower():
        return OWNER_LABEL
    return clean


def check_channel(ch: dict, hide_dead: bool) -> dict | None:
    name = format_name(str(ch.get("name", "Kanal")))
    group = str(ch.get("group") or "IPTV").replace('"', "").strip() or "IPTV"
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


def main() -> None:
    if not JSON_PATH.exists():
        raise FileNotFoundError(f"channels.json tapilmadi: {JSON_PATH}")

    with open(JSON_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    playlist_title = str(cfg.get("Playlist_title") or DEFAULT_TITLE).strip() or DEFAULT_TITLE
    out_name = str(cfg.get("output_file") or "playlist.m3u").strip() or "playlist.m3u"
    out_path = BASE_DIR / out_name
    hide_dead = bool(cfg.get("hide_dead_channels", True))

    base_channels = cfg.get("channels") if isinstance(cfg.get("channels"), list) else []
    ext_sources = cfg.get("external_m3u_sources") if isinstance(cfg.get("external_m3u_sources"), list) else []

    all_items = list(base_channels)
    if ext_sources:
        all_items.extend(fetch_external_m3u(ext_sources))

    print(f"Umumi yoxlanacaq kanal sayi: {len(all_items)}")

    working = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        futures = [ex.submit(check_channel, item, hide_dead) for item in all_items if isinstance(item, dict)]
        for fut in as_completed(futures):
            res = fut.result()
            if res:
                working.append(res)

    lines = [f'#EXTM3U xtv-name="{playlist_title}"']
    for item in working:
        extinf = f'#EXTINF:-1 group-title="{item["group"]}"'
        if item["logo"]:
            extinf += f' tvg-logo="{item["logo"]}"'
        extinf += f',{item["name"]}'
        lines.append(extinf)
        if item["referer"]:
            lines.append(f'#EXTVLCOPT:http-referrer={item["referer"]}')
        lines.append(item["url"])

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Islek kanal sayi: {len(working)} | Fayl: {out_path}")


if __name__ == "__main__":
    main()
