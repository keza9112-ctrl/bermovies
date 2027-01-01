import os, re, secrets, time
from functools import wraps
from urllib.parse import urlparse, parse_qs
from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from supa import create_client

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")
app.config.update(SESSION_COOKIE_SAMESITE="Lax")
if os.getenv("RENDER"):  # online: HTTPS-only login cookie, behind Render's proxy
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.config.update(SESSION_COOKIE_SECURE=True)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

HOSTS = {"MediaFire": "#1299f3", "Gofile": "#f0a500", "Pixeldrain": "#7cb342", "1fichier": "#f57c00", "MEGA": "#d9272e", "Google Drive": "#1a73e8",
         "pCloud": "#17bed0", "TeraBox": "#3a6df0", "SendBig": "#8e5cf7", "WeTransfer": "#409fff", "Direct MP4": "#71717a"}
QUALITIES = ["4K", "1080p", "720p", "480p"]
GENRES = ["Action", "Adventure", "Animation", "Comedy", "Crime", "Documentary", "Drama", "Fantasy", "Horror", "Romance", "Sci-Fi", "Thriller"]

def client(token=None):
    c = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_ANON_KEY"])
    if token:
        c.postgrest.auth(token)  # database rules (RLS) apply to this admin
    return c

def all_movies():
    return client().table("movies").select("*, movie_links(*)").order("created_at", desc=True).execute().data

def valid_url(url):
    p = urlparse(url or "")
    return p.scheme in ("http", "https") and bool(p.netloc)

def hires_image(url):
    """Use TMDB's original-size image variant when a poster URL is a TMDB image."""
    if not url:
        return url
    try:
        p = urlparse(url)
        if p.netloc.lower() in ("image.tmdb.org", "www.image.tmdb.org"):
            path = re.sub(r"(/t/p/)(?:w92|w154|w185|w342|w500|w780|w1280|h\d+|original)(/)",
                          r"\1original\2", p.path, count=1)
            return p._replace(path=path).geturl()
    except Exception:
        pass
    return url

def youtube_id(url):
    m = re.match(r"https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/)|youtu\.be/)([\w-]{11})", url or "")
    return m.group(1) if m else None

SOCIALS = [(n, i, os.getenv(n.upper() + "_URL", "")) for n, i in
           [("WhatsApp", "whatsapp"), ("Instagram", "instagram"), ("TikTok", "tiktok"), ("X", "x-twitter"), ("YouTube", "youtube")]]

def to_player(url):
    if not valid_url(url):
        return None
    p = urlparse(url)
    host = p.netloc.lower().removeprefix("www.")
    if host == "drive.google.com":
        m = re.search(r"/d/([\w-]+)", p.path)
        file_id = m.group(1) if m else parse_qs(p.query).get("id", [None])[0]
        if file_id:
            return {"type": "iframe", "src": f"https://drive.google.com/file/d/{file_id}/preview"}
    if host == "pixeldrain.com":
        m = re.match(r"/(?:u|api/file)/([\w-]+)", p.path)
        if m:
            return {"type": "video", "src": f"https://pixeldrain.com/api/file/{m.group(1)}"}
    if host == "mega.nz":
        return {"type": "iframe", "src": url.replace("/file/", "/embed/").replace("/#!", "/embed/#!")}
    if re.search(r"\.(mp4|webm|ogg|m4v)$", p.path, re.I):
        return {"type": "video", "src": url}
    return {"type": "iframe", "src": url}

def badge(m):
    n = len({l["episode"] for l in m.get("movie_links", []) if l.get("episode")})
    if m.get("kind") == "series":
        return f"{n} Episode{'' if n == 1 else 's'}" if n else "Series"
    return f"{n} Parts" if n > 1 else ""

@app.context_processor
def shared():
    session.setdefault("csrf", secrets.token_hex(16))
    signed_in = "token" in session and session.get("expires", 0) > time.time()
    return dict(signed_in=signed_in, HOSTS=HOSTS, QUALITIES=QUALITIES, csrf=session["csrf"], valid_url=valid_url, badge=badge, hires_image=hires_image, socials=[s for s in SOCIALS if valid_url(s[2])], GENRES=GENRES, whatsapp=os.getenv("WHATSAPP_URL", ""), contact=os.getenv("CONTACT_EMAIL") or "keza9112@gmail.com", google_code="jomxnOMK77nWsKim5aSPIJjNF_BOqQMg5Oh_IowAQag")

@app.before_request
def check_csrf():
    if request.method == "POST" and request.form.get("csrf") != session.get("csrf"):
        abort(400, "Form expired. Go back, reload and try again.")

@app.get("/")
def home():
    movies = all_movies()
    hero = next((m for m in movies if m["is_featured"]), None)
    genres = sorted({g for m in movies for g in m["genres"] or []})
    return render_template("home.html", movies=movies, hero=hero, genres=genres,
                           top=sorted([m for m in movies if m["views"]], key=lambda m: m["views"], reverse=True)[:10])

@app.get("/movie/<movie_id>")
def movie(movie_id):
    movies = all_movies()
    m = next((x for x in movies if x["id"] == movie_id), None) or abort(404)
    seen = session.get("seen", [])
    if movie_id not in seen:
        client().rpc("increment_views", {"movie": movie_id}).execute()
        session["seen"] = (seen + [movie_id])[-40:]
    links = [l for l in m["movie_links"] if valid_url(l["url"])]
    links.sort(key=lambda l: l.get("episode") or 0)
    streams = [l for l in links if l["link_type"] == "stream"]
    n = request.args.get("server", 0, type=int)
    current = streams[n] if 0 <= n < len(streams) else (streams[0] if streams else None)
    related = sorted([x for x in movies if x["id"] != movie_id],
                     key=lambda x: -len(set(x["genres"] or []) & set(m["genres"] or [])))[:8]
    comments = client().table("comments").select("*").eq("movie_id", movie_id).order("created_at", desc=True).limit(100).execute().data
    return render_template("movie.html", comments=comments, trailer=youtube_id(m.get("trailer_url")), m=m, links=links, streams=streams, current=current,
                           player=to_player(current["url"]) if current else None, related=related)

@app.get("/<any(movies, series):section>")
def catalog(section):
    kind = "movie" if section == "movies" else "series"
    return render_template("list.html", title=section.title(), items=[m for m in all_movies() if m["kind"] == kind])

@app.get("/narrators")
def narrators():
    counts = {}
    for m in all_movies():
        if m["narrator"]:
            counts[m["narrator"]] = counts.get(m["narrator"], 0) + 1
    return render_template("narrators.html", counts=sorted(counts.items()))

@app.get("/narrators/<path:name>")
def narrator(name):
    items = [m for m in all_movies() if m["narrator"] == name] or abort(404)
    return render_template("list.html", title=name, items=items)

@app.get("/page/<any(about, guide, contact, copyright, terms, privacy):slug>")
def page(slug):
    return render_template("page.html", slug=slug)

@app.get("/robots.txt")
def robots():
    text = f"User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /api/\n\nSitemap: {url_for('sitemap', _external=True)}\n"
    return app.response_class(text, mimetype="text/plain")

@app.get("/sitemap.xml")
def sitemap():
    urls = [url_for(name, _external=True) for name in ("home", "narrators")]
    urls += [url_for("catalog", section=s, _external=True) for s in ("movies", "series")]
    urls += [url_for("page", slug="about", _external=True)]
    urls += [url_for("movie", movie_id=m["id"], _external=True) for m in all_movies()]
    xml = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    return app.response_class(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{xml}</urlset>', mimetype="application/xml")

def admin_only(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("expires", 0) <= time.time():
            session.pop("token", None)
        if "token" not in session:
            return redirect(url_for("login"))
        return view(client(session["token"]), *args, **kwargs)
    return wrapped

@app.post("/movie/<movie_id>/comment")
def comment(movie_id):
    name, body = request.form.get("name", "").strip(), request.form.get("body", "").strip()
    if request.form.get("website"):  # hidden field that only bots fill in
        abort(400)
    if not (0 < len(name) <= 40 and 0 < len(body) <= 1000):
        flash("Add your name and a comment of up to 1000 characters.")
    elif time.time() - session.get("last_comment", 0) < 30:
        flash("Please wait a moment before posting again.")
    else:
        client().table("comments").insert({"movie_id": movie_id, "name": name, "body": body}, returning="minimal").execute()
        session["last_comment"] = time.time()
    return redirect(url_for("movie", movie_id=movie_id) + "#comments")

@app.post("/admin/comment/<comment_id>/delete")
@admin_only
def delete_comment(db, comment_id):
    db.table("comments").delete().eq("id", comment_id).execute()
    flash("Comment deleted.")
    return redirect(url_for("admin"))

@app.route("/admin/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        try:
            c = client()
            res = c.auth.sign_in_with_password({"email": request.form["email"], "password": request.form["password"]})
            c.postgrest.auth(res.session.access_token)
            if c.table("admins").select("user_id").eq("user_id", res.user.id).execute().data:
                session.update(token=res.session.access_token, expires=res.session.expires_at)
                return redirect(url_for("admin"))
            flash("This account is not an admin.")
        except Exception as e:
            flash(f"Sign in failed: {e}")
    return render_template("admin.html", login=True)

@app.post("/admin/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.get("/admin")
@admin_only
def admin(db):
    movies = all_movies()
    edit = next((m for m in movies if m["id"] == request.args.get("edit")), None)
    stats = {"Total movies": len(movies), "Hosting links": sum(len(m["movie_links"]) for m in movies), "Total views": sum(m["views"] for m in movies)}
    genres = list(dict.fromkeys(GENRES + ((edit or {}).get("genres") or [])))
    comments = db.table("comments").select("*").order("created_at", desc=True).limit(50).execute().data
    return render_template("admin.html", comments=comments, movies=movies, m=edit or {}, stats=stats, genres=genres)

@app.post("/admin/save")
@admin_only
def save(db):
    f = request.form
    links = [dict(platform=p, link_type=t, quality=q, file_size=s.strip(), url=u.strip(), episode=int(e) if e.isdigit() and int(e) else None) for p, t, q, s, u, e in
             zip(*(f.getlist(k) for k in ("platform", "link_type", "link_quality", "file_size", "url", "episode")))]
    movie_id = f.get("id")
    try:
        if not all(valid_url(l["url"]) for l in links):
            raise ValueError("every link needs a full http or https URL")
        row = {k: f.get(k, "").strip() for k in ("title", "description", "duration", "poster_url", "backdrop_url", "quality")}
        row.update(release_year=f.get("release_year", type=int), rating=f.get("rating", type=float), genres=f.getlist("genres"),
                   cast_names=[c.strip() for c in f.get("cast_names", "").split(",") if c.strip()], is_featured="is_featured" in f,
                   trailer_url=f.get("trailer_url", "").strip() or None,
                   narrator=f.get("narrator", "").strip() or None, kind=f.get("kind", "movie"))
        table = db.table("movies")
        saved = (table.update(row).eq("id", movie_id) if movie_id else table.insert(row)).execute().data[0]
        movie_id = saved["id"]
        old = db.table("movie_links").select("id").eq("movie_id", movie_id).execute().data
        if links:  # add new links before removing old ones, so a failure loses nothing
            db.table("movie_links").insert([l | {"movie_id": movie_id} for l in links]).execute()
        if old:
            db.table("movie_links").delete().in_("id", [o["id"] for o in old]).execute()
        flash("Film saved.")
    except Exception as e:
        flash(f"Not saved: {e}")
    return redirect(url_for("admin"))

@app.post("/admin/<movie_id>/<action>")
@admin_only
def change(db, movie_id, action):
    if action == "delete":
        db.table("movies").delete().eq("id", movie_id).execute()
        flash("Film deleted.")
    elif action == "feature":
        m = db.table("movies").select("is_featured").eq("id", movie_id).single().execute().data
        db.table("movies").update({"is_featured": not m["is_featured"]}).eq("id", movie_id).execute()
        flash("Featured updated.")
    else:
        abort(404)
    return redirect(url_for("admin"))

if __name__ == "__main__":
    app.run(port=5000)
