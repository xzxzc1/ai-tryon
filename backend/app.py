# -*- coding: utf-8 -*-
"""AI试衣间 - 完整后端 v2.0"""
import os, io, json, uuid, time, hashlib, threading, random
from pathlib import Path
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, request, jsonify, send_file, send_from_directory, g
from werkzeug.utils import secure_filename
from PIL import Image, ImageDraw, ImageFont
import replicate
from dotenv import load_dotenv

from database import get_connection, init_db

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "uploads"
RESULT_DIR = BASE_DIR / "results"
SCENES_DIR = BASE_DIR / "data" / "scenes"

for d in [UPLOAD_DIR, RESULT_DIR, SCENES_DIR]:
    d.mkdir(parents=True, exist_ok=True)

ALLOWED = {"png", "jpg", "jpeg", "webp"}
MAX_SIZE = (1024, 1024)
USE_AI = bool(os.getenv("REPLICATE_API_TOKEN", ""))
PORT = int(os.getenv("PORT", 5100))

app = Flask(__name__, static_folder="../frontend", static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

init_db()


# ═══════════════════════════════════ HELPERS ═══════════════

def get_db():
    if "db" not in g:
        g.db = get_connection()
    return g.db

@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db:
        db.close()

def hpw(pw):
    return hashlib.sha256((pw + "ai_tryon_salt").encode()).hexdigest()

def gid():
    return uuid.uuid4().hex[:16]

def ok_ext(fn):
    return "." in fn and fn.rsplit(".", 1)[1].lower() in ALLOWED

def resize_img(p, mx=MAX_SIZE):
    im = Image.open(p).convert("RGB")
    if im.size[0] > mx[0] or im.size[1] > mx[1]:
        im.thumbnail(mx, Image.LANCZOS)
        im.save(p, "JPEG", quality=90)
    return im

def gfont(size=20):
    """Load a font, cross-platform. Falls back to PIL default."""
    font_paths = [
        # Windows
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/arial.ttf",
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
        # macOS
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for fp in font_paths:
        try:
            return ImageFont.truetype(fp, size)
        except Exception:
            pass
    return ImageFont.load_default()

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "ai_enabled": USE_AI, "version": "2.1"})


# ═══════════════════════════════════ AUTH ═══════════════════

def require_auth(f):
    @wraps(f)
    def dec(*a, **kw):
        tok = request.headers.get("Authorization", "").replace("Bearer ", "")
        if not tok:
            return jsonify({"error": "请先登录"}), 401
        db = get_db()
        s = db.execute(
            "SELECT user_id FROM user_sessions WHERE token=%s AND expires_at > NOW()",
            (tok,),
        ).fetchone()
        if not s:
            return jsonify({"error": "登录已过期"}), 401
        g.user_id = s["user_id"]
        return f(*a, **kw)
    return dec

def _make_session(uid):
    db = get_db()
    tok = uuid.uuid4().hex
    exp = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    db.execute(
        "INSERT INTO user_sessions (token, user_id, expires_at) VALUES (%s,%s,%s) ON CONFLICT (token) DO UPDATE SET user_id=EXCLUDED.user_id, expires_at=EXCLUDED.expires_at",
        (tok, uid, exp),
    )
    db.commit()
    return tok

@app.route("/api/auth/register", methods=["POST"])
def auth_register():
    d = request.json
    un = (d.get("username", "")).strip()
    pw = (d.get("password", "")).strip()
    if len(un) < 2 or len(pw) < 4:
        return jsonify({"error": "用户名至少2位，密码至少4位"}), 400
    db = get_db()
    if db.execute("SELECT id FROM users WHERE username=%s", (un,)).fetchone():
        return jsonify({"error": "用户名已存在"}), 409
    uid = gid()
    db.execute(
        "INSERT INTO users (id, username, password_hash, nickname) VALUES (%s,%s,%s,%s)",
        (uid, un, hpw(pw), un),
    )
    db.commit()
    return jsonify({"token": _make_session(uid), "user_id": uid, "username": un})

@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    d = request.json
    un = (d.get("username", "")).strip()
    pw = (d.get("password", "")).strip()
    db = get_db()
    u = db.execute(
        "SELECT * FROM users WHERE username=%s AND password_hash=%s",
        (un, hpw(pw)),
    ).fetchone()
    if not u:
        return jsonify({"error": "用户名或密码错误"}), 401
    return jsonify({"token": _make_session(u["id"]), "user_id": u["id"], "username": un})

@app.route("/api/auth/me", methods=["GET"])
@require_auth
def auth_me():
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE id=%s", (g.user_id,)).fetchone()
    if not u:
        return jsonify({"error": "用户不存在"}), 404
    r = dict(u)
    try:
        r["style_prefs"] = json.loads(r.get("style_prefs", "[]"))
    except Exception:
        r["style_prefs"] = []
    return jsonify(r)

@app.route("/api/auth/profile", methods=["PUT"])
@require_auth
def auth_update():
    d = request.json
    db = get_db()
    fields = ["nickname", "gender", "height", "weight", "bust", "waist", "hip", "style_prefs"]
    for k in fields:
        if k in d:
            v = d[k]
            if isinstance(v, (list, dict)):
                v = json.dumps(v, ensure_ascii=False)
            db.execute(f"UPDATE users SET {k}=%s WHERE id=%s", (v, g.user_id))
    db.commit()
    return jsonify({"ok": True})
@app.route("/api/auth/preferences", methods=["PUT"])
@require_auth
def update_preferences():
    """Update user style preferences (tags like ['清新','韩系','通勤'])."""
    d = request.json
    prefs = d.get("style_prefs", [])
    if not isinstance(prefs, list):
        return jsonify({"error": "style_prefs must be a list"}), 400
    db = get_db()
    db.execute(
        "UPDATE users SET style_prefs=%s WHERE id=%s",
        (json.dumps(prefs, ensure_ascii=False), g.user_id),
    )
    db.commit()
    return jsonify({"ok": True, "style_prefs": prefs})



# ═══════════════════════════════════ AVATAR ═════════════════

@app.route("/api/avatar/upload", methods=["POST"])
@require_auth
def avatar_upload():
    files = []
    for k in ["front", "side", "back"]:
        if k in request.files:
            files.append((k, request.files[k]))
    if not files:
        return jsonify({"error": "请至少上传一张照片"}), 400

    db = get_db()
    uploaded = []
    for view, f in files:
        if not f.filename or not ok_ext(f.filename):
            continue
        aid = gid()
        ext = f.filename.rsplit(".", 1)[1].lower()
        fn = f"{g.user_id}_{view}_{aid}.{ext}"
        fp = UPLOAD_DIR / "avatars" / fn
        fp.parent.mkdir(exist_ok=True)
        f.save(str(fp))
        resize_img(str(fp))
        db.execute("DELETE FROM avatars WHERE user_id=%s AND view=%s", (g.user_id, view))
        db.execute(
            "INSERT INTO avatars (id, user_id, view, image_path) VALUES (%s,%s,%s,%s)",
            (aid, g.user_id, view, str(fp)),
        )
        if view == "front":
            db.execute("UPDATE users SET avatar_url=%s WHERE id=%s", (str(fp), g.user_id))
        uploaded.append(view)
    db.commit()
    missing = list({"front", "side", "back"} - set(uploaded))
    return jsonify({"uploaded": uploaded, "missing": missing})

@app.route("/api/avatar/views", methods=["GET"])
@require_auth
def avatar_views():
    db = get_db()
    avs = db.execute(
        "SELECT view, image_path, is_ai FROM avatars WHERE user_id=%s", (g.user_id,)
    ).fetchall()
    r = {}
    for a in avs:
        r[a["view"]] = {
            "file_url": f"/api/file/{a['image_path']}",
            "is_ai": bool(a["is_ai"]),
        }
    return jsonify(r)


# ═══════════════════════════════════ PRODUCT ════════════════

@app.route("/api/product/parse", methods=["POST"])
@require_auth
def product_parse():
    d = request.json
    url = (d.get("url", "")).strip()
    if not url:
        return jsonify({"error": "请输入商品链接"}), 400

    plat = "unknown"
    if any(x in url for x in ["taobao.com", "tmall.com"]):
        plat = "淘宝/天猫"
    elif any(x in url for x in ["douyin.com", "v.douyin.com"]):
        plat = "抖音"
    elif any(x in url for x in ["pinduoduo.com", "yangkeduo.com"]):
        plat = "拼多多"
    elif "jd.com" in url:
        plat = "京东"

    # Attempt to scrape product info
    product = {"url": url, "platform": plat, "parsed": False, "title": "", "images": [], "price": ""}
    try:
        import requests as req
        from bs4 import BeautifulSoup
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        resp = req.get(url, headers=headers, timeout=10, allow_redirects=True)
        resp.encoding = resp.apparent_encoding or "utf-8"
        soup = BeautifulSoup(resp.text, "lxml")

        # Try to extract title
        title_tag = (
            soup.find("meta", property="og:title")
            or soup.find("meta", attrs={"name": "title"})
            or soup.find("title")
        )
        if title_tag:
            product["title"] = (title_tag.get("content") or title_tag.text or "").strip()[:200]

        # Try to extract images
        for img in soup.find_all("img", src=True)[:6]:
            src = img.get("src") or img.get("data-src") or ""
            if src and any(x in src.lower() for x in [".jpg", ".jpeg", ".png", ".webp", "img"]):
                if src.startswith("//"):
                    src = "https:" + src
                elif src.startswith("/"):
                    from urllib.parse import urljoin
                    src = urljoin(url, src)
                if src.startswith("http") and src not in product["images"]:
                    product["images"].append(src)

        # Try to extract price
        price_patterns = [r"¥\s*[\d.]+", r"￥\s*[\d.]+", r"¥[\d.]+", r'"price"\s*:\s*"\d+\.?\d*"']
        for pat in price_patterns:
            m = re.search(pat, resp.text)
            if m:
                product["price"] = m.group()
                break

        product["parsed"] = bool(product["title"] or product["images"])
    except Exception:
        pass

    if product["parsed"]:
        product["message"] = f"成功解析{plat}商品: {product['title'][:50]}"
    else:
        product["message"] = (
            f"已识别平台({plat})，但无法自动获取商品详情。请上传商品截图或图片。"
            if plat != "unknown"
            else "无法识别平台，请手动上传商品图片"
        )

    return jsonify(product)


# ═══════════════════════════════════ TRY-ON ═════════════════

@app.route("/api/tryon/start", methods=["POST"])
@require_auth
def tryon_start():
    if "garment" not in request.files:
        return jsonify({"error": "请上传服装图片"}), 400
    gf = request.files["garment"]
    if not gf.filename or not ok_ext(gf.filename):
        return jsonify({"error": "不支持的图片格式"}), 400

    db = get_db()
    av = db.execute(
        "SELECT image_path FROM avatars WHERE user_id=%s AND view='front'",
        (g.user_id,),
    ).fetchone()
    if not av:
        return jsonify({"error": "请先在「形象」页面上传你的正面照"}), 400

    sid = gid()
    sdir = UPLOAD_DIR / "tryon" / sid
    sdir.mkdir(parents=True, exist_ok=True)
    gp = sdir / f"garment_{secure_filename(gf.filename)}"
    gf.save(str(gp))
    resize_img(str(gp))

    cat = request.form.get("category", "upper_body")
    purl = request.form.get("product_url", "")

    oid = gid()
    items = json.dumps([{
        "type": cat, "name": gf.filename.rsplit(".", 1)[0], "product_url": purl
    }], ensure_ascii=False)
    db.execute(
        "INSERT INTO outfits (id, user_id, name, items) VALUES (%s,%s,%s,%s)",
        (oid, g.user_id, f"试穿-{cat}", items),
    )
    db.commit()

    t = threading.Thread(target=_do_tryon, args=(sid, av["image_path"], str(gp), cat, oid), daemon=True)
    t.start()

    return jsonify({"session_id": sid, "outfit_id": oid, "status": "processing", "ai_mode": USE_AI})

def _do_tryon(sid, person_p, garment_p, cat, oid):
    from database import get_connection as _bg_get_conn
    db = _bg_get_conn()
    try:
        if USE_AI:
            client = replicate.Client(api_token=os.getenv("REPLICATE_API_TOKEN"))
            with open(person_p, "rb") as pf, open(garment_p, "rb") as gf:
                out = client.run(
                    "cuuupid/idm-vton:906425dbca90663ff5427624839572cc56ea7d380343d13e2a4c4b09d3f0c30f",
                    input={"human_image": pf.read(), "garment_image": gf.read(), "category": cat},
                )
            import requests as req
            rurl = out if isinstance(out, str) else out[0]
            data = req.get(rurl, timeout=60).content
        else:
            data = _demo_tryon(person_p, garment_p)
        rp = RESULT_DIR / f"{sid}_result.png"
        with open(rp, "wb") as f:
            f.write(data)
        db.execute("UPDATE outfits SET preview_path=%s, is_public=1 WHERE id=%s", (str(rp), oid))
        db.commit()
    except Exception as e:
        (RESULT_DIR / f"{sid}_error.txt").write_text(str(e), encoding="utf-8")
    finally:
        db.close()

def _demo_tryon(person_p, garment_p):
    p = Image.open(person_p).convert("RGB")
    g = Image.open(garment_p).convert("RGB")
    th = min(500, p.height, g.height)
    pr = th / p.height; gr = th / g.height
    p = p.resize((int(p.width * pr), th), Image.LANCZOS)
    g = g.resize((int(g.width * gr), th), Image.LANCZOS)
    pad = 30
    tw = p.width + g.width + pad * 4
    ch = th + 120
    c = Image.new("RGB", (tw, ch), (248, 246, 242))
    c.paste(p, (pad, 60))
    c.paste(g, (p.width + pad * 3, 60))
    draw = ImageDraw.Draw(c)
    fn = gfont(20); fs = gfont(16)
    draw.text((pad, 18), "我的形象", fill=(120, 120, 120), font=fn)
    draw.text((p.width + pad * 3, 18), "服装", fill=(120, 120, 120), font=fn)
    ax = p.width + pad * 2; ay = th // 2 + 30
    draw.line([(ax - 15, ay), (ax + 15, ay)], fill=(196, 122, 107), width=3)
    draw.polygon([(ax + 15, ay - 6), (ax + 25, ay), (ax + 15, ay + 6)], fill=(196, 122, 107))
    draw.text((tw // 2 - 140, th + 75), "[演示] 配置API Key开启真实AI试穿", fill=(180, 140, 120), font=fs)
    buf = io.BytesIO(); c.save(buf, "PNG"); return buf.getvalue()

@app.route("/api/tryon/status/<sid>", methods=["GET"])
@require_auth
def tryon_status(sid):
    rp = RESULT_DIR / f"{sid}_result.png"
    ep = RESULT_DIR / f"{sid}_error.txt"
    if rp.exists():
        return jsonify({"status": "done"})
    if ep.exists():
        return jsonify({"status": "error", "error": ep.read_text(encoding="utf-8")})
    return jsonify({"status": "processing"})

@app.route("/api/tryon/result/<sid>", methods=["GET"])
@require_auth
def tryon_result(sid):
    rp = RESULT_DIR / f"{sid}_result.png"
    if rp.exists():
        return send_file(rp, mimetype="image/png")
    return jsonify({"error": "not ready"}), 404


# ═══════════════════════════════════ RECOMMENDATIONS ════════

def _seed_recs():
    db = get_db()
    if db.execute("SELECT COUNT(*) FROM recommendations").fetchone()[0] > 0:
        return
    defaults = [
        ("夏日清新连衣裙", "轻盈碎花，适合日常出街和约会", "dresses", ["清新","夏日","约会"], "summer"),
        ("通勤气质西装套装", "干练剪裁，职场女性必备", "upper_body", ["通勤","气质","职场"], "all"),
        ("街头潮流卫衣", "宽松版型，搭配牛仔裤绝佳", "upper_body", ["街头","休闲","潮流"], "spring"),
        ("优雅晚礼服", "宴会/婚礼场合的完美选择", "dresses", ["优雅","宴会","正式"], "all"),
        ("法式复古衬衫", "泡泡袖设计，温柔又复古", "upper_body", ["法式","复古","温柔"], "spring"),
        ("运动风瑜伽套装", "舒适透气，健身也要时尚", "sport", ["运动","舒适","活力"], "all"),
        ("韩系高腰阔腿裤", "显瘦显高，百搭单品", "lower_body", ["韩系","显瘦","百搭"], "all"),
        ("日系学院风背带裙", "青春减龄，校园感满满", "dresses", ["日系","学院","减龄"], "spring"),
        # Accessories & shoes
        ("白色厚底运动鞋", "百搭小白鞋，舒适又时髦", "shoes", ["百搭","运动","小白鞋"], "all"),
        ("复古马丁靴", "酷感十足，秋冬必备", "shoes", ["复古","酷感","秋冬"], "autumn"),
        ("珍珠锁骨链", "优雅精致，提升气质", "jewelry", ["优雅","精致","珍珠"], "all"),
        ("韩版贝雷帽", "软糯温柔，秋冬氛围感", "hats", ["韩系","温柔","秋冬"], "autumn"),
        ("链条斜挎包", "小巧百搭，出街利器", "bags", ["百搭","小巧","出街"], "all"),
        ("裸色通勤高跟鞋", "气质OL风，职场百搭", "shoes", ["通勤","气质","职场"], "all"),
        ("几何耳环套装", "简约设计感，日常点睛", "jewelry", ["简约","设计感","日常"], "all"),
        ("防晒渔夫帽", "夏日防晒又时髦", "hats", ["夏日","防晒","休闲"], "summer"),
        ("自然裸妆套装", "清透底妆+豆沙唇色", "makeup", ["自然","清透","日常"], "all"),
        ("烟熏妆教程套装", "派对女王范，深邃眼妆", "makeup", ["派对","深邃","浓妆"], "all"),
    ]
    for t, desc, cat, tags, season in defaults:
        db.execute(
            "INSERT INTO recommendations (id, title, description, category, tags, season) VALUES (%s,%s,%s,%s,%s,%s)",
            (gid(), t, desc, cat, json.dumps(tags, ensure_ascii=False), season),
        )
    db.commit()

@app.route("/api/recommendations", methods=["GET"])
@require_auth
def recs_list():
    _seed_recs()
    db = get_db()
    season = request.args.get("season", "")
    cat = request.args.get("category", "")

    # Get user preferences for matching
    user = db.execute("SELECT style_prefs FROM users WHERE id=%s", (g.user_id,)).fetchone()
    prefs = json.loads(user["style_prefs"]) if user and user["style_prefs"] else []

    q = "SELECT * FROM recommendations"
    conds = []; params = []
    if season:
        conds.append("(season=? OR season='all')"); params.append(season)
    if cat:
        conds.append("category=?"); params.append(cat)
    if conds:
        q += " WHERE " + " AND ".join(conds)
    q += " ORDER BY created_at DESC LIMIT 50"
    rows = db.execute(q, params).fetchall()

    # Score by preference match if user has preferences
    scored = []
    for r in rows:
        tags = json.loads(r["tags"]) if r["tags"] else []
        match_score = len(set(tags) & set(prefs)) if prefs else 0
        scored.append((match_score, r))
    scored.sort(key=lambda x: (-x[0], x[1]["created_at"]))  # preference match first, then date
    result = []
    for _, r in scored[:20]:
        result.append({
            "id": r["id"], "title": r["title"], "description": r["description"],
            "category": r["category"], "tags": json.loads(r["tags"] or "[]"),
            "season": r["season"],
        })
    return jsonify({"recommendations": result})

@app.route("/api/recommendations/daily", methods=["GET"])
@require_auth
def recs_daily():
    _seed_recs()
    today = datetime.now().strftime("%Y%m%d")
    seed = int(today) % 100
    db = get_db()
    rows = db.execute("SELECT * FROM recommendations ORDER BY id LIMIT 100").fetchall()
    if not rows:
        return jsonify({"recommendations": []})
    rng = random.Random(seed)
    picks = rng.sample(rows, min(3, len(rows)))
    result = []
    for r in picks:
        result.append({
            "id": r["id"], "title": r["title"], "description": r["description"],
            "category": r["category"], "tags": json.loads(r["tags"] or "[]"),
        })
    return jsonify({"date": today, "recommendations": result})


# ═══════════════════════════════════ SCENES ═════════════════

def _seed_scenes():
    if list(SCENES_DIR.glob("*.png")):
        return
    scenes = [
        ("景区花海", "scenic", (135, 200, 235), (120, 180, 100), (255, 200, 150)),
        ("商务会议室", "business", (60, 60, 80), (80, 70, 60), (200, 190, 180)),
        ("婚礼现场", "wedding", (255, 240, 245), (255, 220, 230), (255, 200, 210)),
        ("都市街头", "street", (180, 180, 190), (150, 150, 160), (220, 220, 230)),
        ("海边日落", "beach", (255, 180, 120), (255, 140, 80), (100, 160, 220)),
        ("咖啡厅", "cafe", (180, 150, 120), (160, 130, 100), (200, 180, 160)),
    ]
    from database import get_connection
    db = get_connection()
    for name, cat, c1, c2, c3 in scenes:
        img = Image.new("RGB", (800, 600), c1)
        draw = ImageDraw.Draw(img)
        fn = gfont(36)
        for y in range(300, 600):
            ratio = (y - 300) / 300
            r = int(c1[0] + (c2[0] - c1[0]) * ratio)
            gv = int(c1[1] + (c2[1] - c1[1]) * ratio)
            b = int(c1[2] + (c2[2] - c1[2]) * ratio)
            draw.line([(0, y), (800, y)], fill=(r, gv, b))
        bb = draw.textbbox((0, 0), name, font=fn)
        tw = bb[2] - bb[0]
        draw.text((400 - tw // 2, 40), name, fill=(255, 255, 255), font=fn)
        fp = SCENES_DIR / f"{cat}.png"
        img.save(fp, "PNG")
        db.execute(
            "INSERT INTO scenes (id, name, image_path, category) VALUES (%s,%s,%s,%s) ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, image_path=EXCLUDED.image_path, category=EXCLUDED.category",
            (gid(), name, str(fp), cat),
        )
    db.commit()

_seed_scenes()

@app.route("/api/scenes", methods=["GET"])
def scenes_list():
    db = get_db()
    rows = db.execute("SELECT * FROM scenes").fetchall()
    r = []
    for s in rows:
        r.append({
            "id": s["id"], "name": s["name"], "category": s["category"],
            "file_url": f"/api/file/{s['image_path']}",
        })
    return jsonify({"scenes": r})

@app.route("/api/scene/tryon", methods=["POST"])
@require_auth
def scene_tryon():
    d = request.json
    sid = d.get("scene_id", "")
    db = get_db()
    sc = db.execute("SELECT * FROM scenes WHERE id=%s", (sid,)).fetchone()
    if not sc:
        return jsonify({"error": "场景不存在"}), 404
    av = db.execute(
        "SELECT image_path FROM avatars WHERE user_id=%s AND view='front'",
        (g.user_id,),
    ).fetchone()
    if not av:
        return jsonify({"error": "请先上传形象照片"}), 400

    si = Image.open(sc["image_path"]).convert("RGB")
    pi = Image.open(av["image_path"]).convert("RGBA")
    ph = int(si.height * 0.65)
    pr = ph / pi.height
    pw = int(pi.width * pr)
    pi = pi.resize((pw, ph), Image.LANCZOS)
    srgba = si.convert("RGBA")
    px = (si.width - pw) // 2
    py = si.height - ph - 20
    srgba.paste(pi, (px, py), pi)
    rid = gid()
    rp = RESULT_DIR / f"scene_{rid}.png"
    srgba.convert("RGB").save(rp, "PNG")
    return jsonify({"file_url": f"/api/file/{str(rp)}", "scene_name": sc["name"]})


# ═══════════════════════════════════ FEED ═══════════════════

@app.route("/api/feed", methods=["GET"])
def feed_list():
    db = get_db()
    page = request.args.get("page", 1, type=int)
    pp = 20; off = (page - 1) * pp
    rows = db.execute("""
        SELECT fp.*, u.nickname, u.avatar_url AS ua
        FROM feed_posts fp JOIN users u ON fp.user_id = u.id
        ORDER BY fp.created_at DESC LIMIT %s OFFSET %s
    """, (pp, off)).fetchall()
    r = []
    for p in rows:
        r.append({
            "id": p["id"], "user_id": p["user_id"],
            "user": {"nickname": p["nickname"], "avatar": f"/api/file/{p['ua']}" if p["ua"] else ""},
            "caption": p["caption"],
            "file_url": f"/api/file/{p['image_path']}" if p["image_path"] else "",
            "likes_count": p["likes_count"], "created_at": p["created_at"],
        })
    return jsonify({"posts": r, "page": page, "has_more": len(rows) == pp})

@app.route("/api/feed/post", methods=["POST"])
@require_auth
def feed_post():
    oid = request.form.get("outfit_id", "")
    cap = request.form.get("caption", "")
    db = get_db()
    imp = ""
    if "image" in request.files:
        f = request.files["image"]
        if f.filename and ok_ext(f.filename):
            pid = gid()
            ext = f.filename.rsplit(".", 1)[1].lower()
            fp = UPLOAD_DIR / "feed" / f"{pid}.{ext}"
            fp.parent.mkdir(exist_ok=True)
            f.save(str(fp))
            resize_img(str(fp))
            imp = str(fp)
    elif oid:
        o = db.execute("SELECT preview_path FROM outfits WHERE id=%s AND user_id=%s", (oid, g.user_id)).fetchone()
        if o and o["preview_path"]:
            imp = o["preview_path"]
    if not imp:
        return jsonify({"error": "请上传图片或选择已有试穿结果"}), 400
    pid = gid()
    db.execute(
        "INSERT INTO feed_posts (id, user_id, outfit_id, caption, image_path) VALUES (%s,%s,%s,%s,%s)",
        (pid, g.user_id, oid or None, cap, imp),
    )
    db.commit()
    return jsonify({"post_id": pid, "ok": True})

@app.route("/api/feed/<pid>/like", methods=["POST"])
@require_auth
def feed_like(pid):
    db = get_db()
    ex = db.execute("SELECT 1 FROM post_likes WHERE post_id=%s AND user_id=%s", (pid, g.user_id)).fetchone()
    if ex:
        db.execute("DELETE FROM post_likes WHERE post_id=%s AND user_id=%s", (pid, g.user_id))
        db.execute("UPDATE feed_posts SET likes_count=MAX(0,likes_count-1) WHERE id=%s", (pid,))
        db.commit()
        return jsonify({"liked": False})
    else:
        db.execute("INSERT INTO post_likes (post_id, user_id) VALUES (%s,%s)", (pid, g.user_id))
        db.execute("UPDATE feed_posts SET likes_count=likes_count+1 WHERE id=%s", (pid,))
        db.commit()
        return jsonify({"liked": True})


# ═══════════════════════════════════ STYLING ════════════════

@app.route("/api/styling/requests", methods=["GET"])
def styling_list():
    db = get_db()
    rows = db.execute("""
        SELECT sr.*, u.nickname AS rn FROM styling_requests sr
        JOIN users u ON sr.requester_id = u.id
        WHERE sr.status='open' ORDER BY sr.created_at DESC LIMIT 20
    """).fetchall()
    r = []
    for s in rows:
        r.append({
            "id": s["id"], "requester": {"id": s["requester_id"], "nickname": s["rn"]},
            "description": s["description"], "reward": s["reward"],
            "created_at": s["created_at"],
        })
    return jsonify({"requests": r})

@app.route("/api/styling/request", methods=["POST"])
@require_auth
def styling_create():
    d = request.json
    rid = gid()
    db = get_db()
    db.execute(
        "INSERT INTO styling_requests (id, requester_id, description, reward) VALUES (%s,%s,%s,%s)",
        (rid, g.user_id, d.get("description", ""), d.get("reward", "")),
    )
    db.commit()
    return jsonify({"request_id": rid})

@app.route("/api/styling/request/<rid>/claim", methods=["POST"])
@require_auth
def styling_claim(rid):
    """Claim a styling request."""
    db = get_db()
    req = db.execute("SELECT * FROM styling_requests WHERE id=%s AND status='open'", (rid,)).fetchone()
    if not req:
        return jsonify({"error": "请求不存在或已被认领"}), 404
    if req["requester_id"] == g.user_id:
        return jsonify({"error": "不能认领自己的请求"}), 400
    db.execute("UPDATE styling_requests SET stylist_id=%s, status='claimed' WHERE id=%s", (g.user_id, rid))
    db.commit()
    return jsonify({"ok": True, "status": "claimed"})

@app.route("/api/styling/request/<rid>/complete", methods=["POST"])
@require_auth
def styling_complete(rid):
    """Complete a styling request by uploading the styled outfit image."""
    db = get_db()
    req = db.execute(
        "SELECT * FROM styling_requests WHERE id=%s AND stylist_id=%s AND status='claimed'",
        (rid, g.user_id),
    ).fetchone()
    if not req:
        return jsonify({"error": "请求不存在或未被您认领"}), 404

    if "image" not in request.files:
        return jsonify({"error": "请上传搭配图片"}), 400
    f = request.files["image"]
    if not f.filename or not ok_ext(f.filename):
        return jsonify({"error": "不支持的图片格式"}), 400

    ext = f.filename.rsplit(".", 1)[1].lower()
    fp = UPLOAD_DIR / "styling" / f"{rid}.{ext}"
    fp.parent.mkdir(exist_ok=True)
    f.save(str(fp))
    resize_img(str(fp))

    # Create outfit for the styling result
    oid = gid()
    items = json.dumps([{"type": "styling", "name": "帮搭作品", "stylist_id": g.user_id}], ensure_ascii=False)
    db.execute(
        "INSERT INTO outfits (id, user_id, name, items, preview_path, is_public) VALUES (%s,%s,%s,%s,%s,1)",
        (oid, req["requester_id"], f"来自 {g.user_id} 的搭配", items, str(fp)),
    )
    db.execute(
        "UPDATE styling_requests SET status='completed', outfit_id=%s WHERE id=%s",
        (oid, rid),
    )
    db.commit()
    return jsonify({"ok": True, "status": "completed", "outfit_id": oid})

@app.route("/api/styling/request/<rid>/adopt", methods=["POST"])
@require_auth
def styling_adopt(rid):
    """Adopt a completed styling suggestion."""
    db = get_db()
    req = db.execute(
        "SELECT * FROM styling_requests WHERE id=%s AND requester_id=%s AND status='completed'",
        (rid, g.user_id),
    ).fetchone()
    if not req:
        return jsonify({"error": "请求不存在或未完成"}), 404

    reward = (request.json or {}).get("reward", "感谢你的搭配！")
    db.execute("UPDATE styling_requests SET status='adopted', reward=%s WHERE id=%s", (reward, rid))
    db.commit()
    return jsonify({"ok": True, "reward": reward})

@app.route("/api/styling/my-claimed", methods=["GET"])
@require_auth
def styling_my_claimed():
    """Get styling requests claimed by me."""
    db = get_db()
    rows = db.execute("""
        SELECT sr.*, u.nickname AS rn FROM styling_requests sr
        JOIN users u ON sr.requester_id = u.id
        WHERE sr.stylist_id=%s ORDER BY sr.created_at DESC
    """, (g.user_id,)).fetchall()
    r = []
    for s in rows:
        r.append({
            "id": s["id"], "requester": {"id": s["requester_id"], "nickname": s["rn"]},
            "description": s["description"], "status": s["status"],
            "reward": s["reward"], "created_at": s["created_at"],
        })
    return jsonify({"requests": r})


# ═══════════════════════════════════ SHARING ════════════════

@app.route("/api/share/generate", methods=["POST"])
@require_auth
def share_gen():
    d = request.json
    oid = d.get("outfit_id", "")
    pid = d.get("post_id", "")
    db = get_db()
    imp = ""
    if pid:
        p = db.execute("SELECT image_path FROM feed_posts WHERE id=%s AND user_id=%s", (pid, g.user_id)).fetchone()
        if p: imp = p["image_path"]
    elif oid:
        o = db.execute("SELECT preview_path FROM outfits WHERE id=%s AND user_id=%s", (oid, g.user_id)).fetchone()
        if o: imp = o["preview_path"]
    if not imp or not Path(imp).exists():
        return jsonify({"error": "nothing to share"}), 404
    u = db.execute("SELECT nickname FROM users WHERE id=%s", (g.user_id,)).fetchone()
    nn = u["nickname"] if u else "用户"
    base = Image.open(imp).convert("RGB")
    cw = 600; ch = int(cw * base.height / base.width) + 80
    card = Image.new("RGB", (cw, ch), (255, 255, 255))
    br = base.resize((cw, int(cw * base.height / base.width)), Image.LANCZOS)
    card.paste(br, (0, 0))
    draw = ImageDraw.Draw(card)
    fn = gfont(22); fs = gfont(18)
    by = ch - 80
    draw.rectangle([(0, by), (cw, ch)], fill=(250, 248, 245))
    draw.text((20, by + 12), f"👗 {nn} 的AI试衣搭配", fill=(60, 60, 60), font=fn)
    draw.text((20, by + 40), "来自 AI试衣间 · 虚拟试穿体验", fill=(150, 150, 150), font=fs)
    sid = gid(); sp = RESULT_DIR / f"share_{sid}.png"
    card.save(sp, "PNG")
    return jsonify({"file_url": f"/api/file/{str(sp)}"})



# ═══════════════════════════════════ FILE ═══════════════════

@app.route("/api/file/<path:fp>")
def serve_file(fp):
    full = BASE_DIR / fp
    try:
        full.resolve().relative_to(BASE_DIR.resolve())
    except ValueError:
        return jsonify({"error": "invalid path"}), 403
    if not full.exists():
        return jsonify({"error": "not found"}), 404
    mt = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
    return send_file(full, mimetype=mt.get(full.suffix.lower(), "application/octet-stream"))



@app.route("/api/tryon/size-check", methods=["POST"])
@require_auth
def size_check():
    """Check if a garment fits based on user measurements."""
    d = request.json
    db = get_db()
    user = db.execute("SELECT height, weight, bust, waist, hip FROM users WHERE id=%s", (g.user_id,)).fetchone()
    if not user or not user["height"]:
        return jsonify({"has_data": False, "message": "请先在「形象」页面设置身材数据"})

    garment_size = d.get("garment_size", {})  # {bust, waist, hip, length} from product
    uh = user["height"]; uw = user["weight"]
    ub = user["bust"]; uwaist = user["waist"]; uhip = user["hip"]

    analysis = {"has_data": True, "height": uh, "weight": uw, "fits": []}
    if garment_size:
        for key, label in [("bust", "胸围"), ("waist", "腰围"), ("hip", "臀围")]:
            gv = garment_size.get(key, 0)
            uv = getattr(user, key, 0) or 0
            if gv and uv:
                diff = gv - uv
                if -2 <= diff <= 2:
                    analysis["fits"].append({"part": label, "status": "fit", "detail": "合身"})
                elif diff > 2:
                    analysis["fits"].append({"part": label, "status": "loose", "detail": f"偏大{diff:.0f}cm"})
                else:
                    analysis["fits"].append({"part": label, "status": "tight", "detail": f"偏小{abs(diff):.0f}cm"})

    # Height-based size recommendation
    if uh:
        if uh < 158:
            analysis["size_rec"] = "建议选择 S 或 XS 码"
        elif uh < 165:
            analysis["size_rec"] = "建议选择 M 码"
        elif uh < 172:
            analysis["size_rec"] = "建议选择 L 码"
        else:
            analysis["size_rec"] = "建议选择 XL 或以上"

    return jsonify(analysis)

# ═══════════════════════════════════ OUTFITS ════════════════

@app.route("/api/outfits", methods=["GET"])
@require_auth
def outfits_list():
    db = get_db()
    rows = db.execute(
        "SELECT * FROM outfits WHERE user_id=%s ORDER BY created_at DESC LIMIT 50",
        (g.user_id,),
    ).fetchall()
    r = []
    for o in rows:
        r.append({
            "id": o["id"], "name": o["name"],
            "items": json.loads(o["items"]) if o["items"] else [],
            "file_url": f"/api/file/{o['preview_path']}" if o["preview_path"] else "",
            "scene": o["scene"], "is_public": bool(o["is_public"]),
            "likes_count": o["likes_count"], "created_at": o["created_at"],
        })
    return jsonify({"outfits": r})


# ═══════════════════════════════════ MAIN ═══════════════════

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")

if __name__ == "__main__":
    import sys; sys.stdout.reconfigure(encoding="utf-8")
    print(f"\n  ✨ AI试衣间 v2.0 -> http://localhost:{PORT}")
    print(f"  🤖 AI模式: {'已启用' if USE_AI else '演示模式'}")
    print(f"  📱 功能: 形象生成 | 链接试穿 | 每日推荐 | 场景切换 | 时尚社区 | 分享")
    print()
    app.run(host="0.0.0.0", port=PORT, debug=True, threaded=True)
