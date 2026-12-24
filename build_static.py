"""Netlify build: save the public pages of the Flask app in app.py as static files.

Netlify can't run a Python server for visitors, so each public page is rendered once at
build time. The admin area and view counting need the live app and are left out.

Usage: python build_static.py [output folder, default "dist"]
"""
import re, shutil, sys
from pathlib import Path

import app as site

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "dist").resolve()
ADMIN_LINK = re.compile(r'<a href="/admin"[^>]*>.*?</a>', re.S)
# app.py fills the search box from ?q= on the server; a static page has to do it in the browser.
SEARCH = '<script>document.getElementById("q").value = new URLSearchParams(location.search).get("q") || "";</script>'


def save(url, path=None, seen=None):
    """Render `url` with the app and save it so that Netlify serves it at `path`."""
    path = path or url
    folder = (OUT / path.strip("/")).resolve()
    if re.search(r"[#?]", path) or not folder.is_relative_to(OUT):
        print(f"Skipped {path!r}: Netlify can't publish a file with this name")
        return
    client = site.app.test_client()
    if seen:  # already "seen", so building the page doesn't add a view in the database
        with client.session_transaction() as session:
            session["seen"] = [seen]
    base, _, query = url.partition("?")
    res = client.get(base, query_string=query)
    if res.status_code != 200:
        sys.exit(f"Build failed: {url} returned {res.status_code}")
    html = ADMIN_LINK.sub("", res.get_data(as_text=True))
    html = html.replace("</header>", "</header>" + SEARCH, 1)
    if seen:  # ?server=N picks a stream on the server; link to a saved page for each one instead
        html = re.sub(r'href="\?server=(\d+)"', rf'href="/movie/{seen}/\1/"', html)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(html, encoding="utf-8")


site.app.testing = True  # show the real error in the build log instead of a 500 page
movies = site.all_movies()
site.all_movies = lambda: movies  # load the films once, not once per page

shutil.rmtree(OUT, ignore_errors=True)
shutil.copytree(site.app.static_folder, OUT / "static")

for url in ["/", "/movies", "/series", "/narrators", "/page/about", "/page/guide", "/page/contact", "/page/copyright"]:
    save(url)
for name in {m["narrator"] for m in movies if m["narrator"]}:
    save(f"/narrators/{name}")
for m in movies:
    url = f"/movie/{m['id']}"
    save(url, seen=m["id"])
    streams = [l for l in m["movie_links"] if l["link_type"] == "stream" and site.valid_url(l["url"])]
    for n in range(len(streams)):
        save(f"{url}?server={n}", f"{url}/{n}", seen=m["id"])

print(f"Saved {len(list(OUT.rglob('index.html')))} pages for {len(movies)} films to {OUT}")
