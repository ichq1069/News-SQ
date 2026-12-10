import os

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb.routers import oauth as oauth_router


class _Res:
    def __init__(self, iid):
        self.inserted_id = iid


class _Coll:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def find_one(self, query=None, *a, **k):
        if not query:
            return self.docs[0] if self.docs else None
        for d in self.docs:
            if _match(d, query):
                return d
        return None

    def update_one(self, query, update, *a, **k):
        for d in self.docs:
            if _match(d, query):
                for path, val in (update or {}).get("$set", {}).items():
                    _set_path(d, path, val)
                for path in (update or {}).get("$unset", {}):
                    _unset_path(d, path)
                return None
        return None


def _match(doc, query):
    for key, val in query.items():
        if "." in key:
            if _get_path(doc, key) != val:
                return False
        elif doc.get(key) != val:
            return False
    return True


def _get_path(doc, path):
    cur = doc
    for p in path.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def _set_path(doc, path, val):
    parts = path.split(".")
    cur = doc
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = val


def _unset_path(doc, path):
    parts = path.split(".")
    cur = doc
    for p in parts[:-1]:
        if not isinstance(cur, dict) or p not in cur:
            return
        cur = cur[p]
    cur.pop(parts[-1], None)


def _wire(monkeypatch, conf, users=None):
    store = {"configs": _Coll([conf]), "users": _Coll(users or [])}
    monkeypatch.setattr(oauth_router, "get_collection", lambda name: store[name])
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    return store


def _client(follow_redirects=False):
    app = FastAPI()
    app.include_router(oauth_router.router)
    return TestClient(app, follow_redirects=follow_redirects)


def _conf(**oauth_over):
    g = {"enabled": True, "clientId": "cid", "clientSecret": "sec",
         "callbackUrl": "/oauth/github/callback"}
    return {"site": {"url": "https://ex.com"}, "oauth": {"enabled": True, "github": g}}


def test_oauth_disabled(monkeypatch):
    conf = _conf()
    conf["oauth"]["enabled"] = False
    _wire(monkeypatch, conf)
    r = _client().get("/oauth/github")
    assert r.status_code == 400


def test_oauth_start_redirect(monkeypatch):
    _wire(monkeypatch, _conf())
    r = _client().get("/oauth/github?redirectUrl=/home")
    assert r.status_code == 302
    assert "github.com/login/oauth/authorize" in r.headers["location"]
    assert "client_id=cid" in r.headers["location"]


def test_oauth_unsupported(monkeypatch):
    _wire(monkeypatch, _conf())
    r = _client().get("/oauth/weibo")
    assert r.status_code == 400


def test_callback_login_existing(monkeypatch):
    uid = ObjectId("64b000000000000000000011")
    user = {"_id": uid, "role": "user", "oauth": {"github": {"id": "gh1"}}}
    _wire(monkeypatch, _conf(), [user])
    monkeypatch.setattr(oauth_router, "_fetch_profile",
                        lambda c, p, code: {"id": "gh1", "username": "u", "email": "e", "accessToken": "t"})
    r = _client().get("/oauth/github/callback?code=abc&state=/home")
    assert r.status_code == 302
    loc = r.headers["location"]
    assert loc.startswith("/home") and "token=" in loc


def test_callback_need_register(monkeypatch):
    _wire(monkeypatch, _conf(), [])
    monkeypatch.setattr(oauth_router, "_fetch_profile",
                        lambda c, p, code: {"id": "new", "username": "u", "email": "x@y.z", "accessToken": "t"})
    r = _client().get("/oauth/github/callback?code=abc")
    assert r.status_code == 302
    assert r.headers["location"].startswith("/register")


def test_bind_flow(monkeypatch):
    uid = ObjectId("64b000000000000000000011")
    user = {"_id": uid, "role": "user", "oauth": {}}
    _wire(monkeypatch, _conf(), [user])
    client = _client()
    r = client.post("/oauth/bind", json={"type": "github", "userId": str(uid), "redirectUrl": "/me"})
    assert r.status_code == 200, r.text
    auth_url = r.json()["authUrl"]
    assert "bindToken=" in auth_url
    bind_token = auth_url.split("bindToken=")[1]

    monkeypatch.setattr(oauth_router, "_fetch_profile",
                        lambda c, p, code: {"id": "gh2", "username": "u2", "email": "e", "accessToken": "t"})
    r2 = client.get(f"/oauth/github/callback?code=abc&state={bind_token}")
    assert r2.status_code == 302
    assert r2.headers["location"] == "/me"
    assert user["oauth"]["github"]["id"] == "gh2"


def test_unbind(monkeypatch):
    uid = ObjectId("64b000000000000000000011")
    user = {"_id": uid, "role": "user", "oauth": {"github": {"id": "gh1"}}}
    _wire(monkeypatch, _conf(), [user])
    r = _client().post("/oauth/unbind", json={"type": "github", "userId": str(uid)})
    assert r.status_code == 200
    assert "github" not in user["oauth"]


def test_bind_missing_user(monkeypatch):
    _wire(monkeypatch, _conf(), [])
    r = _client().post("/oauth/bind", json={"type": "github", "userId": "64b0000000000000000000ff"})
    assert r.status_code == 404
