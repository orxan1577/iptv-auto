import json
import os
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASLIQ_METNI = "ORXAN USTA 0508932436"
OUTPUT_FILE = "playlist.m3u"
STATE_FILE = "known_channels.json"
SHOWTV_PAGE_URL = "https://canlitv.com/show-tv-izle-2"
CANLITV_BASE_URL = "https://canlitv.com"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# 1. Əsas Azərbaycan kanalları (toxunulmur, əvvəldə saxlanılır)
AZERBAYCAN_KANALLARI = [
    {
        "name": "AzTV",
        "group": "Azərbaycan",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3e/AzTV_logo.svg/640px-AzTV_logo.svg.png",
        "url": "https://tv.aztv.az/hls/aztv.m3u8",
    },
    {
        "name": "İctimai TV",
        "group": "Azərbaycan",
        "logo": "https://upload.wikimedia.org/wikipedia/az/thumb/8/8a/ITV_logo.png/640px-ITV_logo.png",
        "url": "https://str.itv.az/hls/itv.m3u8",
    },
    {
        "name": "ARB TV",
        "group": "Azərbaycan",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/59/ARB_TV_logo.svg/640px-ARB_TV_logo.svg.png",
        "url": "https://live.arb.az/hls/arb.m3u8",
    },
    {
        "name": "Xəzər TV",
        "group": "Azərbaycan",
        "logo": "https://upload.wikimedia.org/wikipedia/az/thumb/4/45/Xezer_TV_logo.png/640px-Xezer_TV_logo.png",
        "url": "https://live.xezertv.az/hls/xezer.m3u8",
    },
    {
        "name": "CBC Sport",
        "group": "Azərbaycan",
        "logo": "https://upload.wikimedia.org/wikipedia/az/thumb/1/15/CBC_Sport_logo.png/640px-CBC_Sport_logo.png",
        "url": "https://live.cbcsport.tv/hls/cbcsport.m3u8",
    },
]

# 2. Azərbaycan kanallarından dərhal sonra gələn əsas Türk kanalları (toxunulmur)
TURKIYE_KANALLARI = [
    {
        "name": "TV8",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/tr/thumb/6/68/Tv8_Yeni_Logo.png/960px-Tv8_Yeni_Logo.png",
        "referer": "https://www.tv8.com.tr/canli-yayin",
        "keywords": ["tv8", "tv-8"],
        "url": "https://yayin2.canlitv.fun/live/tv-8.stream/playlist.m3u8?hash=49c1c888be72408857ba6f391a5ac42d",
    },
    {
        "name": "NOW TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3c/NOW_logo_%28Turkey%29.svg/960px-NOW_logo_%28Turkey%29.svg.png",
        "referer": "https://www.nowtv.com.tr/canli-yayin",
        "keywords": ["nowtv", "now-tv", "now tv", "now", "fox"],
        "url": "https://uycyyuuzyh.turknet.ercdn.net/nphindgytw/nowtv/nowtv.m3u8",
    },
    {
        "name": "Star TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/34/Star_TV_%28Turkey%29_logo.svg/960px-Star_TV_%28Turkey%29_logo.svg.png",
        "referer": "https://www.startv.com.tr/canli-yayin",
        "keywords": ["startv", "star-tv", "star tv", "star"],
        "url": "https://dogus.daioncdn.net/startv/startv_720p.m3u8?app=a20ac41e-bdc3-4aa1-934d-26b484480ac9&ce=3&sid=8l4w3lst4co5",
    },
    {
        "name": "Euro Star TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/34/Star_TV_%28Turkey%29_logo.svg/960px-Star_TV_%28Turkey%29_logo.svg.png",
        "referer": "https://www.eurostartv.com.tr/",
        "keywords": ["eurostar", "euro-star", "euro star"],
        "url": "https://www.eurostartv.com.tr/api/proxy-video?url=https%3A%2F%2Fvideo.twimg.com%2Famplify_video%2F2131280911417139200%2Fvid%2Favc1%2F480x270%2Fd92T5MllfUaNPn9V.mp4%3Ftag%3D14",
    },
    {
        "name": "Show TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/36/Show_TV_logo.svg/960px-Show_TV_logo.svg.png",
        "referer": "https://www.showtv.com.tr/canli-yayin",
        "keywords": ["showtv", "show-tv", "show tv", "show"],
        "url": "https://yayin2.canlitv.fun/live/showtv.stream/playlist.m3u8?hash=49c1c888be72408857ba6f391a5ac42d",
    },
]


def http_metn_cek(url: str, referer: str | None = None, timeout: int = 10) -> str:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "tr-TR,tr;q=0.9,az;q=0.8,en-US;q=0.7",
        "Connection": "close",
    }
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 200)
        if status and status >= 400:
            return ""
        raw = resp.read(1048576)
        return raw.decode("utf-8", errors="ignore")


def kanal_yoxla(kanal: dict, timeout: int = 8) -> bool:
    url = kanal.get("url", "").strip()
    if not url.startswith(("http://", "https://")):
        return False

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Connection": "close",
    }
    if kanal.get("referer"):
        headers["Referer"] = kanal["referer"]

    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if status and status >= 400:
                return False
            data = resp.read(2048)
            if not data:
                return False
            text = data.decode("utf-8", errors="ignore").strip()
            if "#EXTM3U" in text or "#EXT-X-" in text or ".m3u8" in text or ".ts" in text:
                return True
            if len(data) > 512 and "<html" not in text.lower() and "<!doctype" not in text.lower():
                return True
            return False
    except Exception:
        return False


def metnden_axin_linkleri_cixar(html: str) -> list[str]:
    """Sadə .m3u8 və ya ?hash=... / ?sid=... parametrik axın linklərini çıxarır."""
    matches = re.findall(
        r'https?://[^\s"\'<>\\]+(?:\.m3u8|\.mp4)[^\s"\'<>\\]*',
        html,
        flags=re.IGNORECASE,
    )
    temiz = []
    for item in matches:
        u = item.replace("\\/", "/").replace("&amp;", "&").strip()
        u = re.sub(r'[,;)\]]+$', "", u)
        if u and u not in temiz:
            temiz.append(u)
    return temiz


def slug_dan_kanal_adi(slug_veya_url: str) -> str:
    """URL və ya slug-dan oxunaqlı kanal adı çıxarır (məs: /atv-izle -> ATV)."""
    path = urllib.parse.urlparse(slug_veya_url).path
    segment = path.rstrip("/").split("/")[-1] if path else slug_veya_url
    segment = re.sub(r"\.stream$", "", segment, flags=re.IGNORECASE)
    segment = re.sub(r"-(?:izle|canli|canli-yayin)(?:-\d+)?$", "", segment, flags=re.IGNORECASE)
    segment = re.sub(r"-\d+$", "", segment)
    parts = [p for p in re.split(r"[-_]+", segment) if p]
    if not parts:
        return "Türk Kanalı"
    ad = " ".join(p.upper() if len(p) <= 3 else p.capitalize() for p in parts)
    return ad


def kanal_acari_normallasdir(ad: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", ad.lower())


def showtv_sehifesinden_kanallari_cek() -> list[dict]:
    """https://canlitv.com/show-tv-izle-2 səhifəsindəki Türk kanallarını və linklərini toplayır."""
    tapilan_kanallar = []
    gorulen_acarlar = set()

    try:
        html = http_metn_cek(SHOWTV_PAGE_URL, referer=CANLITV_BASE_URL)
    except Exception as exc:
        print(f"[Xəbərdarlıq] {SHOWTV_PAGE_URL} oxunmadı: {exc}")
        return tapilan_kanallar

    if not html:
        return tapilan_kanallar

    # Səhifədəki bütün axın linkləri (m3u8 və ?hash=... tipli)
    sehife_axinlari = metnden_axin_linkleri_cixar(html)

    # Səhifədəki kanal keçidlərini tap (məs: /atv-izle, /kanal-d-izle və s.)
    href_matches = re.findall(r'href=["\']([^"\']*izle[^"\']*)["\']', html, flags=re.IGNORECASE)
    kanal_sehifeleri = []
    for href in href_matches:
        full_url = urllib.parse.urljoin(CANLITV_BASE_URL, href.split("#")[0])
        if CANLITV_BASE_URL in full_url and full_url not in kanal_sehifeleri:
            kanal_sehifeleri.append(full_url)

    # 1) Hər alt kanal səhifəsinə girib ad və axın linkini çək
    for k_url in kanal_sehifeleri[:40]:
        try:
            sub_html = http_metn_cek(k_url, referer=SHOWTV_PAGE_URL, timeout=7)
            if not sub_html:
                continue
            title_match = re.search(r"<title[^>]*>([^<]+)</title>", sub_html, flags=re.IGNORECASE)
            raw_title = title_match.group(1).strip() if title_match else ""
            temiz_basliq = re.sub(
                r"\s*(?:Canlı\s*İzle|İzle|Canlı\s*Yayın|-\s*Canlı\s*TV).*$",
                "",
                raw_title,
                flags=re.IGNORECASE,
            ).strip()
            kanal_adi = temiz_basliq if temiz_basliq else slug_dan_kanal_adi(k_url)
            acar = kanal_acari_normallasdir(kanal_adi)
            if not acar or acar in gorulen_acarlar:
                continue

            sub_linkler = metnden_axin_linkleri_cixar(sub_html)
            secilen_link = None
            for link in sub_linkler:
                if kanal_yoxla({"url": link, "referer": k_url}):
                    secilen_link = link
                    break
            if not secilen_link and sub_linkler:
                secilen_link = sub_linkler[0]

            if secilen_link:
                gorulen_acarlar.add(acar)
                tapilan_kanallar.append({
                    "name": kanal_adi,
                    "logo": "",
                    "referer": k_url,
                    "url": secilen_link,
                })
        except Exception:
            continue

    # 2) show-tv-izle-2 səhifəsinin özündə birbaşa çıxan əlavə adlandırılmış axınları əlavə et
    for link in sehife_axinlari:
        ad = slug_dan_kanal_adi(link)
        acar = kanal_acari_normallasdir(ad)
        if acar and acar not in gorulen_acarlar:
            gorulen_acarlar.add(acar)
            tapilan_kanallar.append({
                "name": ad,
                "logo": "",
                "referer": SHOWTV_PAGE_URL,
                "url": link,
            })

    return tapilan_kanallar


def evvelki_kanallari_yukle() -> dict[str, dict]:
    """Əvvəlki yeniləmədən yadda qalan kanalları (ad açarına görə) yükləyir."""
    if not os.path.exists(STATE_FILE):
        return {}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def evvelki_kanallari_saxla(kanallar_dict: dict[str, dict]) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(kanallar_dict, f, ensure_ascii=False, indent=2)


def m3u_setirleri_qur(kanal: dict) -> list[str]:
    name = kanal["name"].replace("\n", " ").strip()
    group = kanal.get("group", "Digər").replace('"', "").strip()
    logo = kanal.get("logo", "").strip()
    url = kanal["url"].strip()

    extinf = f'#EXTINF:-1 group-title="{group}"'
    if logo:
        extinf += f' tvg-logo="{logo}"'
    extinf += f",{name}"

    block = [extinf]
    if kanal.get("referer"):
        block.append(f'#EXTVLCOPT:http-referrer={kanal["referer"]}')
    block.append(f"#EXTVLCOPT:http-user-agent={USER_AGENT}")
    block.append(url)
    return block


def main() -> None:
    # Əsas kanallara toxunulmur və sıralama qorunur
    esas_kanallar = AZERBAYCAN_KANALLARI + TURKIYE_KANALLARI
    esas_acarlar = {kanal_acari_normallasdir(k["name"]) for k in esas_kanallar}

    # Əvvəlki dövrədə yadda qalan kənar kanallar
    evvelki_katalog = evvelki_kanallari_yukle()

    # Bu dəfə https://canlitv.com/show-tv-izle-2 səhifəsindən tapılan kanallar
    cari_tapilanlar = showtv_sehifesinden_kanallari_cek()

    yeni_kanallar_listesi = []
    butun_kanallar_listesi = []
    yeni_katalog = dict(evvelki_katalog)
    gorulen_bu_defe = set()

    for kanal in cari_tapilanlar:
        acar = kanal_acari_normallasdir(kanal["name"])
        if not acar or acar in esas_acarlar or acar in gorulen_bu_defe:
            continue
        gorulen_bu_defe.add(acar)

        if acar in evvelki_katalog:
            # Əvvəlki yeniləmədə artıq tapılmış kanal -> All Channels siyahısına gedir
            k_all = dict(evvelki_katalog[acar])
            k_all["url"] = kanal["url"]
            k_all["referer"] = kanal.get("referer", k_all.get("referer", SHOWTV_PAGE_URL))
            k_all["group"] = "All Channels"
            butun_kanallar_listesi.append(k_all)
            yeni_katalog[acar] = k_all
        else:
            # İlk dəfə indi tapılan yeni kanal -> Yeni Kanallar siyahısına düşür
            k_new = dict(kanal)
            k_new["group"] = "Yeni Kanallar"
            yeni_kanallar_listesi.append(k_new)
            # Növbəti yeniləmədə All Channels-a keçməsi üçün kataloqa əlavə edilir
            k_saved = dict(k_new)
            k_saved["group"] = "All Channels"
            yeni_katalog[acar] = k_saved

    # Əvvəlki kataloqda olub, amma bu səhifədə müvəqqəti görünməyən kanalları da All Channels-da saxla
    for acar, k_old in evvelki_katalog.items():
        if acar not in esas_acarlar and acar not in gorulen_bu_defe:
            k_keep = dict(k_old)
            k_keep["group"] = "All Channels"
            butun_kanallar_listesi.append(k_keep)

    evvelki_kanallari_saxla(yeni_katalog)

    son_kanallar = esas_kanallar + yeni_kanallar_listesi + butun_kanallar_listesi

    lines = [
        "#EXTM3U",
        f"# {BASLIQ_METNI}",
    ]
    for kanal in son_kanallar:
        lines.extend(m3u_setirleri_qur(kanal))

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(
        f"Tamamlandı: {OUTPUT_FILE} | "
        f"Əsas: {len(esas_kanallar)} | "
        f"Yeni Kanallar: {len(yeni_kanallar_listesi)} | "
        f"All Channels: {len(butun_kanallar_listesi)} | "
        f"Cəmi: {len(son_kanallar)}"
    )


if __name__ == "__main__":
    start_ts = time.time()
    main()
    print(f"İcra müddəti: {time.time() - start_ts:.2f} san")
