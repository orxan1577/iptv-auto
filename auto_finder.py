import re
import ssl
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor

PLAYLIST = "playlist.m3u"
WORKERS = 8  # Eyni anda 12 kanalı paralel yoxlayır
TIMEOUT = 15   # Hər link üçün maksimum 5 saniyə

SOURCES = [
    "https://iptv-org.github.io/iptv/countries/az.m3u",
    "https://iptv-org.github.io/iptv/countries/tr.m3u",
    "https://iptv-org.github.io/iptv/countries/ru.m3u",
    "https://iptv-org.github.io/iptv/index.m3u",
    "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8",
]

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

def clean(name):
    n = name.lower().strip()
    n = re.sub(r'^(az|tr|ru|tr-web|ru-web)\s*\|\s*', '', n)
    n = re.sub(r'\(.*?\)|\[.*?\]', '', n)
    n = re.sub(r'\b(hd|sd|fhd|geo|tr|ʜᴅ|tv)\b', '', n)
    n = re.sub(r'[^a-zа-яёəğıöüşç0-9]', '', n)
    return n

def check_video(url, timeout=TIMEOUT):
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height",
        "-of", "csv=p=0",
        "-rw_timeout", str(timeout * 1_000_000),
        "-user_agent", "Mozilla/5.0",
        url,
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout + 2, text=True)
        return res.returncode == 0 and bool(res.stdout.strip())
    except Exception:
        return False

def fetch_pool():
    print("[1/3] İnternetdən təzə kanal bazaları yüklənir...")
    pool = {}
    for src in SOURCES:
        try:
            req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=12, context=ctx).read().decode("utf-8", errors="ignore")
            lines = data.splitlines()
            for i in range(len(lines) - 1):
                if lines[i].startswith("#EXTINF") and lines[i+1].startswith("http"):
                    ch_name = lines[i].rsplit(",", 1)[-1].strip()
                    ch_url = lines[i+1].strip()
                    key = clean(ch_name)
                    if key:
                        pool.setdefault(key, [])
                        if ch_url not in pool[key]:
                            pool[key].append(ch_url)
        except Exception:
            print(f"  [!] Yüklənmədi: {src}")
    print(f"[OK] {len(pool)} fərqli kanal adı bazaya toplandı.")
    return pool

def process_channel(item, pool):
    idx, meta, url = item
    ch_name = meta.rsplit(",", 1)[-1].strip()

    if check_video(url):
        return (idx, "ok", meta, url, ch_name)

    key = clean(ch_name)
    for candidate in pool.get(key, [])[:3]:
        if candidate == url:
            continue
        if check_video(candidate):
            print(f"  [BƏRPA - VİDEO OK] {ch_name}", flush=True)
            return (idx, "repaired", meta, candidate, ch_name)

    if 'group-title="Azərbaycan"' in meta:
        print(f"  [QORUNDU] {ch_name}", flush=True)
        return (idx, "protected", meta, url, ch_name)

    return (idx, "dead", meta, url, ch_name)

def main():
    pool = fetch_pool()
    with open(PLAYLIST, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

    header = []
    channels = []
    i = 0
    while i < len(lines):
        if lines[i].startswith("#EXTINF") and i + 1 < len(lines) and lines[i+1].startswith("http"):
            channels.append((len(channels), lines[i], lines[i+1]))
            i += 2
        else:
            if not channels:
                header.append(lines[i])
            i += 1

    print(f"[2/3] {len(channels)} kanal paralel ({WORKERS}x sürət) yoxlanılır...")
    results = []
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = [ex.submit(process_channel, ch, pool) for ch in channels]
        for done_idx, fut in enumerate(futures, 1):
            res = fut.result()
            results.append(res)
            if done_idx % 50 == 0 or done_idx == len(channels):
                print(f"  ... İrəliləyiş: {done_idx}/{len(channels)}", flush=True)

    # Sıralamanı 100% qoruyuruq
    results.sort(key=lambda x: x[0])

    out = list(header)
    ok_count = repaired = dead = 0
    for _, status, meta, url, _ in results:
        if status in ("ok", "repaired", "protected", "dead"):
            out.append(meta)
            out.append(url)
            if status == "ok":
                ok_count += 1
            elif status == "repaired":
                repaired += 1
        else:
            dead += 1

    with open(PLAYLIST, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")

    print(f"[3/3] BITDI! Video işləyən: {ok_count} | Bərpa edilən: {repaired} | Tapılmayan (qorundu): {dead}")

if __name__ == "__main__":
    main()
