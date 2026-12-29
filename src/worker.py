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
Default = wsgi.entrypoint(app)
