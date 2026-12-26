import hashlib
import hmac
import io
import re
import secrets
import time
import uuid
from collections import defaultdict
from urllib.parse import urlparse

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from PIL import Image

from . import ai, config, pages
from .maps import normalize_maps, resolve as resolve_maps
from .db import db, init_db, new_slug
from .pdfgen import build_print_pdf

app = FastAPI(title="QR Review", docs_url=None, redoc_url=None, openapi_url=None)
init_db()

COOKIE = "qr_admin"
SESSION_SECONDS = 30 * 24 * 3600
CATS = ("restaurant", "cafe", "barber", "shop")
MAX_LOGO_BYTES = 3 * 1024 * 1024
_fails = defaultdict(list)  # # ip -> failed login timestamps


# ---- security
@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    if request.url.path.startswith(("/admin", "/demo")):
        resp.headers["Cache-Control"] = "no-store"
    return resp


def _sign(payload: str) -> str:
    return hmac.new(config.SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()


def _make_token() -> str:
    exp = str(int(time.time()) + SESSION_SECONDS)
    return f"{exp}.{_sign(exp)}"


def _valid_token(tok: str) -> bool:
    try:
        exp, sig = tok.split(".", 1)
        return int(exp) > time.time() and hmac.compare_digest(sig, _sign(exp))
    except Exception:
        return False


def is_admin(request: Request) -> bool:
    return _valid_token(request.cookies.get(COOKIE, ""))


def require_admin(request: Request):
    if not is_admin(request):
        raise HTTPException(status_code=303, headers={"Location": "/admin"})


def same_origin(request: Request):
    """Extra CSRF guard on top of SameSite=Lax: reject POSTs from another origin."""
    origin = request.headers.get("origin")
    if origin and origin != "null":
        allowed = {request.headers.get("host", ""), urlparse(config.BASE_URL).netloc}
        if urlparse(origin).netloc not in allowed:
            raise HTTPException(status_code=403, detail="origin mismatch")


# ---- helpers
def _back(msg=""):
    from urllib.parse import quote
    return RedirectResponse("/admin" + (f"?msg={quote(msg)}" if msg else ""), status_code=303)


def finalize_url(raw, current=""):
    """Validate the URL and convert it to the direct write-review link. Returns (url, warning)."""
    if current and raw.strip() == current:
        return current, ""
    url, ok = resolve_maps(raw)
    warn = "" if ok else " تنبيه: معرفتش أطلّع Place ID من الرابط، فاتحفظ زي ما هو وهيفتح صفحة المحل مش نافذة التقييم. جرّب رابط المشاركة من جوجل ماب أو الصق Place ID."
    return url, warn


def clean_name(raw: str) -> str:
    n = re.sub(r"\s+", " ", (raw or "")).strip()
    if not (2 <= len(n) <= 80):
        raise ValueError("اسم المحل لازم يكون من حرفين لـ 80 حرف.")
    return n


def save_logo(up: UploadFile | None) -> str:
    """Re-encode an upload as a small PNG under a random name. Returns '' when no file is sent."""
    if not up or not up.filename:
        return ""
    raw = up.file.read(MAX_LOGO_BYTES + 1)
    if not raw:
        return ""
    if len(raw) > MAX_LOGO_BYTES:
        raise ValueError("اللوجو أكبر من 3 ميجا.")
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
        img = img.convert("RGBA")
    except Exception:
        raise ValueError("ملف اللوجو مش صورة صالحة.")
    img.thumbnail((600, 600))
    fname = uuid.uuid4().hex + ".png"
    img.save(config.LOGO_DIR / fname, "PNG")
    return fname


def drop_logo(fname: str):
    if fname and re.fullmatch(r"[0-9a-f]{32}\.png", fname):
        (config.LOGO_DIR / fname).unlink(missing_ok=True)


def reviews_by_lang(conn, shop_id):
    out = {}
    for r in conn.execute("SELECT lang, text FROM reviews WHERE shop_id=? ORDER BY id", (shop_id,)):
        out.setdefault(r["lang"], []).append(r["text"])
    return out


def logo_url(shop):
    return f"/logo/{shop['slug']}?v={shop['logo'][:8]}" if shop["logo"] else None


# ---- customer pages
@app.get("/", include_in_schema=False)
def root():
    return Response(status_code=204)


@app.get("/v/{slug}", response_class=HTMLResponse)
def customer(slug: str):
    with db() as c:
        shop = c.execute("SELECT * FROM shops WHERE slug=?", (slug,)).fetchone()
        if not shop:
            return HTMLResponse(pages.message_page("الصفحة مش موجودة", "اللينك ده مش مظبوط."), status_code=404)
        if shop["status"] == "demo":
            return RedirectResponse("/demo", status_code=302)
        if shop["status"] == "paused":
            return HTMLResponse(pages.message_page(shop["name"], "الخدمة متوقفة مؤقتاً."))
        revs = reviews_by_lang(c, shop["id"])
    if not revs:
        return HTMLResponse(pages.message_page(shop["name"], "التقييمات لسه بتتجهز، جرّب بعد دقيقة."), status_code=503)
    return HTMLResponse(pages.customer_page(shop, revs, logo_url(shop)))


@app.get("/demo", response_class=HTMLResponse)
def demo():
    with db() as c:
        shop = c.execute("SELECT * FROM shops WHERE status='demo'").fetchone()
        revs = reviews_by_lang(c, shop["id"]) if shop and shop["name"] else {}
    if not revs:
        return HTMLResponse(pages.message_page("استاند العينة", "لسه محدّدتش المحل. افتح لوحة التحكم وحدّث العرض."))
    return HTMLResponse(pages.customer_page(shop, revs, logo_url(shop)))


@app.get("/logo/{slug}")
def logo(slug: str):
    with db() as c:
        row = c.execute("SELECT logo FROM shops WHERE slug=?", (slug,)).fetchone()
    if not row or not row["logo"] or not re.fullmatch(r"[0-9a-f]{32}\.png", row["logo"]):
        raise HTTPException(404)
    path = config.LOGO_DIR / row["logo"]
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


@app.post("/api/event/{slug}", status_code=204)
def event(slug: str, t: str):
    if t not in ("scan", "copy", "click"):
        raise HTTPException(400)
    with db() as c:
        shop = c.execute("SELECT id FROM shops WHERE slug=? AND status='active'", (slug,)).fetchone()
        if shop:
            c.execute("INSERT INTO events(shop_id, type) VALUES(?,?)", (shop["id"], t))
    return Response(status_code=204)


# ---- admin: login
@app.get("/admin", response_class=HTMLResponse)
def admin_home(request: Request, msg: str = ""):
    if not is_admin(request):
        return HTMLResponse(pages.login_page())
    with db() as c:
        shops = c.execute("""
            SELECT s.*,
              COALESCE(SUM(e.type='scan'),0) scans,   COALESCE(SUM(e.type='copy'),0) copies,   COALESCE(SUM(e.type='click'),0) clicks,
              COALESCE(SUM(e.type='scan'  AND e.ts >= datetime('now','-7 day')),0) scans7,
              COALESCE(SUM(e.type='copy'  AND e.ts >= datetime('now','-7 day')),0) copies7,
              COALESCE(SUM(e.type='click' AND e.ts >= datetime('now','-7 day')),0) clicks7
            FROM shops s LEFT JOIN events e ON e.shop_id = s.id
            WHERE s.status != 'demo' GROUP BY s.id ORDER BY s.id DESC""").fetchall()
        demo_shop = c.execute("SELECT * FROM shops WHERE status='demo'").fetchone()
        n = c.execute("SELECT COUNT(*) n FROM reviews WHERE shop_id=?", (demo_shop["id"],)).fetchone()["n"]
    return HTMLResponse(pages.admin_page(shops, demo_shop, config.BASE_URL, msg[:200], n))


@app.post("/admin/login", response_class=HTMLResponse, dependencies=[Depends(same_origin)])
def admin_login(request: Request, password: str = Form("")):
    ip = request.client.host if request.client else "?"
    now = time.time()
    _fails[ip] = [t for t in _fails[ip] if now - t < 300]
    if len(_fails[ip]) >= 8:
        return HTMLResponse(pages.login_page("محاولات كتير. استنى 5 دقايق."), status_code=429)
    if not hmac.compare_digest(password.encode(), config.ADMIN_PASSWORD.encode()):
        _fails[ip].append(now)
        return HTMLResponse(pages.login_page("كلمة المرور غلط."), status_code=401)
    resp = RedirectResponse("/admin", status_code=303)
    resp.set_cookie(COOKIE, _make_token(), max_age=SESSION_SECONDS, httponly=True, samesite="lax",
                    secure=config.BASE_URL.startswith("https://"))
    return resp


@app.post("/admin/logout", dependencies=[Depends(same_origin)])
def admin_logout():
    resp = RedirectResponse("/admin", status_code=303)
    resp.delete_cookie(COOKIE)
    return resp


# ---- admin: demo
@app.post("/admin/demo", dependencies=[Depends(require_admin), Depends(same_origin)])
def admin_demo(bg: BackgroundTasks, name: str = Form(...), maps_url: str = Form(...),
               category: str = Form("shop"), logo: UploadFile | None = File(None)):
    try:
        name, url = clean_name(name), normalize_maps(maps_url)
        category = category if category in CATS else "shop"
        new_logo = save_logo(logo)
        with db() as c0:
            cur_url = c0.execute("SELECT maps_url FROM shops WHERE status='demo'").fetchone()["maps_url"]
        url, warn = finalize_url(maps_url, cur_url)
    except ValueError as ex:
        return _back(str(ex))
    with db() as c:
        shop = c.execute("SELECT * FROM shops WHERE status='demo'").fetchone()
        old_logo = shop["logo"]
        keep = old_logo if (not new_logo and name == shop["name"]) else new_logo
        c.execute("UPDATE shops SET name=?, maps_url=?, category=?, logo=? WHERE id=?",
                  (name, url, category, keep, shop["id"]))
        if keep != old_logo:
            drop_logo(old_logo)
        ai.set_template_reviews(c, shop["id"], name, category)  # # instant templates so /demo updates immediately
        sid = shop["id"]
    bg.add_task(ai.upgrade_with_ai, sid, name, category)  # # AI reviews replace them in the background
    return _back("اتحدّث /demo. جرّبه دلوقتي." + warn)


@app.post("/admin/demo/promote", dependencies=[Depends(require_admin), Depends(same_origin)])
def admin_promote(bg: BackgroundTasks):
    with db() as c:
        d = c.execute("SELECT * FROM shops WHERE status='demo'").fetchone()
        if not d["name"]:
            return _back("مفيش محل على /demo عشان تعتمده.")
        slug = new_slug(c)
        logo_copy = ""
        if d["logo"] and (config.LOGO_DIR / d["logo"]).exists():
            logo_copy = uuid.uuid4().hex + ".png"
            (config.LOGO_DIR / logo_copy).write_bytes((config.LOGO_DIR / d["logo"]).read_bytes())
        cur = c.execute("INSERT INTO shops(slug, name, maps_url, category, logo, status) VALUES(?,?,?,?,?,'active')",
                        (slug, d["name"], d["maps_url"], d["category"], logo_copy))
        nid = cur.lastrowid
        c.execute("INSERT INTO reviews(shop_id, lang, text, source) SELECT ?, lang, text, source FROM reviews WHERE shop_id=?",
                  (nid, d["id"]))
        name, cat = d["name"], d["category"]
    bg.add_task(ai.upgrade_with_ai, nid, name, cat)
    return _back(f"اتحوّل لعميل دائم: {config.BASE_URL}/v/{slug}")


# ---- admin: shops
@app.post("/admin/shops", dependencies=[Depends(require_admin), Depends(same_origin)])
def admin_add(bg: BackgroundTasks, name: str = Form(...), maps_url: str = Form(...),
              category: str = Form("shop"), logo: UploadFile | None = File(None)):
    try:
        name, url = clean_name(name), normalize_maps(maps_url)
        category = category if category in CATS else "shop"
        lg = save_logo(logo)
        url, warn = finalize_url(maps_url)
    except ValueError as ex:
        return _back(str(ex))
    with db() as c:
        slug = new_slug(c)
        sid = c.execute("INSERT INTO shops(slug, name, maps_url, category, logo, status) VALUES(?,?,?,?,?,'active')",
                        (slug, name, url, category, lg)).lastrowid
        ai.set_template_reviews(c, sid, name, category)
    bg.add_task(ai.upgrade_with_ai, sid, name, category)
    return _back(f"اتضاف {name}: {config.BASE_URL}/v/{slug}" + warn)


def _get_shop(c, shop_id):
    s = c.execute("SELECT * FROM shops WHERE id=? AND status!='demo'", (shop_id,)).fetchone()
    if not s:
        raise HTTPException(404)
    return s


@app.post("/admin/shops/{shop_id}/edit", dependencies=[Depends(require_admin), Depends(same_origin)])
def admin_edit(shop_id: int, bg: BackgroundTasks, name: str = Form(...), maps_url: str = Form(...),
               category: str = Form("shop"), logo: UploadFile | None = File(None)):
    try:
        name, url = clean_name(name), normalize_maps(maps_url)
        category = category if category in CATS else "shop"
        new_logo = save_logo(logo)
        with db() as c0:
            cur_url = _get_shop(c0, shop_id)["maps_url"]
        url, warn = finalize_url(maps_url, cur_url)
    except ValueError as ex:
        return _back(str(ex))
    regen = False
    with db() as c:
        s = _get_shop(c, shop_id)
        regen = (s["name"], s["category"]) != (name, category)
        c.execute("UPDATE shops SET name=?, maps_url=?, category=?, logo=? WHERE id=?",
                  (name, url, category, new_logo or s["logo"], shop_id))
        if new_logo:
            drop_logo(s["logo"])
        if regen:
            ai.set_template_reviews(c, shop_id, name, category)
    if regen:
        bg.add_task(ai.upgrade_with_ai, shop_id, name, category)
    return _back("اتحفظ التعديل." + (" والتقييمات اتجددت." if regen else "") + warn)


@app.post("/admin/shops/{shop_id}/toggle", dependencies=[Depends(require_admin), Depends(same_origin)])
def admin_toggle(shop_id: int):
    with db() as c:
        s = _get_shop(c, shop_id)
        new = "active" if s["status"] == "paused" else "paused"
        c.execute("UPDATE shops SET status=? WHERE id=?", (new, shop_id))
    return _back("الاشتراك اتفعّل." if new == "active" else "الاشتراك اتوقف.")


@app.post("/admin/shops/{shop_id}/regen", dependencies=[Depends(require_admin), Depends(same_origin)])
def admin_regen(shop_id: int, bg: BackgroundTasks):
    with db() as c:
        s = _get_shop(c, shop_id)
        ai.set_template_reviews(c, shop_id, s["name"], s["category"])
        name, cat = s["name"], s["category"]
    bg.add_task(ai.upgrade_with_ai, shop_id, name, cat)
    return _back("اتولّدت تقييمات جديدة.")


@app.post("/admin/shops/{shop_id}/delete", dependencies=[Depends(require_admin), Depends(same_origin)])
def admin_delete(shop_id: int):
    with db() as c:
        s = _get_shop(c, shop_id)
        c.execute("DELETE FROM shops WHERE id=?", (shop_id,))
    drop_logo(s["logo"])
    return _back("اتحذف.")


@app.get("/admin/shops/{shop_id}/print.pdf", dependencies=[Depends(require_admin)])
def admin_print(shop_id: int):
    with db() as c:
        s = _get_shop(c, shop_id)
    lp = config.LOGO_DIR / s["logo"] if s["logo"] else None
    pdf = build_print_pdf(s["name"], f"{config.BASE_URL}/v/{s['slug']}", lp)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="A6-{s["slug"]}.pdf"'})
