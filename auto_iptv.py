import json
import os
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

# Fayl və mənbə ayarları
CHANNELS_FILE = "channels.json"
OUTPUT_M3U = "playlist.m3u"
PLAYLIST_HEADER = '#EXTM3U url-tvg="" x-tvg-url=""'

SOURCE_URLS = [
    "https://tvstream.az/",
    "https://canlitv.com/",
    "https://operativmm.az/az/canli-tv",
    "https://tv.canlitvvolo.com/",
    "https://icma.az/",
]

# Əsas prioritet Azərbaycan kanalları (qorunur)
PRIORITY_AZ_CHANNELS = [
    "AzTV", "İctimai TV", "Azad Azərbaycan", "ATV", "Xəzər TV", "ARB",
    "Real TV", "Baku TV", "CBC Sport", "İdman Azərbaycan", "Dünya TV",
    "Kanal S", "ARB 24", "Mədəniyyət TV", "Space TV", "Şərq TV",
    "Aztv HD", "İctimai HD", "Xəzər HD", "ARB Günəş", "CBC",
    "Lider TV", "Region TV", "Kanal 13", "AOL TV", "Qafqaz TV",
    "Sumqayıt TV", "Gəncə TV", "Lənkəran TV"
]

# Türk kanallarını tanımaq üçün açar sözlər / adlar
TURKISH_KEYWORDS = [
    "trt", "atv", "show tv", "kanal d", "star tv", "tv8", "tv 8",
    "kanal 7", "ntv", "haberturk", "habertürk", "halk tv", "szc",
    "sozcu", "sözcü", "beyaz tv", "a haber", "a spor", "360 tv",
    "tele1", "krt", "ulke tv", "ülke tv", "benguturk", "bengütürk",
    "tgrt", "cine5", "power tv", "kral tv", "number one", "dream turk",
    "dream türk", "fx", "tlc", "dmax", "nat geo", "national geographic"
]

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def normalize_name(name: str) -> str:
    """Kanal adlarını müqayisə etmək üçün standart formaya salır."""
    s = name.lower()
    s = re.sub(r"\b(hd|fhd|uhd|4k|sd|tr|turk|türk|az|aze|live|canli|canlı|tv)\b", " ", s)
    s = re.sub(r"[^a-z0-9əüöğşıç]+", "", s)
    return s.strip()


def is_adult_channel(name: str, group: str = "") -> bool:
    text = f"{name} {group}".lower()
    adult_markers = ["18+", "xxx", "adult", "erotic", "porn", "nsfw"]
    return any(m in text for m in adult_markers)


def is_turkish_channel(name: str, group: str = "") -> bool:
    text = f"{name} {group}".lower()
    if any(k in text for k in TURKISH_KEYWORDS):
        return True
    # Qrup adında türk sözü keçirsə
    if re.search(r"\b(türk|turk|turkey|türkiye|turkiye|tr)\b", group.lower()):
        return True
    return False


def fetch_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "tr-TR,tr;q=0.9,az;q=0.8,en;q=0.7",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        encoding = resp.headers.get_content_charset() or "utf-8"
        return raw.decode(encoding, errors="ignore")


def check_stream_url(url: str, timeout: int = 7) -> bool:
    """Linkin əlçatan olub-olmadığını yoxlayır."""
    if not url or not url.startswith(("http://", "https://")):
        return False
    # Abunəlik / login səhifələrini dərhal rədd et
    bad_patterns = ["/account/", "/login", "/register", "/subscription", "/checkout"]
    if any(p in url.lower() for p in bad_patterns):
        return False

    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(
                url,
                method=method,
                headers={
                    "User-Agent": USER_AGENT,
                    "Range": "bytes=0-2048",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = getattr(resp, "status", 200)
                if 200 <= code < 400:
                    if method == "GET":
                        chunk = resp.read(512)
                        # HTML login səhifəsi qaytarırsa şübhəli say
                        if b"<form" in chunk.lower() and b"password" in chunk.lower():
                            return False
                    return True
        except Exception:
            if method == "GET":
                return False
    return False


def clean_title(raw_title: str) -> str:
    title = re.sub(r"<[^>]+>", " ", raw_title)
    title = re.sub(r"&[a-zA-Z0-9#]+;", " ", title)
    title = re.sub(r"\s+", " ", title).strip(" -|:/\t\r\n")
    return title[:80]


def extract_streams_from_html(base_url: str, html: str) -> list[dict]:
    """Səhifədən .m3u8 və ya uyğun kanal/axın namizədlərini çıxarır."""
    found = []

    # 1. Birbaşa .m3u8 linkləri
    m3u8_matches = re.findall(r"""https?://[^\s"'<>]+\.m3u8[^\s"'<>]*""", html, flags=re.I)
    for m_url in set(m3u8_matches):
        # Ətrafındakı mətnə görə ad tapmağa çalış
        idx = html.find(m_url)
        context = html[max(0, idx - 220): idx + len(m_url) + 120]
        title_match = re.search(r"""(?:title|name|channel|label)["']?\s*[:=]\s*["']([^"']{2,60})["']""", context, re.I)
        name = clean_title(title_match.group(1)) if title_match else ""
        if not name:
            slug = urllib.parse.urlparse(m_url).path.split("/")[-2] or urllib.parse.urlparse(m_url).path.split("/")[-1]
            name = clean_title(slug.replace("-", " ").replace("_", " "))
        if name:
            found.append({
                "name": name,
                "url": m_url.strip(),
                "group": "Türk Kanalları" if is_turkish_channel(name) else "Digər",
                "source": base_url,
            })

    # 2. A / Link taglarından kanal səhifələri və ya axın linkləri
    link_matches = re.findall(r"""<a\b[^>]*href=["']([^"']+)["'][^>]*>(.*?)</a>""", html, flags=re.I | re.S)
    for href, inner in link_matches:
        full_url = urllib.parse.urljoin(base_url, href.strip())
        text_name = clean_title(inner)
        if not text_name or len(text_name) < 2:
            continue
        # Yalnız m3u8 və ya canlı/tv/kanal/izle kimi görünən linklər
        if ".m3u8" in full_url.lower() or any(k in full_url.lower() for k in ["canli", "canlı", "tv", "kanal", "izle", "watch", "live", "stream"]):
            found.append({
                "name": text_name,
                "url": full_url,
                "group": "Türk Kanalları" if is_turkish_channel(text_name, full_url) else "Digər",
                "source": base_url,
            })

    return found


def resolve_playable_stream(candidate_url: str, depth: int = 0) -> str | None:
    """Əgər link birbaşa axın deyilsə, səhifənin içindən .m3u8 çıxarmağa çalışır."""
    if not candidate_url:
        return None
    if ".m3u8" in candidate_url.lower() and check_stream_url(candidate_url):
        return candidate_url

    if depth >= 1:
        return candidate_url if check_stream_url(candidate_url) else None

    try:
        page = fetch_text(candidate_url, timeout=9)
        m3u8_list = re.findall(r"""https?://[^\s"'<>]+\.m3u8[^\s"'<>]*""", page, flags=re.I)
        for m_url in m3u8_list:
            m_clean = m_url.replace("\\/", "/").strip()
            if check_stream_url(m_clean):
                return m_clean
    except Exception:
        pass

    return candidate_url if check_stream_url(candidate_url) else None


def scrape_all_sources() -> list[dict]:
    """Bütün mənbələrdən namizəd kanalları toplayır."""
    all_items = []
    for src in SOURCE_URLS:
        try:
            html = fetch_text(src, timeout=12)
            items = extract_streams_from_html(src, html)
            all_items.extend(items)
            print(f"[OK] {src} -> {len(items)} namizəd tapıldı")
        except Exception as e:
            print(f"[WARN] {src} oxunmadı: {e}")
    return all_items


def load_existing_channels() -> list[dict]:
    if os.path.exists(CHANNELS_FILE):
        with open(CHANNELS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
    return []


def find_alternative_url(channel_name: str, scraped_items: list[dict], exclude_url: str = "") -> str | None:
    """Dayanan kanal üçün toplanmış mənbələrdən uyğun alternativ link axtarır."""
    target_norm = normalize_name(channel_name)
    if not target_norm:
        return None

    candidates = []
    for item in scraped_items:
        c_url = item.get("url", "")
        if not c_url or c_url == exclude_url:
            continue
        c_norm = normalize_name(item.get("name", ""))
        if not c_norm:
            continue
        if target_norm == c_norm or target_norm in c_norm or c_norm in target_norm:
            candidates.append(c_url)

    for cand in candidates[:8]:
        resolved = resolve_playable_stream(cand)
        if resolved:
            return resolved
    return None


def main():
    existing = load_existing_channels()
    scraped_items = scrape_all_sources()

    # Mövcud kanalların normal adlarını yadda saxla
    existing_norms = {normalize_name(ch.get("name", "")) for ch in existing if ch.get("name")}
    existing_urls = {ch.get("url", "") for ch in existing if ch.get("url")}

    # 1. Mənbələrdən Türk kanallarını ayır və siyahıda olmayanları əlavə et
    turkish_candidates = [
        item for item in scraped_items
        if is_turkish_channel(item.get("name", ""), item.get("group", ""))
    ]

    added_turkish = 0
    for item in turkish_candidates:
        c_name = item["name"]
        c_norm = normalize_name(c_name)
        c_url = item["url"]

        if not c_norm or c_norm in existing_norms or c_url in existing_urls:
            continue
        if is_adult_channel(c_name, item.get("group", "")):
            continue

        playable = resolve_playable_stream(c_url)
        if playable:
            existing.append({
                "name": c_name,
                "url": playable,
                "group": "Türk Kanalları",
                "is_turkish": True,
                "priority": False,
            })
            existing_norms.add(c_norm)
            existing_urls.add(playable)
            added_turkish += 1

    print(f"[INFO] Yeni əlavə edilən Türk kanalları: {added_turkish}")

    # 2. Bütün kanalları yoxla və dayananları əvəz et
    updated_channels = []
    for ch in existing:
        name = ch.get("name", "Adsız Kanal")
        group = ch.get("group", "Ümumi")
        url = ch.get("url", "")
        is_priority = ch.get("name") in PRIORITY_AZ_CHANNELS or ch.get("priority") is True

        # 18+ kanalları filtr ilə silmə
        if is_adult_channel(name, group):
            ch["group"] = group or "18+"
            updated_channels.append(ch)
            continue

        is_alive = check_stream_url(url)
        if not is_alive:
            alt_url = find_alternative_url(name, scraped_items, exclude_url=url)
            if alt_url:
                ch["url"] = alt_url
                is_alive = True
                print(f"[REPLACED] {name} -> {alt_url}")

        if is_alive or is_priority:
            updated_channels.append(ch)
        else:
            print(f"[REMOVED] İşləməyən kanal çıxarıldı: {name}")

    # Nəticəni yadda saxla
    with open(CHANNELS_FILE, "w", encoding="utf-8") as f:
        json.dump(updated_channels, f, ensure_ascii=False, indent=2)

    # M3U faylını yaz
    lines = [PLAYLIST_HEADER]
    for ch in updated_channels:
        c_name = ch.get("name", "Kanal").replace('"', "")
        c_group = ch.get("group", "Ümumi").replace('"', "")
        c_url = ch.get("url", "")
        if c_url:
            lines.append(f'#EXTINF:-1 group-title="{c_group}",{c_name}')
            lines.append(c_url)

    with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"[DONE] Yekun kanal sayı: {len(updated_channels)} -> {OUTPUT_M3U}")


if __name__ == "__main__":
    main()
