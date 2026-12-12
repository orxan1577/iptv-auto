import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse, urljoin
import requests

ESAS_QOVLUK = Path(__file__).resolve().parent
KANALLAR_JSON_YOLU = ESAS_QOVLUK / "channels.json"
SEXSI_KANALLAR_JSON_YOLU = ESAS_QOVLUK / "custom_channels.json"
YADDAS_JSON_YOLU = ESAS_QOVLUK / "known_channels.json"

MAX_ISCI = 48
FFMPEG_GOZLEME = 4
HTTP_GOZLEME = 3
MAX_IKINCI_DERECELI_YOXLAMA = 2500
MAKSIMUM_ELAVE_KANAL = 1000

STANDART_BASLIQ = "ORXAN USTA 0508932436"
STANDART_BRAUZER = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

STANDART_PORTALLAR = [
    "https://kontakttv.az/az",
    "https://kinon.az/",
]

AZ_PORTALLAR = [
    "https://kontakttv.az/az",
    "https://kinon.az/",
    "https://aztv.az/",
    "https://itv.az/",
    "https://operativmm.az/tr/canli-tv",
]

TURK_PORTALLAR = [
    "https://www.canlitv.com/",
    "https://www.canlitv.vin/",
    "https://www.canlitv.life/",
    "https://www.tv8.com.tr/canli-yayin",
    "https://www.showtv.com.tr/canli-yayin",
    "https://www.kanald.com.tr/canli-yayin",
    "https://www.startv.com.tr/canli-yayin",
    "https://www.atv.com.tr/canli-yayin",
    "https://www.nowtv.com.tr/canli-yayin",
    "https://www.trtizle.com/",
]

RUS_PORTALLAR = [
    "https://www.1tv.ru/live",
    "https://smotrim.ru/",
    "https://www.ntv.ru/air/",
    "https://rutube.ru/live/",
    "https://okko.tv/channels",
]

ELAVE_AZ_QRUPU = "Əlavə Azərbaycan"
FUTBOL_QRUPU = "Futbol"
TURK_SINEMA_QRUPU = "Türk Sinema"
RUS_KINO_QRUPU = "Rus Kino"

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
        "name": "NOW TV",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://uycyyuuzyh.turknet.ercdn.net/nphindgytw/nowtv/nowtv.m3u8",
    },
    {
        "name": "Star TV",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://dogus.daioncdn.net/startv/startv_720p.m3u8?app=a20ac41e-bdc3-4aa1-934d-26b484480ac9&ce=3&sid=8l4w3lst4co5",
    },
    {
        "name": "Euro Star TV",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://www.eurostartv.com.tr/api/proxy-video?url=https%3A%2F%2Fvideo.twimg.com%2Famplify_video%2F2131280911417139200%2Fvid%2Favc1%2F480x270%2Fd92T5MllfUaNPn9V.mp4%3Ftag%3D14",
    },
    {
        "name": "Show TV",
        "group": "Türkiyə",
        "logo": "",
        "url": "https://yayin2.canlitv.fun/live/showtv.stream/playlist.m3u8?hash=49c1c888be72408857ba6f391a5ac42d",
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

XUSUSI_RUS_KANALLARI = [
    {"name": "НТВ", "aliases": ["нтв", "ntv", "нтв hd"]},
    {"name": "ТНТ", "aliases": ["тнт", "tnt", "тнт hd"]},
    {"name": "Перец", "aliases": ["перец", "peretz", "перец tv", "перец тв"]},
    {"name": "Первый канал", "aliases": ["первый канал", "первый", "1tv", "channel one russia"]},
    {"name": "Россия 1", "aliases": ["россия 1", "россия-1", "russia 1", "россия1"]},
    {"name": "Россия 24", "aliases": ["россия 24", "россия-24", "russia 24", "россия24"]},
    {"name": "СТС", "aliases": ["стс", "ctc", "стс love"]},
    {"name": "РЕН ТВ", "aliases": ["рен тв", "рентв", "ren tv"]},
    {"name": "Пятница!", "aliases": ["пятница", "пятница!", "friday"]},
    {"name": "ТВ Центр", "aliases": ["тв центр", "твц", "tvc"]},
    {"name": "Домашний", "aliases": ["домашний", "domashniy"]},
    {"name": "Звезда", "aliases": ["звезда", "tv zvezda"]},
    {"name": "МИР", "aliases": ["мир", "мир 24", "mir"]},
    {"name": "Карусель", "aliases": ["карусель", "karusel"]},
    {"name": "2x2", "aliases": ["2x2", "2х2"]},
    {"name": "Ю", "aliases": ["ю", "ю тв", "u tv"]},
    {"name": "Суббота!", "aliases": ["суббота", "суббота!", "subbota"]},
    {"name": "Мульт", "aliases": ["мульт", "mult"]},
    {"name": "Спас", "aliases": ["спас", "spas"]},
]

XUSUSI_FUTBOL_KANALLARI = [
    {"name": "Setanta Sports", "aliases": ["setanta sports", "setanta"]},
    {"name": "Setanta Sports 1", "aliases": ["setanta sports 1", "setanta 1"]},
    {"name": "Setanta Sports 2", "aliases": ["setanta sports 2", "setanta 2"]},
    {"name": "beIN Sports 1", "aliases": ["bein sports 1", "bein sport 1", "bein 1"]},
    {"name": "beIN Sports 2", "aliases": ["bein sports 2", "bein sport 2", "bein 2"]},
    {"name": "beIN Sports 3", "aliases": ["bein sports 3", "bein sport 3", "bein 3"]},
    {"name": "beIN Sports 4", "aliases": ["bein sports 4", "bein sport 4", "bein 4"]},
    {"name": "beIN Sports Haber", "aliases": ["bein sports haber", "bein haber"]},
    {"name": "A Spor", "aliases": ["a spor", "aspor", "a sport"]},
    {"name": "TRT Spor", "aliases": ["trt spor", "trt sport"]},
    {"name": "TRT Spor Yıldız", "aliases": ["trt spor yildiz", "trt spor yıldız"]},
    {"name": "S Sport", "aliases": ["s sport", "ssport"]},
    {"name": "S Sport 2", "aliases": ["s sport 2", "ssport 2"]},
    {"name": "CBC Sport", "aliases": ["cbc sport", "cbc spor"]},
    {"name": "İdman Azərbaycan", "aliases": ["idman azerbaycan", "idman azərbaycan", "idman tv"]},
    {"name": "Sky Sports Football", "aliases": ["sky sports football", "sky football"]},
    {"name": "BT Sport / TNT Sports", "aliases": ["tnt sports", "bt sport"]},
    {"name": "DAZN", "aliases": ["dazn"]},
    {"name": "Match Football 1", "aliases": ["матч футбол 1", "match football 1"]},
    {"name": "Match Football 2", "aliases": ["матч футбол 2", "match football 2"]},
    {"name": "Match Football 3", "aliases": ["матч футбол 3", "match football 3"]},
    {"name": "Match TV", "aliases": ["матч тв", "match tv"]},
    {"name": "World Cup / FIFA TV", "aliases": ["world cup", "fifa", "champions league", "uefa"]},
]

XUSUSI_TURK_SINEMA_KANALLARI = [
    {"name": "Sinema TV", "aliases": ["sinema tv", "sinema"]},
    {"name": "Sinema TV HD", "aliases": ["sinema tv hd", "sinema hd"]},
    {"name": "Sinema TV 1", "aliases": ["sinema tv 1", "sinema 1"]},
    {"name": "Sinema TV 2", "aliases": ["sinema tv 2", "sinema 2"]},
    {"name": "Sinema Aile", "aliases": ["sinema aile", "sinema tv aile"]},
    {"name": "Sinema Aile 2", "aliases": ["sinema aile 2", "sinema tv aile 2"]},
    {"name": "Sinema Komedi", "aliases": ["sinema komedi", "sinema tv komedi"]},
    {"name": "Sinema Komedi 2", "aliases": ["sinema komedi 2", "sinema tv komedi 2"]},
    {"name": "Sinema Dram", "aliases": ["sinema dram", "sinema tv dram"]},
    {"name": "Sinema Aksiyon", "aliases": ["sinema aksiyon", "sinema tv aksiyon"]},
    {"name": "Sinema 1001", "aliases": ["sinema 1001", "sinema tv 1001"]},
    {"name": "Sinema Yerli", "aliases": ["sinema yerli", "turk sinema", "türk sinema", "yesilcam", "yeşilçam"]},
    {"name": "FilmBox", "aliases": ["filmbox", "filmbox extra", "filmbox cinema"]},
]

PRIORITET_18_SIYAHISI = [
    ("Redlight HD", "18+", ["redlight hd", "redlight"]),
    ("Private TV", "18+", ["private tv", "private hd", "private"]),
    ("Dorcel TV", "18+", ["dorcel tv", "dorcel hd", "dorcel"]),
    ("Playboy TV", "18+", ["playboy tv", "playboy"]),
    ("Hustler TV", "18+", ["blue hustler", "hustler hd", "hustler tv", "hustler"]),
    ("Brazzers TV Europe", "18+", ["brazzers tv europe", "brazzers tv", "brazzers"]),
]

FUTBOL_ACAR_SOZLERI = [
    "football", "futbol", "soccer", "setanta", "bein sports", "bein sport",
    "a spor", "aspor", "trt spor", "s sport", "ssport", "cbc sport",
    "idman", "champions league", "uefa", "fifa", "world cup", "dünya çempionatı",
    "super lig", "süper lig", "premier league", "la liga", "serie a", "bundesliga",
    "матч футбол", "match football",
]

IDMAN_ACAR_SOZLERI = [
    "sport", "sports", "spor", "idman", "cbc sport", "cbc spor",
    "a spor", "aspor", "fb tv", "gs tv", "beşiktaş", "besiktas",
    "sports tv", "tjk", "setanta", "bein sports", "матч", "match",
]

TURK_SINEMA_ACAR_SOZLERI = [
    "sinema", "sinema tv", "sinema aile", "sinema komedi", "sinema dram",
    "sinema aksiyon", "sinema yerli", "yeşilçam", "yesilcam", "türk sinema",
    "turk sinema", "filmbox", "dizi",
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

RUS_KINO_ACAR_SOZLERI = [
    "русское кино", "дом кино", "кино тв", "кинокомедия", "кино comedy",
    "киносвидание", "киносемья", "киносерия", "наше новое кино",
    "москино", "еврокино", "иллюзион", "кинопремьера", "кинохит",
    "русский роман", "русский бестселлер", "киномикс", "киноужас",
]

RUS_ACAR_SOZLERI = [
    "russia", "россия", "первый", "нтв", "тнт", "перец", "peretz",
    "стс", "рен тв", "рен", "мир", "звезда", "твц", "пятница",
    "ю", "2x2", "2х2", "суббота", "карусель", "мульт", "домашний",
    "спас", "ru ", " ру",
]

BOYUK_18_ACAR_SOZLERI = [
    "redlight", "private", "dorcel", "playboy", "hustler", "brazzers",
    "penthouse", "vivid", "hentai",
]

M3U8_IFADESI = re.compile(
    r"""https?://[^\s"'<>]+\.m3u8(?:[?&/][^\s"'<>]*)?""",
    re.I,
)
KECID_IFADESI = re.compile(r"""href=["']([^"']+)["']""", re.I)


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


def tkn_linkdirmi(unvan):
    if not isinstance(unvan, str):
        return False
    u = unvan.lower()
    return ("tkn=" in u) or ("token=" in u) or ("/tkn/" in u)


def m3u8_linkleri_cixar(metn, esas_unvan=""):
    netice = []
    gorulen = set()
    for xam in M3U8_IFADESI.findall(metn or ""):
        temiz = xam.replace("\\/", "/").replace("&amp;", "&").strip().rstrip(",;)")
        tam_unvan = urljoin(esas_unvan, temiz) if esas_unvan else temiz
        if unvan_duzgundurmu(tam_unvan) and tam_unvan not in gorulen:
            gorulen.add(tam_unvan)
            netice.append(tam_unvan)
    return netice


def metni_normallasdir(metn):
    metn = (metn or "").lower().replace("i̇", "i").replace("ı", "i")
    metn = re.sub(r"[^a-z0-9əğüşöçа-яё\s.+!]", " ", metn)
    return re.sub(r"\s+", " ", metn).strip()


def adi_formatla(xam_ad, mecburi_ad=""):
    if mecburi_ad:
        return mecburi_ad.strip()
    return (xam_ad or "Kanal").replace("\n", " ").replace("\r", " ").strip() or "Kanal"


def sexsi_kanallari_oxu():
    """custom_channels.json faylindaki elave kanallari oxuyur."""
    if not SEXSI_KANALLAR_JSON_YOLU.exists():
        return []
    try:
        data = json.loads(SEXSI_KANALLAR_JSON_YOLU.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("channels") or []
        if not isinstance(data, list):
            return []

        temiz_kanallar = []
        for item in data:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or item.get("stream_url") or item.get("link") or "").strip()
            if not unvan_duzgundurmu(url):
                continue
            temiz_kanallar.append({
                "name": adi_formatla(str(item.get("name", "Şəxsi Kanal"))),
                "group": str(item.get("group") or "Şəxsi Kanallar").replace('"', "").strip() or "Şəxsi Kanallar",
                "logo": str(item.get("logo") or "").strip(),
                "referer": str(item.get("referer") or "").strip(),
                "url": url,
                "keep_always": bool(item.get("keep_always", True)),
            })
        print(f"Sexsi kanallar (custom_channels.json): {len(temiz_kanallar)} kanal oxundu")
        return temiz_kanallar
    except Exception as xeta:
        print(f"custom_channels.json xetasi: {xeta}")
        return []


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


def sayt_m3u8_topla(sayt_unvanlari, qrup_adi, ad_on_eki):
    toplanan_kanallar = []
    baxilan = set()
    for s_unvan in sayt_unvanlari:
        if not unvan_duzgundurmu(s_unvan) or s_unvan in baxilan:
            continue
        baxilan.add(s_unvan)
        tapilan = 0
        try:
            cavab = requests.get(
                s_unvan,
                headers={"User-Agent": STANDART_BRAUZER, "Referer": s_unvan},
                timeout=6,
            )
            if cavab.status_code == 200 and cavab.text:
                html = cavab.text
                for u in m3u8_linkleri_cixar(html, s_unvan):
                    tapilan += 1
                    toplanan_kanallar.append({
                        "name": f"{ad_on_eki} {urlparse(s_unvan).netloc}",
                        "group": qrup_adi,
                        "logo": "",
                        "referer": s_unvan,
                        "url": u,
                    })
                print(f"Sayt {s_unvan} ({qrup_adi}) {tapilan} eded m3u8 link tapildi")
        except Exception as xeta:
            print(f"Sayt xetasi {s_unvan} {xeta}")
    return toplanan_kanallar


def portal_alternativ_kanallar_topla(portal_unvanlari, qrup_adi, ad_on_eki, movcud_unvanlar):
    alternativ_kanallar = []
    baxilan_sehifeler = set()
    gorulen_alt_unvanlar = set(movcud_unvanlar)

    for p_unvan in portal_unvanlari:
        if not unvan_duzgundurmu(p_unvan) or p_unvan in baxilan_sehifeler:
            continue
        baxilan_sehifeler.add(p_unvan)
        tapilan_say = 0
        try:
            cavab = requests.get(p_unvan, headers={"User-Agent": STANDART_BRAUZER, "Referer": p_unvan}, timeout=7)
            if cavab.status_code != 200 or not cavab.text:
                continue

            html = cavab.text
            sehife_linkleri = []

            for u in m3u8_linkleri_cixar(html, p_unvan):
                yer = html.find(u)
                if yer == -1:
                    yer = html.find(u.replace("&", "&amp;"))
                parca = html[max(0, yer - 250): min(len(html), yer + 250)] if yer != -1 else ""
                temiz_parca = metni_normallasdir(re.sub(r"<[^>]+>", " ", parca))
                etiket = temiz_parca[:40].strip() if temiz_parca else urlparse(p_unvan).netloc
                sehife_linkleri.append((u, p_unvan, etiket))

            esas_domen = urlparse(p_unvan).netloc
            alt_say = 0
            for kecid in KECID_IFADESI.findall(html):
                if alt_say >= 25:
                    break
                alt_unvan = urljoin(p_unvan, kecid)
                if urlparse(alt_unvan).netloc == esas_domen and alt_unvan not in baxilan_sehifeler:
                    if any(acar in alt_unvan.lower() for acar in ("tv", "live", "watch", "kanal", "az", "tr", "ru")):
                        baxilan_sehifeler.add(alt_unvan)
                        alt_say += 1
                        try:
                            alt_cavab = requests.get(alt_unvan, headers={"User-Agent": STANDART_BRAUZER, "Referer": p_unvan}, timeout=4)
                            if alt_cavab.status_code == 200 and alt_cavab.text:
                                alt_yol = urlparse(alt_unvan).path.strip("/") or urlparse(alt_unvan).netloc
                                for su in m3u8_linkleri_cixar(alt_cavab.text, alt_unvan):
                                    sehife_linkleri.append((su, alt_unvan, alt_yol[:40]))
                        except Exception:
                            pass

            for idx_l, (u, ref_u, etiket) in enumerate(sehife_linkleri, start=1):
                if u in gorulen_alt_unvanlar:
                    continue
                gorulen_alt_unvanlar.add(u)
                tapilan_say += 1
                alternativ_kanallar.append({
                    "name": f"{ad_on_eki} Alternativ {idx_l} ({etiket})",
                    "group": qrup_adi,
                    "logo": "",
                    "referer": ref_u,
                    "url": u,
                })

            print(f"Portal alternativ {p_unvan} ({qrup_adi}) {tapilan_say} eded yeni link tapildi")
        except Exception as xeta:
            print(f"Portal alternativ xetasi {p_unvan} {xeta}")

    return alternativ_kanallar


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
            tapilan_m3u8 = m3u8_linkleri_cixar(html, p_unvan)
            tapilan_say += len(tapilan_m3u8)

            for u in tapilan_m3u8:
                yer = html.find(u)
                if yer == -1:
                    yer = html.find(u.replace("&", "&amp;"))
                parca = html[max(0, yer - 350): min(len(html), yer + 350)] if yer != -1 else ""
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


def yeni_islek_link_tap(ad, referans, yoxlanmis_linkler, namized_hovuz, ciddi_ffmpeg):
    if not metni_normallasdir(ad):
        return None
    namized_sira = sorted(
        [x for x in namized_hovuz if isinstance(x, str)],
        key=lambda s: (0 if tkn_linkdirmi(s) else (1 if "?" in s else 2)),
    )
    for namized in namized_sira[:12]:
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
    link_norm = metni_normallasdir(
        str((element.get("links") or [""])[0] if isinstance(element.get("links"), list) else element.get("url", ""))
    )
    birlesik = f"{ad_norm} {qrup_norm}"

    if any(re.search(rf"(?:^|\s){re.escape(k)}(?:$|\s)", birlesik) for k in BOYUK_18_ACAR_SOZLERI):
        return "adult"
    if any(k in birlesik for k in FUTBOL_ACAR_SOZLERI):
        return "futbol"
    if any(k in birlesik for k in IDMAN_ACAR_SOZLERI):
        return "sport"
    if any(k in birlesik for k in TURK_SINEMA_ACAR_SOZLERI):
        return "turk_sinema"
    if any(k in birlesik for k in RUS_KINO_ACAR_SOZLERI) or (
        any(k in birlesik for k in KINO_ACAR_SOZLERI)
        and (
            any(rk in birlesik for rk in RUS_ACAR_SOZLERI)
            or re.search(r"[а-яё]", str(element.get("name", "")).lower())
            or "ru.m3u" in link_norm
        )
    ):
        return "rus_kino"
    if any(k in birlesik for k in KINO_ACAR_SOZLERI):
        return "kino"
    if (
        any(k in birlesik for k in ELAVE_TURK_ACAR_SOZLERI)
        or "tr.m3u" in link_norm
        or "türkiyə" in qrup_norm
        or "turkiye" in qrup_norm
        or "turkey" in qrup_norm
    ):
        return "extra_tr"
    if (
        any(k in birlesik for k in RUS_ACAR_SOZLERI)
        or re.search(r"[а-яё]", str(element.get("name", "")).lower())
        or "ru.m3u" in link_norm
        or "russia" in qrup_norm
    ):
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

    sexsi_kanallar = sexsi_kanallari_oxu()

    pleylist_basligi = str(konfiq.get("Playlist_title") or STANDART_BASLIQ).strip() or STANDART_BASLIQ
    cixis_adi = str(konfiq.get("output_file") or "playlist.m3u").strip() or "playlist.m3u"
    cixis_yolu = ESAS_QOVLUK / cixis_adi

    esas_kanallar = [c for c in (konfiq.get("channels") or []) if isinstance(c, dict)]
    xarici_menbeler = [u for u in (konfiq.get("external_m3u_sources") or konfiq.get("sources") or []) if isinstance(u, str)]
    portallar = [u for u in (konfiq.get("portals") or STANDART_PORTALLAR) if isinstance(u, str)]
    az_saytlari = [u for u in (konfiq.get("az_portals") or AZ_PORTALLAR) if isinstance(u, str)]
    turk_saytlari = [u for u in (konfiq.get("turk_portals") or TURK_PORTALLAR) if isinstance(u, str)]
    rus_saytlari = [u for u in (konfiq.get("rus_portals") or RUS_PORTALLAR) if isinstance(u, str)]

    butun_xarici = list(esas_kanallar)
    if xarici_menbeler:
        butun_xarici.extend(xarici_m3u_cek(xarici_menbeler))

    butun_az_portallar = list(dict.fromkeys(portallar + az_saytlari))
    az_esas_adlar = [c["name"] for c in XUSUSI_SIRALANMIS_KANALLAR if c.get("group") == "Azərbaycan"]
    portal_uygun, portal_elave = portal_yayimlarini_topla(butun_az_portallar, az_esas_adlar)

    turk_sayt_kanallari = sayt_m3u8_topla(turk_saytlari, "Türkiyə", "TR Sayt")
    rus_sayt_kanallari = sayt_m3u8_topla(rus_saytlari, "Rus", "RU Sayt")
    butun_xarici.extend(turk_sayt_kanallari)
    butun_xarici.extend(rus_sayt_kanallari)

    movcud_unvanlar = set()
    for k in XUSUSI_SIRALANMIS_KANALLAR + butun_xarici + sexsi_kanallar:
        if isinstance(k.get("url"), str) and k.get("url").strip():
            movcud_unvanlar.add(k.get("url").strip())
        if isinstance(k.get("links"), list):
            for lk in k.get("links"):
                if isinstance(lk, str) and lk.strip():
                    movcud_unvanlar.add(lk.strip())

    az_alternativler = portal_alternativ_kanallar_topla(butun_az_portallar, ELAVE_AZ_QRUPU, "AZ", movcud_unvanlar)
    movcud_unvanlar.update(x["url"] for x in az_alternativler)
    tr_alternativler = portal_alternativ_kanallar_topla(turk_saytlari, "Türkiyə", "TR", movcud_unvanlar)
    movcud_unvanlar.update(x["url"] for x in tr_alternativler)
    ru_alternativler = portal_alternativ_kanallar_topla(rus_saytlari, "Rus", "RU", movcud_unvanlar)

    butun_xarici.extend(az_alternativler)
    butun_xarici.extend(tr_alternativler)
    butun_xarici.extend(ru_alternativler)

    ada_gore_namizedler = {}
    for xarici_kanal in butun_xarici:
        acar = metni_normallasdir(str(xarici_kanal.get("name", "")))
        linkler = (
            xarici_kanal.get("links")
            if isinstance(xarici_kanal.get("links"), list)
            else ([xarici_kanal.get("url")] if xarici_kanal.get("url") else [])
        )
        if acar:
            for l in linkler:
                if isinstance(l, str) and unvan_duzgundurmu(l):
                    ada_gore_namizedler.setdefault(acar, []).append(l.strip())

    prioritet_isler = [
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

    for r_idx, rus_obyekt in enumerate(XUSUSI_RUS_KANALLARI):
        rus_ad = rus_obyekt["name"]
        rus_leqebler = rus_obyekt.get("aliases", [])
        toplanan_rus_linkler = []
        for idx, element in enumerate(butun_xarici):
            if idx in istifade_olunan_indeksler:
                continue
            if prioritet_slot_uygundurmu(element, rus_ad, rus_leqebler):
                linkler = (
                    element.get("links")
                    if isinstance(element.get("links"), list)
                    else ([element.get("url")] if element.get("url") else [])
                )
                for l in linkler:
                    if isinstance(l, str) and unvan_duzgundurmu(l) and l.strip() not in toplanan_rus_linkler:
                        toplanan_rus_linkler.append(l.strip())
                istifade_olunan_indeksler.add(idx)

        if toplanan_rus_linkler:
            prioritet_isler.append((
                {"name": rus_ad, "links": toplanan_rus_linkler},
                rus_ad,
                "Rus",
                "",
                f"ru_priority:{r_idx:05d}",
                False,
            ))

    for f_idx, fb_obyekt in enumerate(XUSUSI_FUTBOL_KANALLARI):
        fb_ad = fb_obyekt["name"]
        fb_leqebler = fb_obyekt.get("aliases", [])
        toplanan_fb_linkler = []
        for idx, element in enumerate(butun_xarici):
            if idx in istifade_olunan_indeksler:
                continue
            if prioritet_slot_uygundurmu(element, fb_ad, fb_leqebler):
                linkler = (
                    element.get("links")
                    if isinstance(element.get("links"), list)
                    else ([element.get("url")] if element.get("url") else [])
                )
                for l in linkler:
                    if isinstance(l, str) and unvan_duzgundurmu(l) and l.strip() not in toplanan_fb_linkler:
                        toplanan_fb_linkler.append(l.strip())
                istifade_olunan_indeksler.add(idx)

        if toplanan_fb_linkler:
            prioritet_isler.append((
                {"name": fb_ad, "links": toplanan_fb_linkler},
                fb_ad,
                FUTBOL_QRUPU,
                "",
                f"futbol_priority:{f_idx:05d}",
                False,
            ))

    for ts_idx, ts_obyekt in enumerate(XUSUSI_TURK_SINEMA_KANALLARI):
        ts_ad = ts_obyekt["name"]
        ts_leqebler = ts_obyekt.get("aliases", [])
        toplanan_ts_linkler = []
        for idx, element in enumerate(butun_xarici):
            if idx in istifade_olunan_indeksler:
                continue
            if prioritet_slot_uygundurmu(element, ts_ad, ts_leqebler):
                linkler = (
                    element.get("links")
                    if isinstance(element.get("links"), list)
                    else ([element.get("url")] if element.get("url") else [])
                )
                for l in linkler:
                    if isinstance(l, str) and unvan_duzgundurmu(l) and l.strip() not in toplanan_ts_linkler:
                        toplanan_ts_linkler.append(l.strip())
                istifade_olunan_indeksler.add(idx)

        if toplanan_ts_linkler:
            prioritet_isler.append((
                {"name": ts_ad, "links": toplanan_ts_linkler},
                ts_ad,
                TURK_SINEMA_QRUPU,
                "",
                f"turk_sinema_priority:{ts_idx:05d}",
                False,
            ))

    futbol_xam = []
    turk_sinema_xam = []
    rus_kino_xam = []
    idman_xam = []
    elave_turk_xam = []
    rus_xam = []
    kino_xam = []
    elave_az_xam = list(portal_elave)
    xarici_xam = []
    boyuk_18_xam = []

    for idx, element in enumerate(butun_xarici):
        if idx in istifade_olunan_indeksler:
            continue
        qrup_novu = ikinci_dereceli_qrup_sec(element)
        if qrup_novu == "futbol":
            futbol_xam.append(element)
        elif qrup_novu == "turk_sinema":
            turk_sinema_xam.append(element)
        elif qrup_novu == "rus_kino":
            rus_kino_xam.append(element)
        elif qrup_novu == "sport":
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
    for sira, element in enumerate(sorted(turk_sinema_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", TURK_SINEMA_QRUPU, "", f"turk_sinema:{sira:05d}", False))
    for sira, element in enumerate(sorted(rus_kino_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", RUS_KINO_QRUPU, "", f"rus_kino:{sira:05d}", False))
    for sira, element in enumerate(sorted(futbol_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", FUTBOL_QRUPU, "", f"futbol:{sira:05d}", False))
    for sira, element in enumerate(sorted(rus_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", "Rus", "", f"ru:{sira:05d}", False))
    for sira, element in enumerate(sorted(idman_xam, key=ada_gore_sirala)):
        ikinci_dereceli_isler.append((element, "", "İdman", "", f"sport:{sira:05d}", False))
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
        if s_acari.startswith("custom:") and m_qrup == "Azərbaycan":
            linkler = (
                element.get("links")
                if isinstance(element.get("links"), list)
                else ([element.get("url")] if element.get("url") else [])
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

    print(f"Birbasa elave olunan Azerbaycan kanallari {len(birbasa_az_kanallari)}")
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
    elave_kanal_sayi = 0

    for netice in yoxlanmis_neticeler:
        sira_acari = netice["_order_key"]
        prioritetdir = sira_acari.startswith((
            "custom:",
            "adult_priority:",
            "ru_priority:",
            "futbol_priority:",
            "turk_sinema_priority:",
        ))
        if prioritetdir:
            if sira_acari in gorulen_prioritet_slotlar or netice["url"] in gorulen_unvanlar:
                continue
            gorulen_prioritet_slotlar.add(sira_acari)
            gorulen_unvanlar.add(netice["url"])
            unikal_islek.append(netice)
        else:
            if netice["url"] in gorulen_unvanlar:
                continue
            if elave_kanal_sayi >= MAKSIMUM_ELAVE_KANAL:
                continue
            gorulen_unvanlar.add(netice["url"])
            elave_kanal_sayi += 1
            unikal_islek.append(netice)

    # Sexsi kanallari (custom_channels.json) avtomatik yenilemede silinmemesi ucun birlesdir
    qorunan_sexsi_kanallar = []
    for s_idx, sk in enumerate(sexsi_kanallar):
        if sk["url"] in gorulen_unvanlar:
            continue
        if sk.get("keep_always", True) or suretli_canli_yoxla(sk["url"], sk["referer"]):
            gorulen_unvanlar.add(sk["url"])
            qorunan_sexsi_kanallar.append({
                "name": sk["name"],
                "group": sk["group"],
                "logo": sk["logo"],
                "referer": sk["referer"],
                "url": sk["url"],
                "found_new_url": "",
                "is_showing": True,
                "_order_key": f"sexsi:{s_idx:05d}",
            })

    if qorunan_sexsi_kanallar:
        unikal_islek = qorunan_sexsi_kanallar + unikal_islek

    # Evvelki Hustler TV girislerini temizle ve 513-cu siraya (512-ci indekse) yerlesdir
    unikal_islek = [
        k for k in unikal_islek
        if metni_normallasdir(str(k.get("name", ""))) != "hustler tv"
    ]

    while len(unikal_islek) < 512:
        unikal_islek.append({
            "name": f"Kanal {len(unikal_islek) + 1}",
            "group": "Əlavə",
            "logo": "",
            "referer": "",
            "url": "http://127.0.0.1:8080/empty.m3u8",
            "found_new_url": "",
            "is_showing": False,
            "_order_key": f"pad:{len(unikal_islek) + 1:05d}",
        })

    hustler_item = {
        "name": "Hustler TV",
        "group": "18+",
        "logo": "",
        "referer": "",
        "url": "http://5.57.74.130:8000/play/a0df/index.m3u8",
        "found_new_url": "",
        "is_showing": True,
        "_order_key": "slot:00513",
    }
    unikal_islek.insert(512, hustler_item)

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
