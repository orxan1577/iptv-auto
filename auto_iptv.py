import json
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests

JSON_PATH = "/data/data/com.termux/files/home/iptv/channels.json"
BLOCKED_WORDS = ["alanya", "alanyatv"]
WORKERS = 20

EXTRA_M3U_SOURCES = [
    "https://iptv-org.github.io/iptv/countries/az.m3u",
    "https://iptv-org.github.io/iptv/countries/tr.m3u",
    "https://iptv-org.github.io/iptv/languages/aze.m3u",
    "https://iptv-org.github.io/iptv/languages/tur.m3u",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Referer": "https://www.google.com/",
}


def is_blocked(text: str) -> bool:
    low = (text or "").lower()
    return any(b in low for b in BLOCKED_WORDS)


def normalize_text(text: str) -> str:
    t = (text or "").lower()
    replacements = {
        "ə": "e", "ö": "o", "ü": "u", "ç": "c",
        "ğ": "g", "ı": "i", "i̇": "i", "ş": "s",
    }
    for src, dst in replacements.items():
        t = t.replace(src, dst)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def quick_reach_ok(url: str, referer: str = "", timeout: float = 2.0) -> bool:
    ref = referer or HEADERS["Referer"]
    h = {**HEADERS, "Referer": ref}
    try:
        r = requests.get(url, headers=h, timeout=timeout, stream=True)
        code = r.status_code
        r.close()
        return code < 400 or code in (401, 403, 405)
    except Exception:
        return False


def check_stream_ffmpeg(url: str, referer: str = "", timeout: float = 3.8) -> bool:
    if not url or not url.startswith("http") or is_blocked(url):
        return False
    if not quick_reach_ok(url, referer=referer, timeout=2.0):
        return False
    ref = referer or HEADERS["Referer"]
    header_str = f"Referer: {ref}\r\nOrigin: {ref.rstrip('/')}\r\n"
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-probesize", "500000",
        "-analyzeduration", "500000",
        "-headers", header_str,
        "-user_agent", HEADERS["User-Agent"],
        "-i", url,
        "-t", "0.5",
        "-f", "null",
        "-",
    ]
    try:
        res = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            text=True,
        )
        return res.returncode == 0
    except Exception:
        return False


def extract_streams_deep(page_url: str) -> list:
    if not page_url:
        return []
    found = []
    try:
        r = requests.get(page_url, headers={**HEADERS, "Referer": page_url}, timeout=3.0)
        html = (r.text or "").replace("\\/", "/").replace("\\u0026", "&")
        for m in re.findall(r'https?://[^\s"\'<>\\]+\.(?:m3u8|m3u)(?:[^\s"\'<>\\]*)?', html, flags=re.IGNORECASE):
            if not is_blocked(m) and m not in found:
                found.append(m)
    except Exception:
        pass
    return found[:5]


def fetch_external_pools(source_urls: list) -> list:
    pool = []
    seen_srcs = set()
    all_sources = list(source_urls or []) + [s for s in EXTRA_M3U_SOURCES if s not in (source_urls or [])]

    for src in all_sources:
        if src in seen_srcs:
            continue
        seen_srcs.add(src)
        try:
            r = requests.get(src, headers=HEADERS, timeout=5.0)
            r.raise_for_status()
            current_name = ""
            for line in r.text.splitlines():
                line = line.strip()
                if not line:
                    continue
                if line.startswith("#EXTINF:"):
                    current_name = normalize_text(line.split(",")[-1].strip())
                elif line.startswith("http") and current_name:
                    if not is_blocked(current_name) and not is_blocked(line):
                        pool.append((current_name, set(current_name.split()), line))
                    current_name = ""
        except Exception as e:
            print(f"   [!] Mənbə oxunmadı ({src}): {e}")
    return pool


def find_candidates_fast(aliases: list, external_pool: list) -> list:
    matched = []
    norm_aliases = []
    for a in aliases:
        na = normalize_text(a)
        if na and len(na) >= 2:
            norm_aliases.append((na, na.split()))

    for norm_ext, ext_tokens, ext_url in external_pool:
        if is_blocked(ext_url):
            continue
        for norm_a, a_tokens in norm_aliases:
            if len(a_tokens) > 1:
                if f" {norm_a} " in f" {norm_ext} " or set(a_tokens).issubset(ext_tokens):
                    matched.append(ext_url)
                    break
            else:
                tok = a_tokens[0]
                if tok in ext_tokens or (len(tok) >= 4 and any(tok in t for t in ext_tokens)):
                    matched.append(ext_url)
                    break
        if len(matched) >= 5:
            break
    return list(dict.fromkeys(matched))[:5]


def process_one_channel(ch: dict, external_pool: list) -> dict:
    name = ch["name"]
    referer = ch.get("referer") or ch.get("page_url", "")
    links = [u for u in ch.get("links", []) if not is_blocked(u)]
    aliases = list(dict.fromkeys((ch.get("aliases") or []) + [name]))
    old_first = links[0] if links else ""
    working_url = ""
    status = "dead"

    for idx, link in enumerate(links[:2]):
        if check_stream_ffmpeg(link, referer=referer):
            working_url = link
            status = "ok"
            if idx > 0:
                links.remove(link)
                links.insert(0, link)
            break

    if not working_url and ch.get("page_url"):
        for p_link in extract_streams_deep(ch["page_url"]):
            if check_stream_ffmpeg(p_link, referer=referer):
                working_url = p_link
                links = [p_link] + [u for u in links if u != p_link]
                status = "updated_page"
                break

    if not working_url and external_pool:
        for cand in find_candidates_fast(aliases, external_pool):
            if check_stream_ffmpeg(cand, referer=referer):
                working_url = cand
                links = [cand] + [u for u in links if u != cand]
                status = "updated_ext"
                break

    ch["links"] = links
    updated = bool(working_url and (links[0] if links else "") != old_first)
    return {
        "ch": ch,
        "name": name,
        "working_url": working_url,
        "status": status,
        "updated": updated,
    }


def build_playlist() -> None:
    t0 = time.time()
    with open(JSON_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)

    channels = config.get("channels", [])
    sources = config.get("external_m3u_sources", [])
    print(f"[BAŞLADI] Cəmi kanal: {len(channels)} | Paralel axın: {WORKERS}")

    external_pool = fetch_external_pools(sources)
    print(f"[MƏNBƏ] Xarici hovuz hazırlandı: {len(external_pool)} link ({time.time() - t0:.1f}s)")

    results_map = {}
    done = 0
    total = len(channels)

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = {
            ex.submit(process_one_channel, ch, external_pool): idx
            for idx, ch in enumerate(channels)
        }
        for fut in as_completed(futures):
            idx = futures[fut]
            done += 1
            res = fut.result()
            results_map[idx] = res
            mark = "OK" if res["status"] == "ok" else ("YENİLƏNDİ" if "updated" in res["status"] else "YOXDUR")
            if done % 100 == 0 or mark != "YOXDUR" or total <= 50:
                elapsed = time.time() - t0
                print(f"[{done}/{total}] ({elapsed:.0f}s) {res['name']}: {mark}")

    title = config.get("playlist_title", "ORXAN USTA 0508932436")
    m3u_lines = [f'#EXTM3U x-tvg-url="" playlist-title="{title}"']
    updated_count = 0
    live_count = 0

    for idx in range(total):
        res = results_map[idx]
        ch = res["ch"]
        name = res["name"]
        working_url = res["working_url"]
        if res["updated"]:
            updated_count += 1
        if working_url:
            live_count += 1
            m3u_lines.append(
                f'#EXTINF:-1 tvg-name="{name}" tvg-logo="{ch.get("logo", "")}" group-title="{ch.get("group", "Ümumi")}",{name}'
            )
            m3u_lines.append(working_url)
        elif not config.get("hide_dead_channels", True) and config.get("fallback_offline_stream"):
            m3u_lines.append(
                f'#EXTINF:-1 tvg-name="{name}" tvg-logo="{ch.get("logo", "")}" group-title="{ch.get("group", "Ümumi")}",{name} (Yenilənir)'
            )
            m3u_lines.append(config["fallback_offline_stream"])

    out_file = config.get("output_file", "playlist.m3u")
    with open(out_file, "w", encoding="utf-8") as f:
        f.write("\n".join(m3u_lines) + "\n")

    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

    total_time = time.time() - t0
    print(f"\n[BİTDİ] {total_time:.1f}s | İşlək: {live_count}/{total} | Yenilənən: {updated_count}")


if __name__ == "__main__":
    build_playlist()
