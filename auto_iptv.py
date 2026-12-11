import json
import re
import ssl
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, urljoin
from urllib.request import Request, urlopen

ESAS_QOVLUK = Path(__file__).resolve().parent
KANALLAR_JSON_YOLU = ESAS_QOVLUK / "channels.json"
YADDAS_JSON_YOLU = ESAS_QOVLUK / "known_channels.json"
YENI_KANAL_YADDAS_YOLU = ESAS_QOVLUK / "seen_showtv_channels.json"

MAX_ISCI = 48
FFMPEG_GOZLEME = 4
HTTP_GOZLEME = 3
MAX_IKINCI_DERECELI_YOXLAMA = 1200

STANDART_BASLIQ = "ORXAN USTA 0508932436"
STANDART_BRAUZER = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

STANDART_PORTALLAR = [
    "https://kontakttv.az/az",
    "https://kinon.az/",
]

SHOWTV_SEHIFESI = "https://canlitv.com/show-tv-izle-2"
YENI_KANALLAR_QRUPU = "Yeni Kanallar"
ALL_CHANNELS_QRUPU = "All Channels"

ELAVE_AZ_QRUPU = "Əlavə Azərbaycan"

SSL_KONTEKSTI = ssl.create_default_context()
SSL_KONTEKSTI.check_hostname = False
SSL_KONTEKSTI.verify_mode = ssl.CERT_NONE

TURK_ONCELIK_KANALLARI = [
    {
        "name": "TV8",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/tr/thumb/6/68/Tv8_Yeni_Logo.png/960px-Tv8_Yeni_Logo.png",
        "referer": "https://www.tv8.com.tr/canli-yayin",
        "url": "https://yayin2.canlitv.fun/live/tv-8.stream/playlist.m3u8?hash=49c1c888be72408857ba6f391a5ac42d",
    },
    {
        "name": "NOW TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/3c/NOW_logo_%28Turkey%29.svg/960px-NOW_logo_%28Turkey%29.svg.png",
        "referer": "https://www.nowtv.com.tr/canli-yayin",
        "url": "https://uycyyuuzyh.turknet.ercdn.net/nphindgytw/nowtv/nowtv.m3u8",
    },
    {
        "name": "Star TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/34/Star_TV_%28Turkey%29_logo.svg/960px-Star_TV_%28Turkey%29_logo.svg.png",
        "referer": "https://www.startv.com.tr/canli-yayin",
        "url": "https://dogus.daioncdn.net/startv/startv_720p.m3u8?app=a20ac41e-bdc3-4aa1-934d-26b484480ac9&ce=3&sid=8l4w3lst4co5",
    },
    {
        "name": "Euro Star TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/34/Star_TV_%28Turkey%29_logo.svg/960px-Star_TV_%28Turkey%29_logo.svg.png",
        "referer": "https://www.eurostartv.com.tr/",
        "url": "https://www.eurostartv.com.tr/api/proxy-video?url=https%3A%2F%2Fvideo.twimg.com%2Famplify_video%2F2131280911417139200%2Fvid%2Favc1%2F480x270%2Fd92T5MllfUaNPn9V.mp4%3Ftag%3D14",
    },
    {
        "name": "Show TV",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/3/36/Show_TV_logo.svg/960px-Show_TV_logo.svg.png",
        "referer": "https://www.showtv.com.tr/canli-yayin",
        "url": "https://yayin2.canlitv.fun/live/showtv.stream/playlist.m3u8?hash=49c1c888be72408857ba6f391a5ac42d",
    },
]

XUSUSI_SIRALANMIS_KANALLAR = [
    {
        "name": "Space TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://erlyvideo.izone.az:80/spacetv/mono.m3u8",
    },
    {
        "name": "Dünya TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://stream.dunyatv.az/live/dunyatv.m3u8",
    },
    {
        "name": "İctimai TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://live.itv.az/itv.m3u8",
    },
    {
        "name": "ATV Azərbaycan",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://lives.atv.az:5443/ATV_TV_STREAM/streams/atvcanli.m3u8",
    },
    {
        "name": "Az TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://109.205.166.68/server124/aztv/index3.m3u8?e=1676581573&st=AzGSZjk1DpXY1SLc1m4OvA",
    },
    {
        "name": "Xəzər TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://flussonic.izone.az:80/xezertv/mono.m3u8",
    },
    {
        "name": "ARB TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://flussonic.izone.az:80/arb/mono.m3u8",
    },
    {
        "name": "Kanal S",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://lives.atv.az:5443/KANAL-S/streams/kanals.m3u8",
    },
    {
        "name": "Kanal 17",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://85.132.78.122:8050/hls/stream/index.m3u8",
    },
    {
        "name": "ARB 24",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://flussonic.izone.az:80/arb24/mono.m3u8",
    },
    {
        "name": "Baku TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://rtmp.baku.tv/hls/bakutv.m3u8",
    },
    {
        "name": "Real TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://flussonic.izone.az:80/realtv/mono.m3u8",
    },
    {
        "name": "APA TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://stream.apa.tv/apastream/index.m3u8",
    },
    {
        "name": "Şirvan TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://a8.radyotelekom.com.tr/p/3326/hybrid/play.m3u8",
    },
    {
        "name": "FTV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://stream.ftv.az/live/ftv.m3u8",
    },
    {
        "name": "Ayaz TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://janya-ayaztv.vgcdn.net/ptnr-WebApp/title-Ayaz_TV/v1/vglive-sk-934820/main.m3u8",
    },
    {
        "name": "Azstar TV HD",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://live.livestreamtv.ca/azstar/amlst:azstar/playlist.m3u8",
    },
    {
        "name": "EL TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://85.132.53.162:1935/live/eltv/playlist.m3u8",
    },
    {
        "name": "KNTV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://cdn4.yayin.com.tr/kntv/tracks-v1a1/mono.m3u8",
    },
    {
        "name": "Show Plus",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://rtmp.showplus.tv/hls/myshow.m3u8",
    },
    {
        "name": "Kanal 65 Music",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://v2.catcast.tv/content/47437/seg-25409996-v1-a1/index.m3u8",
    },
    {
        "name": "Könül TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://cdn-konultvazerbaijan.yayin.com.tr:80/konultvazerbaijan/konultvazerbaijan/playlist.m3u8",
    },
    {
        "name": "Son Ümid TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://cdn-sonumidtv.yayin.com.tr/sonumidtv/sonumidtv/playlist.m3u8",
    },
    {
        "name": "Max TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://cdn4.yayin.com.tr/maxtv/tracks-v1a1/mono.m3u8",
    },
    {
        "name": "Mahnı TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://mahnitvonline.xyz/mahnitv/index.m3u8",
    },
    {
        "name": "Music Azerbaijan",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://cdn-sinematv.yayin.com.tr/sinematv/sinematv/playlist.m3u8",
    },
    {
        "name": "Now Music AZ",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://v2.catcast.tv/content/48694/seg-25410024-v1-a1/index.m3u8",
    },
    {
        "name": "Mədəniyyət TV",
        "group": "Azərbaycan",
        "logo": "",
        "url": "http://185.32.44.154/medeniyyet/index.m3u8",
    },
    {
        "name": "Sirius TV HD",
        "group": "Azərbaycan",
        "logo": "",
        "url": "https://streamsat.siriushdtv-onlineclap.workers.dev/siriustvhd.m3u8",
    },
    {
        "name": "Kanal 7",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/wlfyj5l.png",
        "url": "https://livetv.radyotvonline.net/kanal7live/kanal7avr/playlist.m3u8",
    },
    {
        "name": "ATV",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://rnttwmjcin.turknet.ercdn.net/lcpmvefbyo/atv/atv_480p.m3u8",
    },
    {
        "name": "Show Türk",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/fdZpGDj.png",
        "url": "https://rmtftbjlne.turknet.ercdn.net/bpeytmnqyp/showturk/showturk.m3u8",
    },
    {
        "name": "Show TV",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/1l7SCCu.png",
        "url": "https://rmtftbjlne.turknet.ercdn.net/bpeytmnqyp/showtv/showtv_1080p.m3u8",
    },
    {
        "name": "Kanal D",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://demiroren.daioncdn.net/kanald/kanald_1080p.m3u8?app=kanald_web",
    },
    {
        "name": "EURO D",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/x9kHsXo.png",
        "url": "https://live.duhnet.tv/S2/HLS_LIVE/eurodnp/playlist.m3u8",
    },
    {
        "name": "Star",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://dogus.daioncdn.net/startv/startv.m3u8?app=a20ac41e-bdc3-4aa1-934d-26b484480ac9",
    },
    {
        "name": "TV8",
        "group": "Türkiyə",
        "logo": "https://upload.wikimedia.org/wikipedia/tr/thumb/6/68/Tv8_Yeni_Logo.png/960px-Tv8_Yeni_Logo.png",
        "url": "https://tv8.daioncdn.net/tv8/tv8.m3u8?app=7ddc255a-ef47-4e81-ab14-c0e5f2949788&ce=3",
    },
    {
        "name": "A2",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/NqHla2V.png",
        "url": "http://58.147.140.106:8000/play/a0jj/index.m3u8",
    },
    {
        "name": "TV2",
        "group": "Türkiyə",
        "logo": "https://i.imgur.com/tNKPSkO.png",
        "url": "https://freem3u.xyz/api/live/play.m3u8?vid=255",
    },
    {
        "name": "Beyaz TV",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://beyaztv-live.daioncdn.net/beyaztv/beyaztv.m3u8",
    },
    {
        "name": "CBC Sport",
        "group": "İdman",
        "logo": "",
        "url": "http://flussonic.izone.az:80/cbcsporthd/mono.m3u8",
    },
    {
        "name": "İdman Azərbaycan",
        "group": "İdman",
        "logo": "",
        "url": "http://flussonic.izone.az:80/idmanaz/mono.m3u8",
    },
]

PRIORITET_18_SIYAHISI = [
    ("Redlight HD", "18+", ["redlight hd", "redlight"]),
    ("Private TV", "18+", ["private tv", "private hd", "private"]),
    ("Dorcel TV", "18+", ["dorcel tv", "dorcel hd", "dorcel"]),
    ("Playboy TV", "18+", ["playboy tv", "playboy"]),
    ("Hustler TV", "18+", ["blue hustler", "hustler hd", "hustler tv", "hustler"]),
    ("Brazzers TV Europe", "18+", ["brazzers tv europe", "brazzers tv", "brazzers"]),
]

IDMAN_ACAR_SOZLERI = [
    "sport", "sports", "spor", "idman", "cbc sport", "cbc spor",
    "a spor", "aspor", "fb tv", "gs tv", "beşiktaş", "besiktas",
    "sports tv", "tjk", "setanta", "bein sports", "матч", "match",
]

ELAVE_TURK_ACAR_SOZLERI = [
    "trt ", "a haber", "ahaber", "habertürk", "haberturk",
    "cnn türk", "cnn turk", "ntv", "halk tv", "szc", "sözcü", "sozcu", "tele1",
    "krt", "flash", "beyaz", "360", "tlc", "dmax", "nat geo", "national geographic",
    "disney", "minika", "cartoon network", "trt çocuk", "trt cocuk",
    "kral pop", "kral tv", "power",
]

KINO_ACAR_SOZLERI = [
    "kino", "cinema", "film", "movie", "movies", "boxoffice", "box office",
    "action", "drama", "comedy", "horror", "thriller", "sci-fi", "classic",
    "sinema", "dizi",
]

RUS_ACAR_SOZLERI = [
    "russia", "россия", "первый", "нтв", "тнт", "стс", "рен тв", "рен",
    "мир", "звезда", "твц", "пятница", "ю", "2x2", "суббота",
    "карусель", "мульт", "домашний", "спас", "ru ", " ру",
]

BOYUK_18_ACAR_SOZLERI = [
    "redlight", "private", "dorcel", "playboy", "hustler", "brazzers",
    "penthouse", "vivid", "hentai",
]

M3U8_IFADESI = re.compile(r"""https?://[^\s"'<>\\]+\.m3u8(?:[^\s"'<>\\]*)?""", re.I)
KECID_IFADESI = re.compile(r"""href=["']([^"']+)["']""", re.I)


def http_metn_al(unvan, referans="", gozleme=HTTP_GOZLEME):
    basliqlar = {"User-Agent": STANDART_BRAUZER}
    if referans and unvan_duzgundurmu(referans):
        basliqlar["Referer"] = referans
    sorgu = Request(unvan, headers=basliqlar)
    with urlopen(sorgu, timeout=gozleme, context=SSL_KONTEKSTI) as cavab:
        kod = getattr(cavab, "status", None) or cavab.getcode()
        baytlar = cavab.read()
        kodlasdirma = cavab.headers.get_content_charset() or "utf-8"
        return kod, baytlar.decode(kodlasdirma, errors="replace")


def metni_normallasdir(metn):
    metn = (metn or "").lower().replace("i̇", "i").replace("ı", "i")
    metn = re.sub(r"[^a-z0-9əğüşöç\s\.\+]", " ", metn)
    return re.sub(r"\s+", " ", metn).strip()


def adi_formatla(xam_ad, mecburi_ad=""):
    if mecburi_ad:
        return mecburi_ad.strip()
    return (xam_ad or "Kanal").replace("\n", " ").replace("\r", " ").strip() or "Kanal"


def m3u_metnini_oxu(metn):
    elementler = []
    cari_ad = "Kanal"
    cari_qrup = "Xarici Kanallar"
    cari_logo = ""
    cari_referans = ""

    for xam_setir in metn.splitlines():
        setir = xam_setir.strip()
        if not setir:
            continue
        if setir.startswith("#EXTINF:"):
            qrup_t = re.search(r'group-title="([^"]*)"', setir)
            logo_t = re.search(r'tvg-logo="([^"]*)"', setir)
            ref_t = re.search(r'http-referrer="([^"]*)"', setir)
            cari_qrup = qrup_t.group(1).strip() if qrup_t and qrup_t.group(1).strip() else "Xarici Kanallar"
            cari_logo = logo_t.group(1).strip() if logo_t else ""
            cari_referans = ref_t.group(1).strip() if ref_t else ""
            ad_hissesi = setir.split(",", 1)[1].strip() if "," in setir else "Kanal"
            cari_ad = ad_hissesi or "Kanal"
        elif not setir.startswith("#"):
            if setir.startswith(("http://", "https://", "rtmp://", "rtsp://")):
                elementler.append({
                    "name": cari_ad,
                    "group": cari_qrup,
                    "logo": cari_logo,
                    "referer": cari_referans,
                    "links": [setir],
                })
            cari_ad = "Kanal"
            cari_qrup = "Xarici Kanallar"
            cari_logo = ""
            cari_referans = ""
    return elementler


def xarici_m3u_cek(unvanlar):
    toplanan = []
    for m3u_unvani in unvanlar:
        if not isinstance(m3u_unvani, str) or not m3u_unvani.startswith(("http://", "https://")):
            continue
        try:
            kod, metn = http_metn_al(m3u_unvani, gozleme=HTTP_GOZLEME)
            if kod == 200 and metn:
                oxunan = m3u_metnini_oxu(metn)
                print(f"Xarici M3U {m3u_unvani} {len(oxunan)} kanal tapildi")
                toplanan.extend(oxunan)
        except Exception as xeta:
            print(f"Xarici M3U xetasi {m3u_unvani} {xeta}")
    return toplanan


def unvan_duzgundurmu(unvan):
    if not isinstance(unvan, str):
        return False
    unvan = unvan.strip()
    if not unvan or "YENI_" in unvan:
        return False
    if not unvan.startswith(("http://", "https://", "rtmp://", "rtsp://")):
        return False
    bolunen = urlparse(unvan)
    return bool(bolunen.netloc)


def suretli_canli_yoxla(unvan, referans=""):
    basliqlar = {"User-Agent": STANDART_BRAUZER}
    if referans and unvan_duzgundurmu(referans):
        basliqlar["Referer"] = referans
    try:
        sorgu = Request(unvan, headers=basliqlar)
        with urlopen(sorgu, timeout=HTTP_GOZLEME, context=SSL_KONTEKSTI) as cavab:
            kod = getattr(cavab, "status", None) or cavab.getcode()
            canlidir = kod in (200, 206)
            if canlidir and ".m3u8" in unvan.lower():
                parca = cavab.read(512)
                canlidir = len(parca) > 0
            return canlidir
    except (HTTPError, URLError, Exception):
        return False


def yayim_gosterirmi(unvan, referans="", ciddi_ffmpeg=False):
    if not suretli_canli_yoxla(unvan, referans):
        return False
    if not ciddi_ffmpeg:
        return True

    emr = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-user_agent",
        STANDART_BRAUZER,
    ]
    if referans and unvan_duzgundurmu(referans):
        emr.extend(["-headers", f"Referer: {referans}\r\n"])
    emr.extend(["-i", unvan, "-t", "1", "-f", "null", "-"])

    try:
        netice = subprocess.run(
            emr,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=FFMPEG_GOZLEME,
        )
        return netice.returncode == 0
    except Exception:
        return False


def m3u8_linkleri_cixar(html, esas_unvan):
    netice = []
    for m in M3U8_IFADESI.findall(html or ""):
        temiz = m.replace("\\/", "/").replace("&amp;", "&").strip()
        temiz = re.sub(r'[,;)\]]+$', "", temiz)
        tam = urljoin(esas_unvan, temiz)
        if unvan_duzgundurmu(tam) and tam not in netice:
            netice.append(tam)
    return netice


def slug_adi_tap(unvan_veya_slug):
    yol = urlparse(unvan_veya_slug).path
    hisseler = [h for h in yol.strip("/").split("/") if h and h.lower() not in {"live", "hls", "stream"}]
    for h in reversed(hisseler):
        if ".m3u8" in h.lower():
            continue
        h = re.sub(r"\.stream$", "", h, flags=re.I)
        h = re.sub(r"-(?:izle|canli|canli-yayin)(?:-\d+)?$", "", h, flags=re.I)
        h = re.sub(r"-\d+$", "", h)
        parcalar = [p for p in re.split(r"[-_]+", h) if p]
        if parcalar:
            return " ".join(p.upper() if len(p) <= 3 else p.capitalize() for p in parcalar)
    return "Türk Kanalı"


def portal_yayimlarini_topla(portal_unvanlari, az_kanal_adlari):
    uygun_linkler = {metni_normallasdir(ad): [] for ad in az_kanal_adlari}
    elave_portal_kanallari = []
    baxilmis_sehifeler = set()

    for p_unvan in portal_unvanlari:
        if not unvan_duzgundurmu(p_unvan) or p_unvan in baxilmis_sehifeler:
            continue
        baxilmis_sehifeler.add(p_unvan)
        tapilan_say = 0
        try:
            kod, html = http_metn_al(p_unvan, referans=p_unvan, gozleme=7)
            if kod != 200 or not html:
                continue

            tapilan_m3u8 = m3u8_linkleri_cixar(html, p_unvan)
            tapilan_say += len(tapilan_m3u8)

            for u in tapilan_m3u8:
                yer = html.find(u)
                parca = html[max(0, yer - 350): min(len(html), yer + 350)]
                temiz_parca = metni_normallasdir(re.sub(r"<[^>]+>", " ", parca))

                uygun_acar = None
                for kanal_adi in az_kanal_adlari:
                    norm_kanal = metni_normallasdir(kanal_adi)
                    if norm_kanal and norm_kanal in temiz_parca:
                        uygun_acar = norm_kanal
                        break

                if uygun_acar:
                    if u not in uygun_linkler[uygun_acar]:
                        uygun_linkler[uygun_acar].append(u)
                else:
                    elave_portal_kanallari.append({
                        "name": f"AZ Portal {urlparse(p_unvan).netloc}",
                        "group": ELAVE_AZ_QRUPU,
                        "logo": "",
                        "referer": p_unvan,
                        "url": u,
                    })

            esas_domen = urlparse(p_unvan).netloc
            alt_say = 0
            for kecid in KECID_IFADESI.findall(html):
                if alt_say >= 25:
                    break
                alt_unvan = urljoin(p_unvan, kecid)
                if urlparse(alt_unvan).netloc == esas_domen and alt_unvan not in baxilmis_sehifeler:
                    if any(acar in alt_unvan.lower() for acar in ("tv", "live", "watch", "kanal", "az")):
                        baxilmis_sehifeler.add(alt_unvan)
                        alt_say += 1
                        try:
                            alt_kod, alt_html = http_metn_al(alt_unvan, referans=p_unvan, gozleme=4)
                            if alt_kod == 200 and alt_html:
                                alt_metn = metni_normallasdir(re.sub(r"<[^>]+>", " ", alt_html))
                                for su in m3u8_linkleri_cixar(alt_html, alt_unvan):
                                    tapilan_say += 1
                                    yerlesdirildi = False
                                    for kanal_adi in az_kanal_adlari:
                                        norm_kanal = metni_normallasdir(kanal_adi)
                                        if norm_kanal and (norm_kanal in alt_metn or norm_kanal in metni_normallasdir(alt_unvan)):
                                            if su not in uygun_linkler[norm_kanal]:
                                                uygun_linkler[norm_kanal].append(su)
                                            yerlesdirildi = True
                                            break
                                    if not yerlesdirildi:
                                        elave_portal_kanallari.append({
                                            "name": f"AZ {urlparse(alt_unvan).path.strip('/') or urlparse(alt_unvan).netloc}",
                                            "group": ELAVE_AZ_QRUPU,
                                            "logo": "",
                                            "referer": alt_unvan,
                                            "url": su,
                                        })
                        except Exception:
                            pass
            print(f"Portal {p_unvan} {tapilan_say} eded m3u8 link tapildi")
        except Exception as xeta:
            print(f"Portal xetasi {p_unvan} {xeta}")

    return uygun_linkler, elave_portal_kanallari


def azerbaycan_m3u8_linklerini_topla(xarici_menbeler, az_esas_adlar):
    elave_az_m3u8 = []
    gorulen_urller = {c["url"].strip() for c in XUSUSI_SIRALANMIS_KANALLAR if c.get("group") == "Azərbaycan" and c.get("url")}
    norm_az_adlar = [metni_normallasdir(a) for a in az_esas_adlar if metni_normallasdir(a)]

    for menbe in xarici_menbeler:
        if not isinstance(menbe, str) or "az" not in menbe.lower():
            continue
        try:
            kod, metn = http_metn_al(menbe, gozleme=HTTP_GOZLEME)
            if kod == 200 and metn:
                for k in m3u_metnini_oxu(metn):
                    ilk = next((l.strip() for l in (k.get("links") or []) if unvan_duzgundurmu(l) and ".m3u8" in l.lower()), "")
                    if ilk and ilk not in gorulen_urller:
                        gorulen_urller.add(ilk)
                        elave_az_m3u8.append({
                            "name": adi_formatla(k.get("name", "Azərbaycan Kanalı")),
                            "group": "Azərbaycan",
                            "logo": k.get("logo", ""),
                            "referer": menbe,
                            "url": ilk,
                        })
                for u in m3u8_linkleri_cixar(metn, menbe):
                    if u not in gorulen_urller:
                        gorulen_urller.add(u)
                        ad_namized = slug_adi_tap(u)
                        if any(na in metni_normallasdir(u) for na in norm_az_adlar) or "az" in u.lower():
                            elave_az_m3u8.append({
                                "name": f"{ad_namized} (M3U8)",
                                "group": "Azərbaycan",
                                "logo": "",
                                "referer": menbe,
                                "url": u,
                            })
        except Exception:
            pass

    for p_unvan in STANDART_PORTALLAR:
        try:
            kod, html = http_metn_al(p_unvan, referans=p_unvan, gozleme=6)
            if kod == 200 and html:
                for u in m3u8_linkleri_cixar(html, p_unvan):
                    if u not in gorulen_urller:
                        gorulen_urller.add(u)
                        elave_az_m3u8.append({
                            "name": f"{slug_adi_tap(u)} (M3U8)",
                            "group": "Azərbaycan",
                            "logo": "",
                            "referer": p_unvan,
                            "url": u,
                        })
        except Exception:
            pass

    return elave_az_m3u8


def yeni_kanal_yaddasini_oxu():
    if not YENI_KANAL_YADDAS_YOLU.exists():
        return {}
    try:
        data = json.loads(YENI_KANAL_YADDAS_YOLU.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def yeni_kanal_yaddasini_yaz(melumat):
    YENI_KANAL_YADDAS_YOLU.write_text(json.dumps(melumat, ensure_ascii=False, indent=2), encoding="utf-8")


def showtv_sehifesinden_kanallari_cek(movcud_acarlar):
    yaddas = yeni_kanal_yaddasini_oxu()
    yeni_qrup_kanallari = []
    all_channels_kanallari = []
    yeni_yaddas = dict(yaddas)
    bu_defe_gorulen = set()

    try:
        kod, html = http_metn_al(SHOWTV_SEHIFESI, referans=SHOWTV_SEHIFESI, gozleme=8)
        if kod != 200 or not html:
            return yeni_qrup_kanallari, all_channels_kanallari
    except Exception as xeta:
        print(f"ShowTV sehife xetasi {SHOWTV_SEHIFESI} {xeta}")
        return yeni_qrup_kanallari, all_channels_kanallari

    namized_elementler = []
    for kecid in KECID_IFADESI.findall(html):
        tam = urljoin(SHOWTV_SEHIFESI, kecid.split("#")[0])
        if urlparse(tam).netloc == urlparse(SHOWTV_SEHIFESI).netloc and "izle" in tam.lower():
            if tam not in [x["page"] for x in namized_elementler]:
                namized_elementler.append({"page": tam, "name": slug_adi_tap(tam)})

    for u in m3u8_linkleri_cixar(html, SHOWTV_SEHIFESI):
        ad = slug_adi_tap(u)
        acar = metni_normallasdir(ad)
        if acar and acar not in movcud_acarlar and acar not in bu_defe_gorulen:
            bu_defe_gorulen.add(acar)
            namized_elementler.append({"page": SHOWTV_SEHIFESI, "name": ad, "direct_url": u})

    for item in namized_elementler[:50]:
        ad = item["name"]
        acar = metni_normallasdir(ad)
        if not acar or acar in movcud_acarlar or acar in bu_defe_gorulen:
            continue

        secilen_url = item.get("direct_url", "")
        referans = item["page"]

        if not secilen_url and item["page"] != SHOWTV_SEHIFESI:
            try:
                sub_kod, sub_html = http_metn_al(item["page"], referans=SHOWTV_SEHIFESI, gozleme=5)
                if sub_kod == 200 and sub_html:
                    basliq_t = re.search(r"<title[^>]*>([^<]+)</title>", sub_html, re.I)
                    if basliq_t:
                        temiz_ad = re.sub(
                            r"\s*(?:Canlı\s*İzle|İzle|Canlı\s*Yayın|-\s*Canlı\s*TV).*$",
                            "",
                            basliq_t.group(1).strip(),
                            flags=re.I,
                        ).strip()
                        if temiz_ad:
                            ad = temiz_ad
                            acar = metni_normallasdir(ad)
                            if not acar or acar in movcud_acarlar or acar in bu_defe_gorulen:
                                continue

                    linkler = m3u8_linkleri_cixar(sub_html, item["page"])
                    for l in linkler:
                        if suretli_canli_yoxla(l, item["page"]):
                            secilen_url = l
                            break
                    if not secilen_url and linkler:
                        secilen_url = linkler[0]
            except Exception:
                pass

        if not secilen_url or not unvan_duzgundurmu(secilen_url):
            continue

        bu_defe_gorulen.add(acar)
        kanal_obyekti = {
            "name": ad,
            "logo": "",
            "referer": referans,
            "url": secilen_url,
        }

        if acar in yaddas:
            k_all = dict(kanal_obyekti)
            k_all["group"] = ALL_CHANNELS_QRUPU
            all_channels_kanallari.append(k_all)
            yeni_yaddas[acar] = k_all
        else:
            k_yeni = dict(kanal_obyekti)
            k_yeni["group"] = YENI_KANALLAR_QRUPU
            yeni_qrup_kanallari.append(k_yeni)

            k_sonraki = dict(kanal_obyekti)
            k_sonraki["group"] = ALL_CHANNELS_QRUPU
            yeni_yaddas[acar] = k_sonraki

    for acar, k_kohne in yaddas.items():
        if acar not in movcud_acarlar and acar not in bu_defe_gorulen:
            k_saxla = dict(k_kohne)
            k_saxla["group"] = ALL_CHANNELS_QRUPU
            all_channels_kanallari.append(k_saxla)

    yeni_kanal_yaddasini_yaz(yeni_yaddas)
    print(f"ShowTV sehifesi: Yeni Kanallar {len(yeni_qrup_kanallari)}, All Channels {len(all_channels_kanallari)}")
    return yeni_qrup_kanallari, all_channels_kanallari


def yeni_islek_link_tap(ad, referans, yoxlanmis_linkler, namized_hovuz, ciddi_ffmpeg):
    if not metni_normallasdir(ad):
        return None
    for namized in namized_hovuz[:8]:
        if not isinstance(namized, str):
            continue
        u = namized.strip()
        if not unvan_duzgundurmu(u) or u in yoxlanmis_linkler:
            continue
        yoxlanmis_linkler.add(u)
        if yayim_gosterirmi(u, referans or u, ciddi_ffmpeg=ciddi_ffmpeg):
            return u
    return None


def kanali_yoxla(kanal, mecburi_ad="", mecburi_qrup="", mecburi_logo="", yeni_namizedler=None, ciddi_ffmpeg=False):
    ad = adi_formatla(str(kanal.get("name", "Kanal")), mecburi_ad=mecburi_ad)
    qrup = mecburi_qrup or (str(kanal.get("group") or "Xarici Kanallar").replace('"', "").strip() or "Xarici Kanallar")
    logo = mecburi_logo or str(kanal.get("logo") or "").strip()
    referans = str(kanal.get("referer") or kanal.get("page_url") or "").strip()

    xam_linkler = kanal.get("links")
    if not isinstance(xam_linkler, list):
        tek_link = kanal.get("url") or kanal.get("stream_url") or kanal.get("link") or ""
        xam_linkler = [tek_link] if tek_link else []

    kecidli_linkler = []
    gorulen = set()
    for l in xam_linkler:
        if isinstance(l, str):
            u = l.strip()
            if unvan_duzgundurmu(u) and u not in gorulen:
                gorulen.add(u)
                kecidli_linkler.append(u)

    if not kecidli_linkler and not yeni_namizedler:
        return None

    for u in kecidli_linkler[:4]:
        if yayim_gosterirmi(u, referans, ciddi_ffmpeg=ciddi_ffmpeg):
            return {
                "name": ad,
                "group": qrup,
                "logo": logo,
                "referer": referans if unvan_duzgundurmu(referans) else "",
                "url": u,
                "found_new_url": "",
                "is_showing": True,
            }

    yeni_tapilan = yeni_islek_link_tap(ad, referans, gorulen, yeni_namizedler or [], ciddi_ffmpeg=ciddi_ffmpeg)
    if yeni_tapilan:
        return {
            "name": ad,
            "group": qrup,
            "logo": logo,
            "referer": referans if unvan_duzgundurmu(referans) else "",
            "url": yeni_tapilan,
            "found_new_url": yeni_tapilan,
            "is_showing": True,
        }

    return None


def prioritet_slot_uygundurmu(element, slot_adi, leqebler):
    namizedler = [metni_normallasdir(str(element.get("name", "")))]
    ek_leqebler = element.get("aliases")
    if isinstance(ek_leqebler, list):
        for a in ek_leqebler:
            if isinstance(a, str):
                namizedler.append(metni_normallasdir(a))

    norm_leqebler = [metni_normallasdir(x) for x in [slot_adi] + leqebler if metni_normallasdir(x)]
    for namized in namizedler:
        if not namized:
            continue
        for nl in norm_leqebler:
            if namized == nl or re.search(rf"(?:^|\s){re.escape(nl)}(?:$|\s)", namized):
                return True
    return False


def ikinci_dereceli_qrup_sec(element):
    ad_norm = metni_normallasdir(str(element.get("name", "")))
    qrup_norm = metni_normallasdir(str(element.get("group", "")))
    link_norm = metni_normallasdir(str((element.get("links") or [""])[0] if isinstance(element.get("links"), list) else element.get("url", "")))
    birlesik = f"{ad_norm} {qrup_norm}"

    if any(re.search(rf"(?:^|\s){re.escape(k)}(?:$|\s)", birlesik) for k in BOYUK_18_ACAR_SOZLERI):
        return "adult"
    if any(k in birlesik for k in IDMAN_ACAR_SOZLERI):
        return "sport"
    if any(k in birlesik for k in KINO_ACAR_SOZLERI):
        return "kino"
    if any(k in birlesik for k in ELAVE_TURK_ACAR_SOZLERI) or "tr.m3u" in link_norm or "türkiyə" in qrup_norm or "turkiye" in qrup_norm or "turkey" in qrup_norm:
        return "extra_tr"
    if any(k in birlesik for k in RUS_ACAR_SOZLERI) or re.search(r"[а-яё]", str(element.get("name", "")).lower()) or "ru.m3u" in link_norm or "russia" in qrup_norm:
        return "ru"
    if "az.m3u" in link_norm or "azərbaycan" in qrup_norm or "azerbaijan" in qrup_norm:
        return "extra_az"
    return "foreign"


def yaddasi_yaz(yaddas):
    YADDAS_JSON_YOLU.write_text(json.dumps(yaddas, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    if not KANALLAR_JSON_YOLU.exists():
        raise FileNotFoundError(f"channels.json fayli tapilmadi {KANALLAR_JSON_YOLU}")

    with open(KANALLAR_JSON_YOLU, "r", encoding="utf-8") as fayl:
        konfiq = json.load(fayl)

    pleylist_basligi = str(konfiq.get("Playlist_title") or STANDART_BASLIQ).strip() or STANDART_BASLIQ
    cixis_adi = str(konfiq.get("output_file") or "playlist.m3u").strip() or "playlist.m3u"
    cixis_yolu = ESAS_QOVLUK / cixis_adi

    esas_kanallar = [c for c in (konfiq.get("channels") or []) if isinstance(c, dict)]
    xarici_menbeler = [u for u in (konfiq.get("external_m3u_sources") or konfiq.get("sources") or []) if isinstance(u, str)]
    portallar = [u for u in (konfiq.get("portals") or STANDART_PORTALLAR) if isinstance(u, str)]

    butun_xarici = list(esas_kanallar)
    if xarici_menbeler:
        butun_xarici.extend(xarici_m3u_cek(xarici_menbeler))

    ada_gore_namizedler = {}
    for xarici_kanal in butun_xarici:
        acar = metni_normallasdir(str(xarici_kanal.get("name", "")))
        linkler = xarici_kanal.get("links") if isinstance(xarici_kanal.get("links"), list) else (
            [xarici_kanal.get("url")] if xarici_kanal.get("url") else []
        )
        if acar:
            for l in linkler:
                if isinstance(l, str) and unvan_duzgundurmu(l):
                    ada_gore_namizedler.setdefault(acar, []).append(l.strip())

    az_esas_adlar = [c["name"] for c in XUSUSI_SIRALANMIS_KANALLAR if c.get("group") == "Azərbaycan"]
    portal_uygun, portal_elave = portal_yayimlarini_topla(portallar, az_esas_adlar)
    elave_az_m3u8 = azerbaycan_m3u8_linklerini_topla(xarici_menbeler, az_esas_adlar)

    turk_oncelik_isler = [
        (element, element["name"], "Türkiyə", element.get("logo", ""), f"turk_top:{i:05d}", False)
        for i, element in enumerate(TURK_ONCELIK_KANALLARI)
    ]

    prioritet_isler = list(turk_oncelik_isler) + [
        (element, element["name"], element["group"], element.get("logo", ""), f"custom:{i:05d}", True)
        for i, element in enumerate(XUSUSI_SIRALANMIS_KANALLAR)
    ]

    istifade_olunan_indeksler = set()
    for slot_idx, (slot_adi, slot_qrupu, leqebler) in enumerate(PRIORITET_18_SIYAHISI):
        for idx, element in enumerate(butun_xarici):
            if idx in istifade_olunan_indeksler:
                continue
            if prioritet_slot_uygundurmu(element, slot_adi, leqebler):
                prioritet_isler.append((element, slot_adi, slot_qrupu, "", f"adult_priority:{slot_idx:05d}", True))
                istifade_olunan_indeksler.add(idx)

    idman_xam = []
    elave_turk_xam = []
    rus_xam = []
    kino_xam = []
    elave_az_xam = list(portal_elave) + list(elave_az_m3u8)
    xarici_xam = []
    boyuk_18_xam = []

    for idx, element in enumerate(butun_xarici):
        if idx in istifade_olunan_indeksler:
            continue
        qrup_novu = ikinci_dereceli_qrup_sec(element)
        if qrup_novu == "sport":
            idman_xam.append(element)
        elif qrup_novu == "extra_tr":
            elave_turk_xam.append(element)
        elif qrup_novu == "ru":
            rus_xam.append(element)
        elif qrup_novu == "kino":
            kino_xam.append(element)
        elif qrup_novu == "extra_az":
            elave_az_xam.append(element)
        elif qrup_novu == "adult":
            boyuk_18_xam.append(element)
        else:
            xarici_xam.append(element)

    ada_gore_sirala = lambda x: (metni_normallasdir(str(x.get("name", ""))), str(x.get("name", "")))

    ikinci_dereceli_isler = []
    for sira, element in enumerate(sorted(elave_az_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", ELAVE_AZ_QRUPU, "", f"extra_az:{sira:05d}", True))
    for sira, element in enumerate(sorted(elave_turk_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", "Türkiyə", "", f"extra_tr:{sira:05d}", True))
    for sira, element in enumerate(sorted(idman_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", "İdman", "", f"sport:{sira:05d}", False))
    for sira, element in enumerate(sorted(rus_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", "Rus", "", f"ru:{sira:05d}", False))
    for sira, element in enumerate(sorted(kino_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", "Kino Kanalları", "", f"kino:{sira:05d}", False))
    for sira, element in enumerate(sorted(xarici_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", "Xarici Kanallar", "", f"foreign:{sira:05d}", False))
    for sira, element in enumerate(sorted(boyuk_18_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", "18+", "", f"adult:{sira:05d}", False))

    cari_isler = prioritet_isler + ikinci_dereceli_isler[:MAX_IKINCI_DERECELI_YOXLAMA]

    birbasa_az_kanallari = []
    yoxlanacaq_isler = []
    gorulen_acarlar = set()

    for element, m_ad, m_qrup, m_logo, s_acari, ciddi_ff in cari_isler:
        if s_acari.startswith("turk_top:"):
            linkler = element.get("links") if isinstance(element.get("links"), list) else (
                [element.get("url")] if element.get("url") else []
            )
            ilk_link = next((l.strip() for l in linkler if isinstance(l, str) and unvan_duzgundurmu(l)), "")
            if ilk_link:
                birbasa_az_kanallari.append({
                    "name": adi_formatla(str(element.get("name", "Kanal")), mecburi_ad=m_ad),
                    "group": "Türkiyə",
                    "logo": m_logo or str(element.get("logo") or "").strip(),
                    "referer": str(element.get("referer") or element.get("page_url") or "").strip(),
                    "url": ilk_link,
                    "found_new_url": "",
                    "is_showing": True,
                    "_order_key": s_acari,
                })
            continue

        if s_acari.startswith("custom:") and m_qrup == "Azərbaycan":
            linkler = element.get("links") if isinstance(element.get("links"), list) else (
                [element.get("url")] if element.get("url") else []
            )
            ilk_link = next((l.strip() for l in linkler if isinstance(l, str) and unvan_duzgundurmu(l)), "")
            if ilk_link:
                birbasa_az_kanallari.append({
                    "name": adi_formatla(str(element.get("name", "Kanal")), mecburi_ad=m_ad),
                    "group": m_qrup,
                    "logo": m_logo or str(element.get("logo") or "").strip(),
                    "referer": str(element.get("referer") or element.get("page_url") or "").strip(),
                    "url": ilk_link,
                    "found_new_url": "",
                    "is_showing": True,
                    "_order_key": s_acari,
                })
            continue

        norm_kanal = metni_normallasdir(m_ad or str(element.get("name", "")))
        yaddas_acari = f"{s_acari}|{norm_kanal}"
        if yaddas_acari in gorulen_acarlar:
            continue
        gorulen_acarlar.add(yaddas_acari)
        namizedler = list(portal_uygun.get(norm_kanal, [])) + list(ada_gore_namizedler.get(norm_kanal, []))
        yoxlanacaq_isler.append((element, m_ad, m_qrup, m_logo, s_acari, namizedler, yaddas_acari, ciddi_ff))

    print(f"Birbasa elave olunan oncelikli kanallar {len(birbasa_az_kanallari)}")
    print(f"Umumi yoxlanacaq kanal sayi {len(yoxlanacaq_isler)}")

    yoxlanmis_neticeler = list(birbasa_az_kanallari)
    berpa_olunan_say = 0
    islek_yaddas = {}

    with ThreadPoolExecutor(max_workers=MAX_ISCI) as icraci:
        for is_melumati, netice in zip(
            yoxlanacaq_isler,
            icraci.map(
                lambda t: kanali_yoxla(
                    t[0],
                    mecburi_ad=t[1],
                    mecburi_qrup=t[2],
                    mecburi_logo=t[3],
                    yeni_namizedler=t[5],
                    ciddi_ffmpeg=t[7],
                ),
                yoxlanacaq_isler,
            ),
        ):
            if netice and netice.get("is_showing") and netice.get("url"):
                yaddas_acari = is_melumati[6]
                if netice.get("found_new_url"):
                    berpa_olunan_say += 1
                netice["_order_key"] = is_melumati[4]
                yoxlanmis_neticeler.append(netice)
                islek_yaddas[yaddas_acari] = {
                    "name": netice["name"],
                    "original_group": netice["group"],
                    "logo": netice["logo"],
                    "referer": netice["referer"],
                    "links": [netice["url"]],
                    "order_key": is_melumati[4],
                }

    yaddasi_yaz(islek_yaddas)
    yoxlanmis_neticeler.sort(key=lambda x: x["_order_key"])

    unikal_islek = []
    gorulen_prioritet_slotlar = set()
    gorulen_unvanlar = set()
    gorulen_ad_acarlari = set()

    for netice in yoxlanmis_neticeler:
        sira_acari = netice["_order_key"]
        if sira_acari.startswith(("turk_top:", "custom:", "adult_priority:")):
            if sira_acari in gorulen_prioritet_slotlar or netice["url"] in gorulen_unvanlar:
                continue
            gorulen_prioritet_slotlar.add(sira_acari)
            gorulen_unvanlar.add(netice["url"])
            gorulen_ad_acarlari.add(metni_normallasdir(netice["name"]))
            unikal_islek.append(netice)
        else:
            if netice["url"] in gorulen_unvanlar:
                continue
            gorulen_unvanlar.add(netice["url"])
            gorulen_ad_acarlari.add(metni_normallasdir(netice["name"]))
            unikal_islek.append(netice)

    yeni_showtv_kanallari, all_showtv_kanallari = showtv_sehifesinden_kanallari_cek(gorulen_ad_acarlari)
    for idx_y, y_kanal in enumerate(yeni_showtv_kanallari):
        if y_kanal["url"] not in gorulen_unvanlar:
            gorulen_unvanlar.add(y_kanal["url"])
            unikal_islek.append({
                "name": y_kanal["name"],
                "group": y_kanal["group"],
                "logo": y_kanal.get("logo", ""),
                "referer": y_kanal.get("referer", ""),
                "url": y_kanal["url"],
                "found_new_url": "",
                "is_showing": True,
                "_order_key": f"new_showtv:{idx_y:05d}",
            })

    for idx_a, a_kanal in enumerate(all_showtv_kanallari):
        if a_kanal["url"] not in gorulen_unvanlar:
            gorulen_unvanlar.add(a_kanal["url"])
            unikal_islek.append({
                "name": a_kanal["name"],
                "group": a_kanal["group"],
                "logo": a_kanal.get("logo", ""),
                "referer": a_kanal.get("referer", ""),
                "url": a_kanal["url"],
                "found_new_url": "",
                "is_showing": True,
                "_order_key": f"all_showtv:{idx_a:05d}",
            })

    hustler_513_index = min(512, len(unikal_islek))
    hustler_item = {
        "name": "Hustler",
        "group": "18+",
        "logo": "",
        "referer": "",
        "url": "http://5.57.74.130:8000/play/a0df/index.m3u8",
        "found_new_url": "",
        "is_showing": True,
        "_order_key": "slot:00513",
    }
    unikal_islek.insert(hustler_513_index, hustler_item)

    setirler = [f'#EXTM3U xtv-name="{pleylist_basligi}"']
    for kanal in unikal_islek:
        extinf = f'#EXTINF:-1 group-title="{kanal["group"]}"'
        if kanal["logo"]:
            extinf += f' tvg-logo="{kanal["logo"]}"'
        extinf += f',{kanal["name"]}'
        setirler.append(extinf)
        if kanal["referer"]:
            setirler.append(f'#EXTVLCOPT:http-referrer={kanal["referer"]}')
        setirler.append(kanal["url"])

    cixis_yolu.write_text("\n".join(setirler) + "\n", encoding="utf-8")
    print(f"Gosteren {len(unikal_islek)} Yeni linkle qayidan {berpa_olunan_say} Fayl {cixis_yolu}")


if __name__ == "__main__":
    main()
