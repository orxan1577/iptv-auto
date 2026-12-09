import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse, urljoin
import requests

ESAS_QOVLUK = Path(__file__).resolve().parent
KANALLAR_JSON_YOLU = ESAS_QOVLUK / "channels.json"
YADDAS_JSON_YOLU = ESAS_QOVLUK / "known_channels.json"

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

ELAVE_AZ_QRUPU = "Əlavə Azərbaycan"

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
            cavab = requests.get(m3u_unvani, headers={"User-Agent": STANDART_BRAUZER}, timeout=HTTP_GOZLEME)
            if cavab.status_code == 200 and cavab.text:
                oxunan = m3u_metnini_oxu(cavab.text)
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
        cavab = requests.get(unvan, headers=basliqlar, stream=True, timeout=HTTP_GOZLEME, allow_redirects=True)
        canlidir = cavab.status_code in (200, 206)
        if canlidir and ".m3u8" in unvan.lower():
            parca = next(cavab.iter_content(chunk_size=512), b"")
            canlidir = len(parca) > 0
        cavab.close()
        return canlidir
    except Exception:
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
            cavab = requests.get(p_unvan, headers={"User-Agent": STANDART_BRAUZER, "Referer": p_unvan}, timeout=7)
            if cavab.status_code != 200 or not cavab.text:
                continue

            html = cavab.text
            tapilan_m3u8 = [urljoin(p_unvan, m.replace("\\/", "/")) for m in M3U8_IFADESI.findall(html)]
            tapilan_say += len(tapilan_m3u8)

            for u in tapilan_m3u8:
                if not unvan_duzgundurmu(u):
                    continue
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
                            alt_cavab = requests.get(alt_unvan, headers={"User-Agent": STANDART_BRAUZER, "Referer": p_unvan}, timeout=4)
                            if alt_cavab.status_code == 200 and alt_cavab.text:
                                alt_html = alt_cavab.text
                                alt_metn = metni_normallasdir(re.sub(r"<[^>]+>", " ", alt_html))
                                for m3u8_tapilan in M3U8_IFADESI.findall(alt_html):
                                    su = urljoin(alt_unvan, m3u8_tapilan.replace("\\/", "/"))
                                    if not unvan_duzgundurmu(su):
                                        continue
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
            if isinstance(a,
