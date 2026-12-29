import os
from workers import env, wsgi

# app.py reads its settings from os.environ, so copy them there before importing it
for name in ("SUPABASE_URL", "SUPABASE_ANON_KEY", "SECRET_KEY", "CONTACT_EMAIL", "WHATSAPP_URL",
             "INSTAGRAM_URL", "TIKTOK_URL", "X_URL", "YOUTUBE_URL"):
    value = getattr(env, name, None)
    if value:
        os.environ[name] = str(value)

from jinja2 import DictLoader
from app import app
from templates_data import TEMPLATES

app.jinja_env.loader = DictLoader(TEMPLATES)
app.config.update(SESSION_COOKIE_SECURE=True)

def application(environ, start_response):
    # read the secret on every visit: it may not exist yet when the Worker starts up
    key = getattr(environ.get("workers.env"), "SECRET_KEY", None)
    if not key:
        start_response("500 Internal Server Error", [("Content-Type", "text/plain")])
        return [b"SECRET_KEY is not set on this Worker."]
    app.secret_key = str(key)
    return app(environ, start_response)

Default = wsgi.entrypoint(application)
