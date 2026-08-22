import os
from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, mtg_manager, auth

app = FastAPI(title="MTProto Sponsor Panel")

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
def on_startup():
    db.init_db()
    admin_secret = db.get_or_create_admin_secret()
    print("=" * 60)
    print("PANEL ADMIN SECRET (use this to log in to the panel):")
    print(admin_secret)
    print("=" * 60)

    # Auto-start any proxies marked autostart=1 (e.g. after a redeploy/restart)
    for p in db.list_proxies():
        if p["autostart"]:
            mtg_manager.start(p["id"], p["port"], p["secret_hex"], p["ad_tag"])


@app.get("/")
def serve_index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


# ---------- Auth ----------

class LoginBody(BaseModel):
    secret: str


@app.post("/api/login")
def login(body: LoginBody):
    if not auth.check_admin_secret(body.secret):
        raise HTTPException(status_code=401, detail="سکرت اشتباه است")
    return {"token": auth.issue_token()}


# ---------- Proxies ----------

class ProxyCreate(BaseModel):
    name: str
    port: int
    domain: str = "www.google.com"
    ad_tag: str | None = None
    sponsor_name: str | None = None
    public_host: str | None = None
    public_port: int | None = None


def _serialize(p: dict) -> dict:
    out = dict(p)
    out["status"] = mtg_manager.status(p["id"])
    if p.get("public_host") and p.get("public_port"):
        out["links"] = mtg_manager.build_links(
            p["public_host"], p["public_port"], p["secret_hex"]
        )
    else:
        out["links"] = None
    return out


@app.get("/api/proxies")
def api_list_proxies(_: bool = Depends(auth.require_auth)):
    return [_serialize(p) for p in db.list_proxies()]


@app.post("/api/proxies")
def api_create_proxy(body: ProxyCreate, _: bool = Depends(auth.require_auth)):
    existing_ports = {p["port"] for p in db.list_proxies()}
    if body.port in existing_ports:
        raise HTTPException(status_code=400, detail="این پورت قبلا استفاده شده")

    secret_hex = mtg_manager.generate_fake_tls_secret(body.domain)
    proxy_id = db.create_proxy(
        name=body.name,
        port=body.port,
        domain=body.domain,
        secret_hex=secret_hex,
        ad_tag=body.ad_tag,
        sponsor_name=body.sponsor_name,
    )
    if body.public_host and body.public_port:
        db.set_public_endpoint(proxy_id, body.public_host, body.public_port)

    mtg_manager.start(proxy_id, body.port, secret_hex, body.ad_tag)
    return _serialize(db.get_proxy(proxy_id))


class PublicEndpointBody(BaseModel):
    public_host: str
    public_port: int


@app.patch("/api/proxies/{proxy_id}/endpoint")
def api_set_endpoint(proxy_id: int, body: PublicEndpointBody, _: bool = Depends(auth.require_auth)):
    if not db.get_proxy(proxy_id):
        raise HTTPException(status_code=404, detail="پیدا نشد")
    db.set_public_endpoint(proxy_id, body.public_host, body.public_port)
    return _serialize(db.get_proxy(proxy_id))


@app.post("/api/proxies/{proxy_id}/start")
def api_start_proxy(proxy_id: int, _: bool = Depends(auth.require_auth)):
    p = db.get_proxy(proxy_id)
    if not p:
        raise HTTPException(status_code=404, detail="پیدا نشد")
    mtg_manager.start(p["id"], p["port"], p["secret_hex"], p["ad_tag"])
    db.set_autostart(proxy_id, True)
    return _serialize(db.get_proxy(proxy_id))


@app.post("/api/proxies/{proxy_id}/stop")
def api_stop_proxy(proxy_id: int, _: bool = Depends(auth.require_auth)):
    p = db.get_proxy(proxy_id)
    if not p:
        raise HTTPException(status_code=404, detail="پیدا نشد")
    mtg_manager.stop(proxy_id)
    db.set_autostart(proxy_id, False)
    return _serialize(db.get_proxy(proxy_id))


@app.delete("/api/proxies/{proxy_id}")
def api_delete_proxy(proxy_id: int, _: bool = Depends(auth.require_auth)):
    if not db.get_proxy(proxy_id):
        raise HTTPException(status_code=404, detail="پیدا نشد")
    mtg_manager.stop(proxy_id)
    db.delete_proxy(proxy_id)
    return {"ok": True}
