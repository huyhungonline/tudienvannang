"""End-to-end test of register -> welcome mail -> login -> Pro upgrade -> upgrade mail.

The database is replaced by a tiny in-memory fake and SMTP is captured, so no
external service is needed. Run from backend-python:  python -m unittest discover -s tests
"""
import datetime
import os
import sys
import unittest
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncpg
from fastapi import FastAPI
from fastapi.testclient import TestClient

import db
from routes import admin, auth
from services import auth_service, email_service

PASSWORD = "Abcdef12"


class FakeDB:
    """Understands only the SQL statements used by the auth and admin user routes."""

    def __init__(self):
        self.users: dict[uuid.UUID, dict] = {}
        self.race_on_insert = False  # simulate a concurrent duplicate insert

    def add_user(self, email, password_hash="x", is_admin=False, is_vip=False):
        uid = uuid.uuid4()
        self.users[uid] = {
            "id": uid, "email": email, "password_hash": password_hash,
            "is_admin": is_admin, "is_vip": is_vip,
            "created_at": datetime.datetime.now(datetime.timezone.utc),
        }
        return uid

    def _by_email(self, email, lower):
        for u in self.users.values():
            if (u["email"].lower() if lower else u["email"]) == email:
                return u
        return None

    async def query_one(self, sql, *args):
        sql = " ".join(sql.split())
        if sql.startswith("SELECT id FROM users WHERE lower(email) = $1"):
            u = self._by_email(args[0], True)
            return {"id": u["id"]} if u else None
        if sql.startswith("SELECT id FROM users WHERE email = $1 AND id != $2"):
            u = self._by_email(args[0], False)
            return {"id": u["id"]} if u and u["id"] != args[1] else None
        if sql.startswith("SELECT id FROM users WHERE id = $1"):
            return {"id": args[0]} if args[0] in self.users else None
        if sql.startswith("SELECT is_admin FROM users WHERE id = $1"):
            u = self.users.get(args[0])
            return {"is_admin": u["is_admin"]} if u else None
        if sql.startswith("SELECT id, email, password_hash"):
            u = self._by_email(args[0], True)
            return dict(u) if u else None
        if sql.startswith("INSERT INTO users (email, password_hash) VALUES"):
            if self.race_on_insert or self._by_email(args[0], False):
                raise asyncpg.UniqueViolationError("duplicate key")
            return dict(self.users[self.add_user(args[0], args[1])])
        if sql.startswith("UPDATE users SET is_vip = TRUE"):
            u = self.users.get(args[0])
            if u and u["is_vip"] is not True:
                u["is_vip"] = True
                return {"email": u["email"]}
            return None
        raise AssertionError(f"unexpected query_one: {sql}")

    async def execute(self, sql, *args):
        sql = " ".join(sql.split())
        if sql.startswith("UPDATE users SET is_vip = $1 WHERE id = $2"):
            self.users[args[1]]["is_vip"] = args[0]
            return "UPDATE 1"
        raise AssertionError(f"unexpected execute: {sql}")


class AccountFlowTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeDB()
        self.sent: list[dict] = []
        self._saved = (db.query_one, db.execute, email_service.send_email, auth_service.RECAPTCHA_SECRET_KEY)
        db.query_one, db.execute = self.fake.query_one, self.fake.execute
        auth_service.RECAPTCHA_SECRET_KEY = ""  # captcha disabled

        def capture(to, subject, body, html=None):
            self.sent.append({"to": to, "subject": subject, "body": body, "html": html})
            return True

        email_service.send_email = capture

        app = FastAPI()
        app.include_router(auth.router)
        app.include_router(admin.router)
        self.client = TestClient(app)

        self.admin_id = self.fake.add_user("admin@example.com", is_admin=True)
        self.admin_headers = {"Authorization": "Bearer " + auth_service._create_token(str(self.admin_id))}

    def tearDown(self):
        db.query_one, db.execute, email_service.send_email, auth_service.RECAPTCHA_SECRET_KEY = self._saved

    def register(self, email, password=PASSWORD):
        return self.client.post("/api/auth/register", json={"email": email, "password": password, "captchaToken": "t"})

    def login(self, email, password=PASSWORD):
        return self.client.post("/api/auth/login", json={"email": email, "password": password, "captchaToken": "t"})

    # --- registration -------------------------------------------------
    def test_register_sends_welcome_mail_without_password(self):
        r = self.register("new@example.com")
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertEqual(body["user"]["email"], "new@example.com")
        self.assertFalse(body["user"]["isVip"])
        self.assertTrue(body["token"])

        self.assertEqual(len(self.sent), 1)
        mail = self.sent[0]
        self.assertEqual(mail["to"], "new@example.com")
        self.assertIn("ご登録", mail["subject"])
        self.assertNotIn(PASSWORD, mail["body"])
        self.assertNotIn(PASSWORD, mail["html"])

    def test_register_normalizes_email(self):
        r = self.register("  Mixed.Case@Example.COM ")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["user"]["email"], "mixed.case@example.com")
        self.assertEqual(self.sent[0]["to"], "mixed.case@example.com")

    def test_register_rejects_duplicate_case_insensitively_and_sends_no_mail(self):
        self.assertEqual(self.register("dup@example.com").status_code, 201)
        self.sent.clear()
        r = self.register("DUP@example.com")
        self.assertEqual(r.status_code, 400)
        self.assertIn("already", r.json()["detail"])
        self.assertEqual(self.sent, [])

    def test_register_concurrent_duplicate_returns_400_not_500(self):
        self.fake.race_on_insert = True
        r = self.register("race@example.com")
        self.assertEqual(r.status_code, 400)
        self.assertIn("already", r.json()["detail"])
        self.assertEqual(self.sent, [])

    def test_register_validation_errors_send_no_mail(self):
        self.assertEqual(self.register("not-an-email").status_code, 400)
        self.assertEqual(self.register("ok@example.com", "short").status_code, 400)
        self.assertEqual(self.register("ok@example.com", "alllowercase1").status_code, 400)
        self.assertEqual(self.sent, [])

    def test_register_succeeds_even_if_mail_fails(self):
        email_service.send_email = lambda *a, **k: False
        self.assertEqual(self.register("nomail@example.com").status_code, 201)

    # --- login ----------------------------------------------------------
    def test_login_after_register_is_case_insensitive(self):
        self.register("login@example.com")
        for email in ("login@example.com", "LOGIN@Example.com", " login@example.com "):
            r = self.login(email)
            self.assertEqual(r.status_code, 200, email)
            self.assertTrue(r.json()["token"])

    def test_login_wrong_password_and_unknown_user(self):
        self.register("login@example.com")
        self.assertEqual(self.login("login@example.com", "Wrongpass1").status_code, 401)
        self.assertEqual(self.login("ghost@example.com").status_code, 401)

    def test_legacy_mixed_case_account_can_still_login(self):
        self.fake.add_user("Legacy@Example.com", password_hash=auth_service._hash_password(PASSWORD))
        self.assertEqual(self.login("legacy@example.com").status_code, 200)

    # --- Pro upgrade -----------------------------------------------------
    def upgrade(self, user_id, headers=None, is_vip=True):
        return self.client.put(
            f"/api/admin/users/{user_id}", json={"isVip": is_vip},
            headers=headers if headers is not None else self.admin_headers,
        )

    def test_full_flow_register_login_upgrade(self):
        user = self.register("flow@example.com").json()["user"]
        uid = user["id"]
        self.assertEqual(len(self.sent), 1)  # welcome mail

        self.assertFalse(self.login("flow@example.com").json()["user"]["isVip"])

        self.assertEqual(self.upgrade(uid).status_code, 200)
        self.assertEqual(len(self.sent), 2)
        mail = self.sent[1]
        self.assertEqual(mail["to"], "flow@example.com")
        self.assertIn("Pro", mail["subject"])
        self.assertIn("flow@example.com", mail["body"])

        # Next login reflects the Pro status.
        self.assertTrue(self.login("flow@example.com").json()["user"]["isVip"])

    def test_upgrade_twice_sends_only_one_mail(self):
        uid = self.register("twice@example.com").json()["user"]["id"]
        self.sent.clear()
        self.upgrade(uid)
        self.upgrade(uid)
        self.assertEqual(len(self.sent), 1)

    def test_downgrade_sends_no_mail(self):
        uid = self.register("down@example.com").json()["user"]["id"]
        self.upgrade(uid)
        self.sent.clear()
        self.assertEqual(self.upgrade(uid, is_vip=False).status_code, 200)
        self.assertEqual(self.sent, [])
        self.assertFalse(self.login("down@example.com").json()["user"]["isVip"])

    def test_upgrade_requires_admin(self):
        user = self.register("plain@example.com").json()
        user_headers = {"Authorization": "Bearer " + user["token"]}
        self.sent.clear()
        self.assertEqual(self.upgrade(user["user"]["id"], headers={}).status_code, 401)
        self.assertEqual(self.upgrade(user["user"]["id"], headers=user_headers).status_code, 403)
        self.assertEqual(self.sent, [])
        self.assertFalse(self.fake.users[uuid.UUID(user["user"]["id"])]["is_vip"])

    def test_upgrade_unknown_user_returns_404(self):
        self.assertEqual(self.upgrade(uuid.uuid4()).status_code, 404)
        self.assertEqual(self.sent, [])

    # --- removed endpoint --------------------------------------------------
    def test_test_email_endpoint_is_gone(self):
        self.assertEqual(self.client.get("/api/auth/test-email").status_code, 404)
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
