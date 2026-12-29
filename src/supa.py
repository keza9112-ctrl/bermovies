"""Tiny Supabase REST client: only the calls app.py uses."""
import json, time
from types import SimpleNamespace as NS
from urllib.parse import quote

def _send(method, url, headers, body=None):
    from pyodide.ffi import run_sync
    from workers import fetch
    options = {"method": method, "headers": headers}
    if body is not None:
        options["body"] = body
    res = run_sync(fetch(url, **options))
    text = run_sync(res.text())
    if res.status >= 400:
        raise RuntimeError(f"Supabase error {res.status}: {text}")
    return json.loads(text) if text else []

class Query:
    def __init__(self, client, path):
        self.c, self.path, self.params, self.method, self.body = client, path, [], "GET", None
        self.one, self.prefer = False, ""
    def _add(self, key, value):
        self.params.append(f"{key}={quote(str(value), safe='*(),.')}")
        return self
    def select(self, columns="*"):
        return self._add("select", columns.replace(" ", ""))
    def eq(self, column, value):
        return self._add(column, f"eq.{value}")
    def in_(self, column, values):
        return self._add(column, f"in.({','.join(map(str, values))})")
    def order(self, column, desc=False):
        return self._add("order", f"{column}.{'desc' if desc else 'asc'}")
    def limit(self, n):
        return self._add("limit", n)
    def single(self):
        self.one = True
        return self
    def _write(self, method, data=None, returning="representation"):
        self.method, self.prefer = method, f"return={returning}"
        self.body = None if data is None else json.dumps(data)
        return self
    def insert(self, data, returning="representation"):
        return self._write("POST", data, returning)
    def update(self, data):
        return self._write("PATCH", data)
    def delete(self):
        return self._write("DELETE")
    def execute(self):
        headers = {"apikey": self.c.key, "Content-Type": "application/json"}
        if self.c.token:
            headers["Authorization"] = f"Bearer {self.c.token}"
        if self.prefer:
            headers["Prefer"] = self.prefer
        url = f"{self.c.url}/rest/v1/{self.path}" + ("?" + "&".join(self.params) if self.params else "")
        data = _send(self.method, url, headers, self.body)
        return NS(data=data[0] if self.one else data)

class Client:
    def __init__(self, url, key):
        self.url, self.key, self.token = url.rstrip("/"), key, None
        self.postgrest = NS(auth=lambda token: setattr(self, "token", token))
        self.auth = NS(sign_in_with_password=self._sign_in)
    def table(self, name):
        return Query(self, name)
    def rpc(self, name, args):
        return Query(self, f"rpc/{name}")._write("POST", args)
    def _sign_in(self, credentials):
        d = _send("POST", f"{self.url}/auth/v1/token?grant_type=password",
                  {"apikey": self.key, "Content-Type": "application/json"}, json.dumps(credentials))
        expires = d.get("expires_at") or time.time() + d["expires_in"]
        return NS(session=NS(access_token=d["access_token"], expires_at=expires), user=NS(id=d["user"]["id"]))

def create_client(url, key):
    return Client(url, key)
