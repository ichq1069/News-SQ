from datetime import datetime, timedelta, timezone

import bcrypt
from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.qtb.stb.routers import admin as admin_router


class _Res:
    def __init__(self, iid):
        self.inserted_id = iid


def _match(doc, query):
    for k, v in query.items():
        if isinstance(v, dict):
            if "$ne" in v and doc.get(k) == v["$ne"]:
                return False
            if "$exists" in v:
                continue
            continue
        if doc.get(k) != v:
            return False
    return True


class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction=-1):
        return self

    def skip(self, n):
        self._docs = self._docs[n:]
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class _Coll:
    def __init__(self, docs=None):
        self.docs = list(docs or [])
        self._seq = 500

    def find_one(self, query=None, *a, **k):
        if not query:
            return self.docs[0] if self.docs else None
        for d in self.docs:
            if _match(d, query):
                return d
        return None

    def find(self, query=None, *a, **k):
        if not query:
            return _Cursor(self.docs)
        return _Cursor([d for d in self.docs if _match(d, query)])

    def count_documents(self, query=None):
        if not query:
            return len(self.docs)
        return sum(1 for d in self.docs if _match(d, query))

    def insert_one(self, doc):
        self._seq += 1
        self.docs.append({**doc, "_id": self._seq})
        return _Res(self._seq)

    def update_one(self, query, update, *a, **k):
        for d in self.docs:
            if _match(d, query):
                upd = update or {}
                for path, val in upd.get("$set", {}).items():
                    d[path] = val
                for path in upd.get("$unset", {}):
                    d.pop(path, None)
                for path, val in upd.get("$addToSet", {}).items():
                    arr = d.setdefault(path, [])
                    if val not in arr:
                        arr.append(val)
                return None
        return None

    def delete_one(self, query):
        for i, d in enumerate(self.docs):
            if _match(d, query):
                del self.docs[i]
                return None
        return None

    def delete_many(self, query):
        for d in list(self.docs):
            if _match(d, query):
                self.docs.remove(d)
        return None


def _wire(monkeypatch, role="admin", store=None):
    store = store or {}
    defaults = {"users": [], "invitecodes": [], "notifications": [], "images": [],
                "storagegroups": []}
    defaults.update(store)
    colls = {k: _Coll(v) for k, v in defaults.items()}
    monkeypatch.setattr(admin_router, "get_collection", lambda name: colls[name])
    monkeypatch.setattr(admin_router, "resolve_user_for_request",
                        lambda *a, **k: {"_id": ObjectId("64b000000000000000000001"), "role": role})
    return colls


def _client():
    app = FastAPI()
    app.include_router(admin_router.router, prefix="/api")
    return TestClient(app)


def test_admin_requires_admin(monkeypatch):
    _wire(monkeypatch, role="user")
    r = _client().post("/api/admin/users", json={"page": 1, "limit": 10})
    assert r.status_code == 403


def test_list_users_excludes_password(monkeypatch):
    _wire(monkeypatch, store={"users": [
        {"_id": 1, "username": "alice", "password": "hash"},
        {"_id": 2, "username": "bob", "password": "hash"},
    ]})
    r = _client().post("/api/admin/users", json={"page": 1, "limit": 10, "username": "ali"})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["users"][0]["username"] == "alice"
    assert "password" not in body["users"][0]


def test_delete_founder_forbidden(monkeypatch):
    oid = str(ObjectId("64b0000000000000000000f1"))
    _wire(monkeypatch, store={"users": [{"_id": ObjectId(oid), "founder": True}]})
    r = _client().delete(f"/api/admin/users/{oid}")
    assert r.status_code == 403


def test_delete_user_ok(monkeypatch):
    oid = str(ObjectId("64b0000000000000000000f2"))
    store = _wire(monkeypatch, store={"users": [{"_id": ObjectId(oid), "username": "x"}]})
    r = _client().delete(f"/api/admin/users/{oid}")
    assert r.status_code == 200
    assert store["users"].docs == []


def test_update_user_password_hash(monkeypatch):
    oid = ObjectId("64b0000000000000000000f3")
    store = _wire(monkeypatch, store={"users": [{"_id": oid, "username": "x", "password": "old"}]})
    r = _client().patch(f"/api/admin/users/{oid}", json={"password": "newsecret"})
    assert r.status_code == 200, r.text
    new_hash = store["users"].docs[0]["password"]
    assert bcrypt.checkpw(b"newsecret", new_hash.encode())


def test_update_user_duplicate_username(monkeypatch):
    oid = ObjectId("64b0000000000000000000f4")
    _wire(monkeypatch, store={"users": [
        {"_id": oid, "username": "x"},
        {"_id": ObjectId("64b0000000000000000000f5"), "username": "taken"},
    ]})
    r = _client().patch(f"/api/admin/users/{oid}", json={"username": "taken"})
    assert r.status_code == 400


def test_create_user(monkeypatch):
    store = _wire(monkeypatch)
    r = _client().post("/api/admin/users/create",
                       json={"username": "new", "email": "n@e.com", "password": "pass123"})
    assert r.status_code == 200, r.text
    assert store["users"].docs[0]["username"] == "new"
    assert bcrypt.checkpw(b"pass123", store["users"].docs[0]["password"].encode())


def test_create_user_missing_fields(monkeypatch):
    _wire(monkeypatch)
    r = _client().post("/api/admin/users/create", json={"username": "n"})
    assert r.status_code == 400


def test_search_users(monkeypatch):
    _wire(monkeypatch, store={"users": [
        {"_id": ObjectId("64b0000000000000000000g1".replace("g", "0")), "username": "alice"},
    ]})
    r = _client().post("/api/admin/users/search", json={"username": "ali"})
    assert r.status_code == 200
    assert r.json()["users"][0]["label"] == "alice"


def test_generate_and_list_invite_codes(monkeypatch):
    store = _wire(monkeypatch)
    r = _client().post("/api/admin/invite-codes/generate", json={"count": 2})
    assert r.status_code == 200
    assert len(r.json()["codes"]) == 2
    assert len(store["invitecodes"].docs) == 2
    r2 = _client().post("/api/admin/invite-codes", json={"page": 1, "limit": 10})
    assert r2.status_code == 200
    assert r2.json()["total"] == 2


def test_export_invite_codes(monkeypatch):
    _wire(monkeypatch, store={"invitecodes": [
        {"_id": 1, "code": "ABCD1234", "status": "unused", "createdAt": datetime.now(timezone.utc)},
    ]})
    r = _client().get("/api/admin/invite-codes/export")
    assert r.status_code == 200
    assert "ABCD1234" in r.text
    assert "text/csv" in r.headers["content-type"]


def test_delete_invite_code(monkeypatch):
    oid = str(ObjectId("64b0000000000000000000e1"))
    store = _wire(monkeypatch, store={"invitecodes": [{"_id": ObjectId(oid), "code": "X"}]})
    r = _client().delete(f"/api/admin/invite-codes/{oid}")
    assert r.status_code == 200
    assert store["invitecodes"].docs == []


def test_stats(monkeypatch):
    now = datetime.now(timezone.utc)
    _wire(monkeypatch, store={
        "users": [{"_id": 1, "status": "active"}, {"_id": 2, "status": "active"}],
        "images": [{"_id": 1, "size": 1024, "date": now}],
    })
    r = _client().post("/api/admin/stats")
    assert r.status_code == 200
    body = r.json()
    names = {s["name"]: s["value"] for s in body["stats"]}
    assert names["用户总数"] == 2
    assert names["图片总数"] == 1
    assert names["今日上传"] == 1


def test_notifications_flow(monkeypatch):
    admin_id = ObjectId("64b000000000000000000001")
    _wire(monkeypatch, store={"notifications": [
        {"_id": ObjectId("64b0000000000000000000a1"), "title": "t1", "readBy": [],
         "createdAt": datetime.now(timezone.utc)},
        {"_id": ObjectId("64b0000000000000000000a2"), "title": "t2", "readBy": [admin_id],
         "createdAt": datetime.now(timezone.utc)},
    ]})
    r = _client().get("/api/admin/notifications")
    assert r.status_code == 200
    assert r.json()["total"] == 2
    assert r.json()["unread"] == 1

    r2 = _client().patch("/api/admin/notifications/64b0000000000000000000a1/read")
    assert r2.status_code == 200
    assert r2.json()["unread"] == 0

    r3 = _client().post("/api/admin/notifications/read-all")
    assert r3.status_code == 200
    assert r3.json()["unread"] == 0


def _wire_b(monkeypatch, role="admin", store=None):
    store = store or {}
    defaults = {"users": [], "invitecodes": [], "notifications": [], "images": [],
                "storagegroups": [], "albums": [], "albumfollows": [],
                "albumaccessrequests": [], "duplicateuploads": []}
    defaults.update(store)
    return _wire(monkeypatch, role=role, store=defaults)


def test_albums_list_and_image_count(monkeypatch):
    oid1 = ObjectId("64b0000000000000000000b1")
    uid = ObjectId("64b0000000000000000000b2")
    _wire_b(monkeypatch, store={
        "users": [{"_id": uid, "username": "alice"}],
        "albums": [{"_id": oid1, "name": "旅行", "user": uid, "permission": "public",
                    "createdAt": datetime.now(timezone.utc), "accessPassword": "h"}],
        "images": [{"_id": 1, "album": oid1}, {"_id": 2, "album": oid1}],
    })
    r = _client().post("/api/admin/albums", json={"page": 1, "limit": 10})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["albums"][0]["imageCount"] == 2
    assert body["albums"][0]["user"]["username"] == "alice"
    assert "accessPassword" not in body["albums"][0]


def test_album_create(monkeypatch):
    uid = str(ObjectId("64b0000000000000000000b2"))
    store = _wire_b(monkeypatch, store={"users": [{"_id": ObjectId(uid), "username": "a"}]})
    r = _client().post("/api/admin/albums/new",
                       json={"userId": uid, "name": "新相册", "permission": "public"})
    assert r.status_code == 200, r.text
    assert len(store["albums"].docs) == 1


def test_album_create_bad_permission(monkeypatch):
    uid = str(ObjectId("64b0000000000000000000b2"))
    _wire_b(monkeypatch, store={"users": [{"_id": ObjectId(uid), "username": "a"}]})
    r = _client().post("/api/admin/albums/new",
                       json={"userId": uid, "name": "x", "permission": "weird"})
    assert r.status_code == 400


def test_album_update_private_clears_follows(monkeypatch):
    aid = ObjectId("64b0000000000000000000c1")
    store = _wire_b(monkeypatch, store={
        "albums": [{"_id": aid, "name": "a", "permission": "public", "followerCount": 5}],
    })
    r = _client().put(f"/api/admin/albums/{aid}", json={"permission": "private"})
    assert r.status_code == 200, r.text
    assert store["albums"].docs[0]["followerCount"] == 0


def test_album_delete_nulls_images(monkeypatch):
    aid = ObjectId("64b0000000000000000000c2")
    store = _wire_b(monkeypatch, store={
        "albums": [{"_id": aid, "name": "a"}],
        "images": [{"_id": 1, "album": aid}],
    })
    r = _client().delete(f"/api/admin/albums/{aid}")
    assert r.status_code == 200
    assert store["albums"].docs == []
    assert store["images"].docs[0]["album"] is None


def test_whitelist_members(monkeypatch):
    m1 = ObjectId("64b0000000000000000000d1")
    _wire_b(monkeypatch, store={
        "users": [{"_id": m1, "username": "mem"}],
        "albums": [{"_id": ObjectId("64b0000000000000000000d2"), "name": "A", "whitelist": [m1]},
                   {"_id": ObjectId("64b0000000000000000000d3"), "name": "B", "whitelist": [m1]}],
    })
    r = _client().get("/api/admin/whitelist-members")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["members"][0]["albumCount"] == 2


def test_review_summary(monkeypatch):
    _wire_b(monkeypatch, store={
        "images": [
            {"_id": 1, "status": "pending", "uploaderEmail": "t@e.com"},
            {"_id": 2, "status": "pending"},
        ],
        "albumaccessrequests": [{"_id": 1, "status": "pending"}],
        "notifications": [{"_id": 1, "readBy": []}],
    })
    r = _client().get("/api/admin/review-summary")
    assert r.status_code == 200
    body = r.json()
    assert body["touristPending"] == 1
    assert body["accessPending"] == 1
    assert body["unread"] == 1


def test_tourist_uploads(monkeypatch):
    iid = ObjectId("64b0000000000000000000d9")
    _wire_b(monkeypatch, store={
        "images": [
            {"_id": iid, "status": "pending", "uploaderEmail": "t@e.com", "createdAt": datetime.now(timezone.utc)},
            {"_id": ObjectId("64b0000000000000000000da"), "status": "approved", "uploaderEmail": "u@e.com"},
        ],
    })
    r = _client().get("/api/admin/tourist-uploads?status=pending")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["images"][0]["_id"] == str(iid)


def test_duplicate_upload_decision_join(monkeypatch):
    img_id = ObjectId("64b0000000000000000000e1")
    alb_id = ObjectId("64b0000000000000000000e2")
    req_id = ObjectId("64b0000000000000000000e3")
    store = _wire_b(monkeypatch, store={
        "duplicateuploads": [{"_id": req_id, "image": img_id, "targetAlbum": alb_id, "status": "pending"}],
        "images": [{"_id": img_id, "status": "approved", "album": None}],
        "albums": [{"_id": alb_id, "name": "T"}],
    })
    r = _client().post(f"/api/admin/duplicate-uploads/{req_id}/decision", json={"action": "join"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "joined"
    assert store["images"].docs[0]["album"] == alb_id


def test_duplicate_upload_decision_requires_approved(monkeypatch):
    img_id = ObjectId("64b0000000000000000000e1")
    alb_id = ObjectId("64b0000000000000000000e2")
    req_id = ObjectId("64b0000000000000000000e3")
    _wire_b(monkeypatch, store={
        "duplicateuploads": [{"_id": req_id, "image": img_id, "targetAlbum": alb_id, "status": "pending"}],
        "images": [{"_id": img_id, "status": "pending"}],
        "albums": [{"_id": alb_id, "name": "T"}],
    })
    r = _client().post(f"/api/admin/duplicate-uploads/{req_id}/decision", json={"action": "join"})
    assert r.status_code == 400


def test_access_requests(monkeypatch):
    uid = ObjectId("64b0000000000000000000f1")
    _wire_b(monkeypatch, store={
        "users": [{"_id": uid, "username": "u", "avatar": None}],
        "albums": [{"_id": ObjectId("64b0000000000000000000f2"), "name": "A"}],
        "albumaccessrequests": [
            {"_id": 1, "status": "pending", "user": uid, "album": ObjectId("64b0000000000000000000f2")},
        ],
    })
    r = _client().get("/api/admin/access-requests")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["requests"][0]["user"]["username"] == "u"


# ===== 批次 C：admin images 管理 =====

def _img(oid, **kw):
    base = {"_id": oid, "name": "n", "filename": "f.jpg", "md5": "a" * 32,
            "type": "local", "tags": [], "date": 100, "size": 10,
            "album": None, "user": None, "status": "approved"}
    base.update(kw)
    return base


def test_admin_images_list_filters_and_populates(monkeypatch):
    uid = ObjectId("64b0000000000000000000a1")
    aid = ObjectId("64b0000000000000000000a2")
    _wire_b(monkeypatch, store={
        "users": [{"_id": uid, "username": "alice"}],
        "albums": [{"_id": aid, "name": "A", "permission": "public"}],
        "images": [
            _img(ObjectId("64b0000000000000000000a3"), user=uid, album=aid, name="cat", date=200),
            _img(ObjectId("64b0000000000000000000a4"), name="dog", date=100),
        ],
    })
    r = _client().post("/api/admin/images", json={"page": 1, "limit": 10})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2
    assert body["images"][0]["name"] == "cat"
    assert body["images"][0]["user"]["username"] == "alice"
    assert body["images"][0]["album"]["name"] == "A"


def test_admin_images_search(monkeypatch):
    _wire_b(monkeypatch, store={"images": [
        _img(ObjectId("64b0000000000000000000a5"), name="Sunset", date=1),
        _img(ObjectId("64b0000000000000000000a6"), name="moon", date=2),
    ]})
    r = _client().post("/api/admin/images", json={"page": 1, "limit": 10, "searchQuery": "sun"})
    body = r.json()
    assert body["total"] == 1
    assert body["images"][0]["name"] == "Sunset"


def test_admin_images_username_not_found(monkeypatch):
    _wire_b(monkeypatch, store={"images": [_img(ObjectId("64b0000000000000000000a7"))]})
    r = _client().post("/api/admin/images", json={"page": 1, "limit": 10, "username": "ghost"})
    assert r.status_code == 200
    assert r.json()["total"] == 0


def test_admin_check_md5(monkeypatch):
    _wire_b(monkeypatch, store={"images": [_img(ObjectId("64b0000000000000000000b5"), md5="c" * 32)]})
    r = _client().post("/api/admin/images/check-md5", json={"md5": "C" * 32})
    assert r.status_code == 200
    assert r.json()["exists"] is True


def test_admin_check_md5_bad_format(monkeypatch):
    _wire_b(monkeypatch)
    r = _client().post("/api/admin/images/check-md5", json={"md5": "xyz"})
    assert r.status_code == 400


def test_admin_facets(monkeypatch):
    _wire_b(monkeypatch, store={
        "albums": [{"_id": ObjectId("64b0000000000000000000c5"), "name": "Z"}],
        "images": [_img(ObjectId("64b0000000000000000000c6"), tags=["a", "b"], type="local"),
                   _img(ObjectId("64b0000000000000000000c7"), tags=["b"], type="cloud")],
    })
    r = _client().post("/api/admin/images/facets", json={})
    body = r.json()
    assert body["tags"] == ["a", "b"]
    assert set(body["types"]) == {"local", "cloud"}
    assert body["albums"][0]["name"] == "Z"


def test_admin_export_links(monkeypatch):
    _wire_b(monkeypatch, store={
        "configs": [{"site": {"url": "https://site.example"}}],
        "images": [_img(ObjectId("64b0000000000000000000d5"), url="/u/1.jpg", name="照片")],
    })
    r = _client().post("/api/admin/images/export-links", json={})
    assert r.status_code == 200
    assert "text/csv" in r.headers["content-type"]
    assert "\ufeff" in r.text
    assert "https://site.example/u/1.jpg" in r.text
    assert "照片" in r.text


def test_admin_export_links_no_site_url(monkeypatch):
    _wire_b(monkeypatch, store={
        "configs": [{}],
        "images": [_img(ObjectId("64b0000000000000000000d6"), url="/u/1.jpg")],
    })
    r = _client().post("/api/admin/images/export-links", json={})
    assert r.status_code == 200
    assert r.headers.get("x-export-warning") == "site-url-missing"


def test_admin_patch_image_tags(monkeypatch):
    iid = ObjectId("64b0000000000000000000e5")
    store = _wire_b(monkeypatch, store={"images": [_img(iid, tags=[])]})
    r = _client().patch(f"/api/admin/images/{iid}", json={"tags": ["a", "a", "b"], "remarks": "hi"})
    assert r.status_code == 200, r.text
    assert store["images"].docs[0]["tags"] == ["a", "b"]
    assert store["images"].docs[0]["remarks"] == "hi"


def test_admin_patch_image_empty(monkeypatch):
    iid = ObjectId("64b0000000000000000000e6")
    _wire_b(monkeypatch, store={"images": [_img(iid)]})
    r = _client().patch(f"/api/admin/images/{iid}", json={"name": "x"})
    assert r.status_code == 400


def test_admin_publish(monkeypatch):
    aid = ObjectId("64b0000000000000000000f5")
    i1 = ObjectId("64b0000000000000000000f6")
    i2 = ObjectId("64b0000000000000000000f7")
    store = _wire_b(monkeypatch, store={
        "images": [_img(i1, album=aid), _img(i2, album=None)],
    })
    r = _client().post("/api/admin/images/publish",
                       json={"albumId": str(aid), "ids": [str(i1), str(i2)], "publishAt": "2026-01-02T03:04:05"})
    assert r.status_code == 200, r.text
    assert r.json()["affected"] == 1


def test_admin_album_check(monkeypatch):
    aid = ObjectId("64b0000000000000000000a9")
    i1 = ObjectId("64b0000000000000000000aa")
    i2 = ObjectId("64b0000000000000000000ab")
    _wire_b(monkeypatch, store={
        "images": [_img(i1, album=aid), _img(i2, album=None)],
    })
    r = _client().post("/api/admin/images/album-check",
                       json={"albumId": str(aid), "ids": [str(i1), str(i2)]})
    assert r.status_code == 200
    assert r.json()["ids"] == [str(i1)]


def test_admin_batch_move(monkeypatch):
    aid = ObjectId("64b0000000000000000000bf")
    i1 = ObjectId("64b0000000000000000000b0")
    store = _wire_b(monkeypatch, store={
        "albums": [{"_id": aid, "name": "T"}],
        "images": [_img(i1, album=None)],
    })
    r = _client().post("/api/admin/images/batch",
                       json={"action": "move", "ids": [str(i1)], "targetAlbumId": str(aid)})
    assert r.status_code == 200, r.text
    assert r.json()["affected"] == 1
    assert store["images"].docs[0]["album"] == aid


def test_admin_batch_public(monkeypatch):
    i1 = ObjectId("64b0000000000000000000b3")
    store = _wire_b(monkeypatch, store={"images": [_img(i1, isPublic=False)]})
    r = _client().post("/api/admin/images/batch", json={"action": "public", "ids": [str(i1)]})
    assert r.status_code == 200
    assert store["images"].docs[0]["isPublic"] is True


def test_admin_batch_invalid_action(monkeypatch):
    _wire_b(monkeypatch)
    r = _client().post("/api/admin/images/batch", json={"action": "weird", "ids": [str(ObjectId())]})
    assert r.status_code == 400


def test_admin_batch_delete(monkeypatch):
    i1 = ObjectId("64b0000000000000000000b4")
    store = _wire_b(monkeypatch, store={"images": [_img(i1)]})
    import backend.app.qtb.stb.delete_image as di
    monkeypatch.setattr(di, "get_collection", lambda name: store.get(name) or _Coll())
    monkeypatch.setattr(di, "resolve_storage_for_image", lambda info: {"type": "cloud"})
    r = _client().post("/api/admin/images/batch", json={"action": "delete", "ids": [str(i1)]})
    assert r.status_code == 200
    assert r.json()["affected"] == 1
    assert store["images"].docs == []


def test_admin_upcoming(monkeypatch):
    aid = ObjectId("64b0000000000000000000bb")
    now = datetime.now(timezone.utc)
    _wire_b(monkeypatch, store={
        "images": [
            _img(ObjectId("64b0000000000000000000bc"), album=aid, status="approved",
                 publishAt=now + timedelta(days=3)),
            _img(ObjectId("64b0000000000000000000bd"), album=aid, status="pending",
                 publishAt=now + timedelta(days=3)),
        ],
    })
    r = _client().post("/api/admin/images/upcoming",
                       json={"albumId": str(aid), "dateMode": "same_day_only", "days": 14})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 1


# ===== 批次 D：agents / model-configs / link / source-meta =====

def _wire_d(monkeypatch, role="admin", store=None):
    store = store or {}
    defaults = {"users": [], "agents": [], "chathistories": [], "modelconfigs": [],
                "linkentries": [], "linkschedules": [], "images": [], "albums": [],
                "configs": []}
    defaults.update(store)
    colls = {k: _Coll(v) for k, v in defaults.items()}
    monkeypatch.setattr(admin_router, "get_collection",
                        lambda name: colls.get(name) or _Coll())
    monkeypatch.setattr(admin_router, "resolve_user_for_request",
                        lambda *a, **k: {"_id": ObjectId("64b000000000000000000001"), "role": role})
    return colls


def test_agent_create_and_list(monkeypatch):
    colls = _wire_d(monkeypatch)
    r = _client().post("/api/admin/agents",
                       json={"name": "alice-bot", "skills": ["ocr"], "apiConfig": {"apiKey": "secret123"}})
    assert r.status_code == 201, r.text
    assert colls["agents"].docs[0]["apiConfig"]["apiKey"] != "secret123"
    r2 = _client().get("/api/admin/agents")
    assert r2.status_code == 200
    assert r2.json()["total"] == 1


def test_agent_create_invalid_skill(monkeypatch):
    _wire_d(monkeypatch)
    r = _client().post("/api/admin/agents", json={"name": "x", "skills": ["nope"]})
    assert r.status_code == 400


def test_agent_create_duplicate(monkeypatch):
    _wire_d(monkeypatch, store={"agents": [{"_id": ObjectId("64b0000000000000000000a1"),
                                            "name": "dup", "deletedAt": None}]})
    r = _client().post("/api/admin/agents", json={"name": "dup", "skills": ["ocr"]})
    assert r.status_code == 409


def test_agent_detail_masks_key(monkeypatch):
    from backend.app.qtb.stb.crypto import encrypt_secret
    aid = ObjectId("64b0000000000000000000a2")
    _wire_d(monkeypatch, store={"agents": [{"_id": aid, "name": "b", "skills": ["ocr"],
                                            "apiConfig": {"apiKey": encrypt_secret("topsecretkey")},
                                            "enabled": True, "deletedAt": None}]})
    r = _client().get(f"/api/admin/agents/{aid}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["apiConfig"]["apiKey"] == ""
    assert body["apiConfig"]["apiKeyMasked"] != "topsecretkey"


def test_agent_soft_delete(monkeypatch):
    aid = ObjectId("64b0000000000000000000a3")
    colls = _wire_d(monkeypatch, store={"agents": [{"_id": aid, "name": "b", "skills": ["ocr"],
                                                    "deletedAt": None}]})
    r = _client().delete(f"/api/admin/agents/{aid}")
    assert r.status_code == 200
    assert colls["agents"].docs[0]["deletedAt"] is not None
    r2 = _client().get("/api/admin/agents")
    assert r2.json()["total"] == 0


def test_model_config_create(monkeypatch):
    colls = _wire_d(monkeypatch)
    r = _client().post("/api/admin/model-configs",
                       json={"name": "gpt", "endpoint": "https://api.example.com/v1",
                             "modelId": "gpt-4o", "apiKey": "sk-123"})
    assert r.status_code == 201, r.text
    assert r.json()["apiKeyMasked"] != "sk-123"
    assert "apiKeyEnc" not in r.json()
    assert colls["modelconfigs"].docs[0]["apiKeyEnc"] != "sk-123"


def test_model_config_bad_endpoint(monkeypatch):
    _wire_d(monkeypatch)
    r = _client().post("/api/admin/model-configs",
                       json={"name": "g", "endpoint": "ftp://x", "modelId": "m"})
    assert r.status_code == 400


def test_link_entries_list_and_filter(monkeypatch):
    _wire_d(monkeypatch, store={"linkentries": [
        {"_id": ObjectId("64b0000000000000000000b1"), "url": "http://a", "title": "A", "status": "imported",
         "createdAt": datetime.now(timezone.utc)},
        {"_id": ObjectId("64b0000000000000000000b2"), "url": "http://b", "title": "B", "status": "unimported"},
    ]})
    r = _client().get("/api/admin/link-entries?status=imported")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["entries"][0]["title"] == "A"


def test_link_entry_delete(monkeypatch):
    eid = ObjectId("64b0000000000000000000b3")
    colls = _wire_d(monkeypatch, store={"linkentries": [{"_id": eid, "url": "http://a"}]})
    r = _client().delete(f"/api/admin/link-entries/{eid}")
    assert r.status_code == 200
    assert colls["linkentries"].docs == []


def test_link_schedule_create_validates_url(monkeypatch):
    _wire_d(monkeypatch)
    r = _client().post("/api/admin/link-schedules", json={"url": "notaurl"})
    assert r.status_code == 400


def test_link_schedule_create_ok(monkeypatch):
    colls = _wire_d(monkeypatch)
    r = _client().post("/api/admin/link-schedules",
                       json={"url": "https://list.example.com", "pageFrom": 1, "pageTo": 3})
    assert r.status_code == 201, r.text
    assert len(colls["linkschedules"].docs) == 1


def test_source_meta_update(monkeypatch):
    aid = ObjectId("64b0000000000000000000c1")
    iid = ObjectId("64b0000000000000000000c2")
    colls = _wire_d(monkeypatch, store={"images": [{"_id": iid, "album": aid}]})
    r = _client().post(f"/api/admin/albums/{aid}/images/{iid}/source-meta",
                       json={"platform": "xhs", "sourceIndex": 2})
    assert r.status_code == 200, r.text
    assert colls["images"].docs[0]["platform"] == "xhs"
    assert colls["images"].docs[0]["sourceIndex"] == 2


def test_source_meta_wrong_album(monkeypatch):
    aid = ObjectId("64b0000000000000000000c3")
    iid = ObjectId("64b0000000000000000000c4")
    _wire_d(monkeypatch, store={"images": [{"_id": iid, "album": ObjectId()}]})
    r = _client().post(f"/api/admin/albums/{aid}/images/{iid}/source-meta",
                       json={"platform": "xhs"})
    assert r.status_code == 404


def test_telegram_original_set_and_get(monkeypatch):
    aid = ObjectId("64b0000000000000000000d1")
    iid = ObjectId("64b0000000000000000000d2")
    colls = _wire_d(monkeypatch, store={"images": [{"_id": iid, "album": aid}]})
    r = _client().post(f"/api/admin/albums/{aid}/images/{iid}/telegram-original",
                       json={"fileId": "file_abc", "size": 1234})
    assert r.status_code == 200, r.text
    assert colls["images"].docs[0]["telegramOriginalFileId"] == "file_abc"
    g = _client().get(f"/api/admin/albums/{aid}/images/{iid}/telegram-original")
    assert g.status_code == 200
    assert g.json()["original"]["telegramOriginalFileId"] == "file_abc"


def test_images_origin_meta_batch(monkeypatch):
    iid = ObjectId("64b0000000000000000000e1")
    _wire_d(monkeypatch, store={"images": [{
        "_id": iid,
        "originUrl": "https://stbfile.wo58.cn/xhs/xhs-asset-u3-e1641d01220242e2aa36ca692fba3fd4.webp",
        "sourceImageId": "1040g3k83202hbvoq2iog5p0dad1aafmmev9075g",
        "sourcePageUrl": "https://www.xiaohongshu.com/explore/981",
        "platform": "xhs",
    }]})
    r = _client().post("/api/admin/images/origin-meta", json={"ids": [str(iid), "bad-id"]})
    assert r.status_code == 200, r.text
    item = r.json()["items"][str(iid)]
    assert item["originUrl"].startswith("https://stbfile.wo58.cn/xhs/")
    assert item["sourceImageId"] == "1040g3k83202hbvoq2iog5p0dad1aafmmev9075g"
    assert item["sourcePageUrl"].endswith("/981")
    assert item["platform"] == "xhs"


def test_images_origin_meta_empty_ids(monkeypatch):
    _wire_d(monkeypatch)
    r = _client().post("/api/admin/images/origin-meta", json={"ids": []})
    assert r.status_code == 200
    assert r.json() == {"items": {}}


def test_telegram_original_missing_fileid(monkeypatch):
    aid = ObjectId("64b0000000000000000000d3")
    iid = ObjectId("64b0000000000000000000d4")
    _wire_d(monkeypatch, store={"images": [{"_id": iid, "album": aid}]})
    r = _client().post(f"/api/admin/albums/{aid}/images/{iid}/telegram-original", json={})
    assert r.status_code == 400


def test_external_stubs_501(monkeypatch):
    _wire_d(monkeypatch)
    c = _client()
    assert c.get("/api/admin/mini-channels").status_code == 501
    assert c.post("/api/admin/smtp/test", json={}).status_code == 501
    assert c.get("/api/admin/notion/gallery").status_code == 501
    assert c.get("/api/admin/zip-imports").status_code == 501
    assert c.get("/api/admin/import-batch").status_code == 501
