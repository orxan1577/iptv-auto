import subprocess
from fastapi.responses import RedirectResponse

LOCAL_ORXANTV_PATH = BASE_DIR / "orxantv_source.json"


class SetOrxanTvRequest(BaseModel):
    url: str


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
