import os
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASLIQ_METNI = "ORXAN USTA 0508932436"
OUTPUT_FILE = "playlist.m3u"
CANLITV_BASE_URL = "https://canlitv.com"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# Azərbaycan kanalları (əvvəldə, qorunan sıralamada)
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

# Azərbaycan kanallarından dərhal sonra gələn Türk kanalları
TURKIYE_KANALLARI = [
    {
        "name": "TV8",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/tr/thumb/6/68/Tv8_Yeni_Logo.png/960px-Tv8_Yeni_Logo.png",
        "referer": "https://www.tv8.com.tr/canli-yayin",
        "canlitv_paths": ["/tv8-izle", "/tv8"],
        "url": "https://yayin2.canlitv.fun/live/tv-8.stream/playlist.m3u8?hash=49c1c888be72408857ba6f391a5ac42d",
    },
    {
        "name": "NOW TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3c/NOW_logo_%28Turkey%29.svg/960px-NOW_logo_%28Turkey%29.svg.png",
        "referer": "https://www.nowtv.com.tr/canli-yayin",
        "canlitv_paths": ["/now-tv-izle", "/nowtv-izle", "/fox-tv-izle"],
        "url": "https://uycyyuuzyh.turknet.ercdn.net/nphindgytw/nowtv/nowtv.m3u8",
    },
    {
        "name": "Star TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/34/Star_TV_%28Turkey%29_logo.svg/960px-Star_TV_%28Turkey%29_logo.svg.png",
        "referer": "https://www.startv.com.tr/canli-yayin",
        "canlitv_paths": ["/star-tv-izle", "/startv-izle"],
        "url": "https://dogus.daioncdn.net/startv/startv_720p.m3u8?app=a20ac41e-bdc3-4aa1-934d-26b484480ac9&ce=3&sid=8l4w3lst4co5",
    },
    {
        "name": "Euro Star TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/34/Star_TV_%28Turkey%29_logo.svg/960px-Star_TV_%28Turkey%29_logo.svg.png",
        "referer": "https://www.eurostartv.com.tr/",
        "canlitv_paths": ["/euro-star-izle", "/eurostar-izle"],
        "url": "https://www.eurostartv.com.tr/api/proxy-video?url=https%3A%2F%2Fvideo.twimg.com%2Famplify_video%2F2131280911417139200%2Fvid%2Favc1%2F480x270%2Fd92T5MllfUaNPn9V.mp4%3Ftag%3D14",
    },
    {
        "name": "Show TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/36/Show_TV_logo.svg/960px-Show_TV_logo.svg.png",
        "referer": "https://www.showtv.com.tr/canli-yayin",
        "canlitv_paths": ["/show-tv-izle", "/showtv-izle"],
        "url": "https://yayin2.canlitv.fun/live/showtv.stream/playlist.m3u8?hash=49c1c888be72408857ba6f391a5ac42d",
    },
]

# Əlavə xarici IPTV mənbələri
XARICI_M3U_MENBELERI = [
    "https://iptv-org.github.io/iptv/countries/az.m3u",
    "https://iptv-org.github.io/iptv/countries/tr.m3u",
]


def http_metn_cek(url: str, referer: str | None = None, timeout: int = 8) -> str:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Connection": "close",
    }
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 200)
        if status and status >= 400:
            return ""
        raw = resp.read(262144)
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


def canlitv_m3u8_cek(kanal: dict) -> str | None:
    """canlitv.com kanal səhifələrindən işlək .m3u8 axtarır."""
    paths = kanal.get("canlitv_paths", [])
    for path in paths:
        page_url = urllib.parse.urljoin(CANLITV_BASE_URL, path)
        try:
            html = http_metn_cek(page_url, referer=CANLITV_BASE_URL)
            if not html:
                continue
            # HTML və ya skript daxilində .m3u8 URL-lərini tap
            namizadler = re.findall(
                r'https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*',
                html,
                flags=re.IGNORECASE,
            )
            # Escaped slash (\/) variantlarını da təmizlə
            temiz_namizadler = []
            for n in namizadler:
                clean_url = n.replace("\\/", "/").strip()
                if clean_url not in temiz_namizadler:
                    temiz_namizadler.append(clean_url)

            for m3u8_url in temiz_namizadler:
                test_kanal = {
                    "url": m3u8_url,
                    "referer": page_url,
                }
                if kanal_yoxla(test_kanal):
                    kanal["referer"] = page_url
                    return m3u8_url
        except Exception:
            continue
    return None


def esas_kanallari_yenile(esas_kanallar: list[dict]) -> list[dict]:
    yenilenmis = []
    for kanal in esas_kanallar:
        kopya = dict(kanal)
        if kopya.get("canlitv_paths"):
            yeni_url = canlitv_m3u8_cek(kopya)
            if yeni_url:
                kopya["url"] = yeni_url
                print(f"[canlitv.com] Yeniləndi: {kopya['name']} -> {yeni_url}")
            else:
                print(f"[canlitv.com] Yeni m3u8 tapılmadı, mövcud link saxlanıldı: {kopya['name']}")
        yenilenmis.append(kopya)
    return yenilenmis


def xarici_m3u_yukle(m3u_url: str, timeout: int = 10) -> list[dict]:
    kanallar = []
    try:
        content = http_metn_cek(m3u_url, timeout=timeout)
    except Exception:
        return kanallar

    current_info = None
    for raw in content.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXTINF:"):
            logo_match = re.search(r'tvg-logo="([^"]*)"', line)
            group_match = re.search(r'group-title="([^"]*)"', line)
            name = line.split(",", 1)[1].strip() if "," in line else "Kanal"
            current_info = {
                "name": name,
                "group": group_match.group(1).strip() if group_match else "Digər",
                "logo": logo_match.group(1).strip() if logo_match else "",
            }
        elif line.startswith(("http://", "https://")) and current_info:
            kanallar.append({
                "name": current_info["name"],
                "group": current_info["group"],
                "logo": current_info["logo"],
                "url": line,
            })
            current_info = None
    return kanallar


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
    # 1) Azərbaycan kanalları, 2) Dərhal sonra Türk kanalları
    esas_kanallar = esas_kanallari_yenile(AZERBAYCAN_KANALLARI + TURKIYE_KANALLARI)
    gorulen_urller = {k["url"].strip() for k in esas_kanallar}
    ekstra_kanallar = []

    for m3u_url in XARICI_M3U_MENBELERI:
        for k in xarici_m3u_yukle(m3u_url):
            u = k["url"].strip()
            if u not in gorulen_urller:
                gorulen_urller.add(u)
                ekstra_kanallar.append(k)

    aktif_ekstra = []
    if ekstra_kanallar:
        with ThreadPoolExecutor(max_workers=12) as executor:
            futures = {executor.submit(kanal_yoxla, k): k for k in ekstra_kanallar}
            for future in as_completed(futures):
                k = futures[future]
                try:
                    if future.result():
                        aktif_ekstra.append(k)
                except Exception:
                    pass

    son_kanallar = esas_kanallar + aktif_ekstra

    lines = [
        "#EXTM3U",
        f"# {BASLIQ_METNI}",
    ]
    for kanal in son_kanallar:
        lines.extend(m3u_setirleri_qur(kanal))

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(
        f"Tamamlandı: {OUTPUT_FILE} yaradıldı | "
        f"Əsas kanallar: {len(esas_kanallar)} | "
        f"Əlavə işlək kanallar: {len(aktif_ekstra)} | "
        f"Cəmi: {len(son_kanallar)}"
    )


if __name__ == "__main__":
    start_ts = time.time()
    main()
    print(f"İcra müddəti: {time.time() - start_ts:.2f} san")
