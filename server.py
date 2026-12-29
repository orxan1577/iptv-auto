import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import time
from pathlib import Path
from typing import Literal

import requests
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
LOCAL_PLAYLIST_PATH = BASE_DIR / "playlist.m3u"
LOCAL_CLIENTS_PATH = BASE_DIR / "clients.json"
LOCAL_ORXANTV_PATH = BASE_DIR / "orxantv_source.json"
LOCAL_PANEL_PATH = BASE_DIR / "musteri_panel.html"

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "Orxan1577")
BASE_URL = os.environ.get("BASE_URL", "").rstrip("/")

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
GITHUB_REPO = os.environ.get("GITHUB_REPO", "orxan1577/iptv-auto").strip()
GITHUB_BRANCH = os.environ.get("GITHUB_BRANCH", "main").strip()

DURATIONS_SECONDS = {
    "1h": 1 * 3600,
    "3h": 3 * 3600,
    "12h": 12 * 3600,
    "6m": 180 * 24 * 3600,
    "12m": 365 * 24 * 3600,
}

app = FastAPI(title="ORXAN USTA IPTV Client Manager")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class CreateClientRequest(BaseModel):
    name: str
    duration: Literal["1h", "3h", "12h", "6m", "12m"]
    max_devices: int = 1


class ExtendClientRequest(BaseModel):
    duration: Literal["1h", "3h", "12h", "6m", "12m"]


class UpdateDevicesLimitRequest(BaseModel):
    max_devices: int


class UpdateClientChannelsRequest(BaseModel):
    channels: list[str]


class SetOrxanTvRequest(BaseModel):
    url: str


def github_headers() -> dict:
    h = {"Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        h["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return h


def github_get_file(path_in_repo: str) -> tuple[str | None, str | None]:
    if not GITHUB_REPO:
        return None, None
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path_in_repo}"
    try:
        r = requests.get(url, headers=github_headers(), params={"ref": GITHUB_BRANCH}, timeout=10)
        if r.status_code == 200:
            body = r.json()
            sha = body.get("sha")
            b64 = body.get("content", "")
            text = base64.b64decode(b64).decode("utf-8") if b64 else ""
            return text, sha
    except Exception:
        pass
    return None, None


def github_put_file(path_in_repo: str, content: str, message: str) -> None:
    if not (GITHUB_TOKEN and GITHUB_REPO):
        return
    _, sha = github_get_file(path_in_repo)
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path_in_repo}"
    payload = {
        "message": message,
        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        "branch": GITHUB_BRANCH,
    }
    if sha:
        payload["sha"] = sha
    try:
        requests.put(url, headers=github_headers(), json=payload, timeout=10)
    except Exception:
        pass


def load_clients() -> dict:
    gh_text, _ = github_get_file("clients.json")
    if gh_text is not None:
        try:
            LOCAL_CLIENTS_PATH.write_text(gh_text, encoding="utf-8")
            parsed = json.loads(gh_text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    if LOCAL_CLIENTS_PATH.exists():
        try:
            data = json.loads(LOCAL_CLIENTS_PATH.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {}


def save_clients(data: dict) -> None:
    serialized = json.dumps(data, ensure_ascii=False, indent=2)
    LOCAL_CLIENTS_PATH.write_text(serialized, encoding="utf-8")
    github_put_file("clients.json", serialized, "Update clients.json from admin panel")


def load_playlist_text() -> str:
    gh_text, _ = github_get_file("playlist.m3u")
    if gh_text and gh_text.strip():
        return gh_text
    if LOCAL_PLAYLIST_PATH.exists():
        return LOCAL_PLAYLIST_PATH.read_text(encoding="utf-8")
    return ""


def parse_m3u_channels(raw_m3u: str) -> tuple[str, list[dict]]:
    """
    M3U mətnini (header, channels) olaraq ayırır.
    Hər kanal: { id, name, group, extinf, url, extra_lines }
    id yalnız kanalın adına görə yaradılır ki, .m3u8 linki dəyişəndə müştəridən silinməsin.
    """
    lines = raw_m3u.splitlines()
    header = '#EXTM3U xtv-name="ORXAN USTA 0508932436"'
    channels: list[dict] = []

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("#EXTM3U"):
            header = line
            i += 1
            continue
        if line.startswith("#EXTINF"):
            extinf = line
            extra_lines = []
            i += 1
            url = ""
            while i < len(lines):
                cur = lines[i].strip()
                if not cur:
                    i += 1
                    continue
                if cur.startswith("#EXTINF"):
                    break
                if cur.startswith("#"):
                    extra_lines.append(cur)
                    i += 1
                    continue
                url = cur
                i += 1
                break
            if url:
                name = extinf.split(",", 1)[1].strip() if "," in extinf else url
                m_grp = re.search(r'group-title="([^"]*)"', extinf)
                group = m_grp.group(1).strip() if m_grp else ""
                norm_name = re.sub(r"\s+", " ", name.strip().lower())
                ch_id = hashlib.md5(norm_name.encode("utf-8")).hexdigest()[:12]
                channels.append({
                    "id": ch_id,
                    "name": name,
                    "group": group,
                    "extinf": extinf,
                    "extra_lines": extra_lines,
                    "url": url,
                })
            continue
        i += 1

    return header, channels


def build_filtered_m3u(raw_m3u: str, selected_ids: list[str]) -> str:
    """Seçilmiş kanal ID-lərinə və onların sırasına görə yeni M3U qurur."""
    header, channels = parse_m3u_channels(raw_m3u)
    ch_map = {c["id"]: c for c in channels}

    out_lines = [header]
    for ch_id in selected_ids:
        ch = ch_map.get(ch_id)
        if not ch:
            continue
        out_lines.append(ch["extinf"])
        out_lines.extend(ch["extra_lines"])
        out_lines.append(ch["url"])

    return "\n".join(out_lines) + "\n"


def load_orxantv_url() -> str:
    gh_text, _ = github_get_file("orxantv_source.json")
    if gh_text:
        try:
            data = json.loads(gh_text)
            if isinstance(data, dict) and data.get("url"):
                return str(data["url"]).strip()
        except Exception:
            pass
    if LOCAL_ORXANTV_PATH.exists():
        try:
            data = json.loads(LOCAL_ORXANTV_PATH.read_text(encoding="utf-8"))
            return str(data.get("url", "")).strip()
        except Exception:
            pass
    return ""


def save_orxantv_url(url: str) -> None:
    serialized = json.dumps({"url": url.strip(), "updated_at": int(time.time())}, ensure_ascii=False, indent=2)
    LOCAL_ORXANTV_PATH.write_text(serialized, encoding="utf-8")
    github_put_file("orxantv_source.json", serialized, "Update ORXAN TV live source URL")


def resolve_live_url(source_url: str) -> str:
    """Birbaşa .m3u8 deyilsə, yt-dlp ilə real canlı yayım linkini çıxarır."""
    if not source_url:
        return ""
    if ".m3u8" in source_url.lower():
        return source_url
    try:
        cmd = ["yt-dlp", "-g", "-f", "best[ext=mp4]/best", source_url]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().splitlines()[0]
    except Exception:
        pass
    return source_url


def require_admin(x_admin_password: str | None) -> None:
    if not x_admin_password or x_admin_password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Admin parolu yanlışdır")


def get_client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def m3u_notice(title: str, tag: str) -> PlainTextResponse:
    content = (
        '#EXTM3U xtv-name="ORXAN USTA 0508932436"\n'
        f'#EXTINF:-1 group-title="Bildiriş",{title}\n'
        f"http://127.0.0.1:8080/{tag}.m3u8\n"
    )
    return PlainTextResponse(content=content, media_type="audio/x-mpegurl; charset=utf-8")


@app.get("/", response_class=HTMLResponse)
@app.get("/panel", response_class=HTMLResponse)
def open_panel():
    if LOCAL_PANEL_PATH.exists():
        return LOCAL_PANEL_PATH.read_text(encoding="utf-8")
    return "<h3>musteri_panel.html tapılmadı</h3>"


@app.post("/api/orxantv/set")
def set_orxantv_source(req: SetOrxanTvRequest, x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    clean_url = req.url.strip()
    if not clean_url.startswith("http"):
        raise HTTPException(status_code=400, detail="Düzgün canlı yayım linki yazın")
    save_orxantv_url(clean_url)
    return {"ok": True, "url": clean_url}


@app.get("/api/orxantv")
def get_orxantv_source():
    url = load_orxantv_url()
    return {"source_url": url}


@app.get("/orxantv")
def open_orxantv_redirect():
    source_url = load_orxantv_url()
    if not source_url:
        raise HTTPException(status_code=404, detail="ORXAN TV üçün canlı yayım linki təyin edilməyib")
    real_url = resolve_live_url(source_url)
    return RedirectResponse(url=real_url, status_code=302)


@app.get("/api/channels")
def list_all_channels(x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    raw_m3u = load_playlist_text()
    if not raw_m3u.strip():
        return {"channels": []}
    _, channels = parse_m3u_channels(raw_m3u)
    return {
        "channels": [
            {"id": c["id"], "name": c["name"], "group": c["group"]}
            for c in channels
        ]
    }


@app.get("/api/clients")
def list_clients(x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    clients = load_clients()
    now = int(time.time())
    items = []
    for token, c in clients.items():
        expires_at = int(c.get("expires_at", 0))
        blocked = bool(c.get("blocked", False))
        remaining = max(0, expires_at - now)
        if blocked:
            status = "blocked"
        elif remaining <= 0:
            status = "expired"
        else:
            status = "active"
        devices = c.get("devices") if isinstance(c.get("devices"), list) else []
        max_devices = int(c.get("max_devices", 1))
        ch_list = c.get("channels") if isinstance(c.get("channels"), list) else []
        items.append({
            "token": token,
            "name": c.get("name", ""),
            "duration": c.get("duration", ""),
            "created_at": c.get("created_at", 0),
            "expires_at": expires_at,
            "remaining_seconds": remaining,
            "blocked": blocked,
            "status": status,
            "max_devices": max_devices,
            "active_devices": len(devices),
            "channels": ch_list,
            "channel_count": len(ch_list),
            "path": f"/m3u/{token}.m3u",
        })
    items.sort(key=lambda x: x["created_at"], reverse=True)
    return {"clients": items, "base_url": BASE_URL}


@app.post("/api/clients")
def create_client(req: CreateClientRequest, x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    clean_name = req.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="İstifadəçinin adını yazın")

    now = int(time.time())
    token = secrets.token_urlsafe(8).replace("-", "").replace("_", "")[:10]
    expires_at = now + DURATIONS_SECONDS[req.duration]
    max_dev = req.max_devices if req.max_devices in (0, 1, 2, 3) else 1

    clients = load_clients()
    clients[token] = {
        "name": clean_name,
        "duration": req.duration,
        "created_at": now,
        "expires_at": expires_at,
        "blocked": False,
        "max_devices": max_dev,
        "devices": [],
        "channels": [],
    }
    save_clients(clients)

    return {
        "token": token,
        "name": clean_name,
        "expires_at": expires_at,
        "blocked": False,
        "max_devices": max_dev,
        "channels": [],
        "path": f"/m3u/{token}.m3u",
    }


@app.get("/api/clients/{token}/channels")
def get_client_channels(token: str, x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    clients = load_clients()
    if token not in clients:
        raise HTTPException(status_code=404, detail="Müştəri tapılmadı")
    ch_list = clients[token].get("channels")
    return {"channels": ch_list if isinstance(ch_list, list) else []}


@app.put("/api/clients/{token}/channels")
def update_client_channels(token: str, req: UpdateClientChannelsRequest, x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    clients = load_clients()
    if token not in clients:
        raise HTTPException(status_code=404, detail="Müştəri tapılmadı")
    seen = set()
    cleaned = []
    for ch_id in req.channels:
        cid = str(ch_id).strip()
        if cid and cid not in seen:
            seen.add(cid)
            cleaned.append(cid)
    clients[token]["channels"] = cleaned
    save_clients(clients)
    return {"token": token, "channels": cleaned, "channel_count": len(cleaned)}


@app.post("/api/clients/{token}/device-limit")
def update_device_limit(token: str, req: UpdateDevicesLimitRequest, x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    clients = load_clients()
    if token not in clients:
        raise HTTPException(status_code=404, detail="Müştəri tapılmadı")
    max_dev = req.max_devices if req.max_devices in (0, 1, 2, 3) else 1
    clients[token]["max_devices"] = max_dev
    save_clients(clients)
    return {"token": token, "max_devices": max_dev}


@app.post("/api/clients/{token}/reset-devices")
def reset_devices(token: str, x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    clients = load_clients()
    if token not in clients:
        raise HTTPException(status_code=404, detail="Müştəri tapılmadı")
    clients[token]["devices"] = []
    save_clients(clients)
    return {"token": token, "active_devices": 0}


@app.post("/api/clients/{token}/toggle-block")
def toggle_block(token: str, x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    clients = load_clients()
    if token not in clients:
        raise HTTPException(status_code=404, detail="Müştəri tapılmadı")
    clients[token]["blocked"] = not bool(clients[token].get("blocked", False))
    save_clients(clients)
    return {"token": token, "blocked": clients[token]["blocked"]}


@app.post("/api/clients/{token}/extend")
def extend_client(token: str, req: ExtendClientRequest, x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    clients = load_clients()
    if token not in clients:
        raise HTTPException(status_code=404, detail="Müştəri tapılmadı")
    now = int(time.time())
    current_exp = int(clients[token].get("expires_at", now))
    base_time = current_exp if current_exp > now else now
    clients[token]["expires_at"] = base_time + DURATIONS_SECONDS[req.duration]
    clients[token]["duration"] = req.duration
    save_clients(clients)
    return {"token": token, "expires_at": clients[token]["expires_at"]}


@app.delete("/api/clients/{token}")
def delete_client(token: str, x_admin_password: str | None = Header(default=None)):
    require_admin(x_admin_password)
    clients = load_clients()
    if token not in clients:
        raise HTTPException(status_code=404, detail="Müştəri tapılmadı")
    del clients[token]
    save_clients(clients)
    return {"deleted": token}


@app.get("/m3u/{token}.m3u")
def get_client_playlist(token: str, request: Request):
    clients = load_clients()
    client = clients.get(token)

    if not client or bool(client.get("blocked", False)):
        return m3u_notice("Bloklanıb", "blocked")

    now = int(time.time())
    expires_at = int(client.get("expires_at", 0))
    if now >= expires_at:
        return m3u_notice(
            "İstifadə müddəti bitib, aktivləşdirmək üçün 0508932436 Orxan usta ilə əlaqə saxlayın",
            "expired",
        )

    # Ağıllı Cihaz Limiti Yoxlaması
    max_devices = int(client.get("max_devices", 1))
    if max_devices > 0:
        ip = get_client_ip(request)
        ua = (request.headers.get("user-agent") or "unknown").strip()[:200]
        devices = client.get("devices") if isinstance(client.get("devices"), list) else []

        matched_exact = False
        for d in devices:
            if d.get("ip") == ip and d.get("ua") == ua:
                d["last_seen"] = now
                matched_exact = True
                break

        if not matched_exact:
            if len(devices) < max_devices:
                devices.append({"ip": ip, "ua": ua, "last_seen": now})
                client["devices"] = devices
                save_clients(clients)
            else:
                reclaimed = False
                for d in devices:
                    if d.get("ua") == ua and (now - int(d.get("last_seen", 0))) >= 60:
                        d["ip"] = ip
                        d["last_seen"] = now
                        reclaimed = True
                        break

                if reclaimed:
                    client["devices"] = devices
                    save_clients(clients)
                else:
                    return m3u_notice(
                        f"Cihaz limiti dolub (Maksimum {max_devices} cihaz). Əlavə cihaz üçün 0508932436 Orxan usta ilə əlaqə saxlayın",
                        "device_limit",
                    )

    raw_m3u = load_playlist_text()
    if not raw_m3u.strip():
        return m3u_notice("Bloklanıb", "no_playlist")

    selected_channels = client.get("channels")
    if isinstance(selected_channels, list) and len(selected_channels) > 0:
        filtered_m3u = build_filtered_m3u(raw_m3u, selected_channels)
        return PlainTextResponse(content=filtered_m3u, media_type="audio/x-mpegurl; charset=utf-8")

    return PlainTextResponse(content=raw_m3u, media_type="audio/x-mpegurl; charset=utf-8")
