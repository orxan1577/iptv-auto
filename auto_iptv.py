import json, re, subprocess, requests
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
SPORT_RE = re.compile(r"(sport|spor|idman|match|матч|bein|setanta|tjk)", re.I)
M3U8_RE = re.compile(r"""https?://[^\s"'<>\\]+\.m3u8(?:[^\s"'<>\\]*)?""", re.I)

cfg = json.load(open("channels.json", encoding="utf-8"))
base = cfg.get("channels", []) if isinstance(cfg, dict) else cfg
sources = cfg.get("sources", []) if isinstance(cfg, dict) else []
portals = cfg.get("portals", ["https://kontakttv.az/az", "https://kinon.az/"]) if isinstance(cfg, dict) else []

def norm(s):
    s = (s or "").lower().replace("i̇", "i").replace("ı", "i")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9əğüşöç\s]", " ", s)).strip()

def alive(url, referer=""):
    if not url or not url.startswith(("http://", "https://", "rtmp://", "rtsp://")):
        return False
    hdr = {"User-Agent": UA}
    if referer:
        hdr["Referer"] = referer
    if url.startswith(("http://", "https://")):
        try:
            r = requests.get(url, headers=hdr, stream=True, timeout=4, allow_redirects=True)
            if r.status_code in (200, 206) and next(r.iter_content(512), b""):
                r.close()
                return True
        except Exception:
            pass
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-user_agent", UA]
    if referer:
        cmd += ["-headers", f"Referer: {referer}\r\n"]
    cmd += ["-i", url, "-t", "1", "-f", "null", "-"]
    try:
        return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=6).returncode == 0
    except Exception:
        return False

def scan_portals(urls):
    found_urls = []
    for p_url in urls:
        if not isinstance(p_url, str) or not p_url.startswith(("http://", "https://")):
            continue
        try:
            r = requests.get(p_url, headers={"User-Agent": UA, "Referer": p_url}, timeout=10)
            if r.status_code == 200 and r.text:
                matches = M3U8_RE.findall(r.text)
                print(f"Portal ({p_url}): {len(matches)} m3u8 tapildi")
                for m in matches:
                    u = urljoin(p_url, m.replace("\\/", "/"))
                    if u not in found_urls:
                        found_urls.append(u)
        except Exception as e:
            print(f"Portal xetasi ({p_url}): {e}")
    return found_urls

portal_m3u8 = scan_portals(portals)
ext_by_name = {}
ext_extra = []

for s_url in sources:
    try:
        lines = requests.get(s_url, headers={"User-Agent": UA}, timeout=10).text.splitlines()
        cur_name, is_sp = "", False
        for line in lines:
            line = line.strip()
            if line.startswith("#EXTINF:"):
                cur_name = line.split(",", 1)[1].strip() if "," in line else ""
                is_sp = bool(SPORT_RE.search(line))
            elif line.startswith(("http://", "https://", "rtmp://", "rtsp://")) and cur_name:
                k = norm(cur_name)
                if k:
                    ext_by_name.setdefault(k, []).append(line)
                grp = "İdman" if (is_sp or SPORT_RE.search(cur_name)) else "Xarici"
                ext_extra.append((cur_name, grp, line))
                cur_name, is_sp = "", False
    except Exception as e:
        print("Mənbə xətası:", s_url, e)

def fix_channel(item):
    idx, ch = item
    url = (ch.get("url") or "").strip()
    off = (ch.get("official_url") or "").strip()

    if alive(url, off):
        return idx, url, False

    candidates = []
    if off:
        try:
            html = requests.get(off, headers={"User-Agent": UA, "Referer": off}, timeout=8).text
            for m in M3U8_RE.findall(html):
                candidates.append(urljoin(off, m.replace("\\/", "/")))
        except Exception:
            pass
    candidates.extend(ext_by_name.get(norm(ch.get("name", "")), []))
    candidates.extend(portal_m3u8)

    for cand in candidates:
        if cand != url and alive(cand, off or cand):
            return idx, cand, True

    return idx, url, False  # Tapılmasa köhnə link və kanal silinmədən qalır

fixed = {}
with ThreadPoolExecutor(max_workers=24) as ex:
    for idx, new_url, changed in ex.map(fix_channel, enumerate(base)):
        fixed[idx] = new_url
        if changed:
            print(f"Yeniləndi: {base[idx].get('name')} -> {new_url}")

out, seen = [], set()
for idx, ch in enumerate(base):
    u = fixed[idx]
    out.append((ch.get("name", "Kanal"), ch.get("group", "Azərbaycan"), u))
    seen.add(u)

for i, u in enumerate(portal_m3u8, 1):
    if u not in seen:
        seen.add(u)
        out.append((f"Portal Kanal {i}", "Xarici", u))

for name, grp, u in ext_extra:
    if u not in seen:
        seen.add(u)
        out.append((name, grp, u))

m3u = "#EXTM3U\n" + "\n".join(f'#EXTINF:-1 group-title="{g}",{n}\n{u}' for n, g, u in out) + "\n"
open("playlist.m3u", "w", encoding="utf-8").write(m3u)
print(f"Hazırdır. Cəmi kanal: {len(out)}")
