import os
import unittest
from unittest.mock import patch

os.environ.update({
    "FLASK_SECRET_KEY": "test-only-secret",
    "ADMIN_USERNAME": "test-admin",
    "ADMIN_PASSWORD": "test-admin-password",
    "FRONTEND_ORIGIN": "https://frontend.example",
    "APP_ENV": "development",
})

import database
database.init_db = lambda: None

import app as application
from werkzeug.security import generate_password_hash


ACCOUNTS = {
    1: {"id": 1, "username": "test-admin", "role": "super_admin", "is_active": True},
    2: {
        "id": 2,
        "username": "user-a",
        "role": "user",
        "is_active": True,
        "password_hash": generate_password_hash("password-a"),
    },
    3: {
        "id": 3,
        "username": "user-b",
        "role": "user",
        "is_active": True,
        "password_hash": generate_password_hash("password-b"),
    },
}
EVENT = {
    "id": 100,
    "owner_id": 2,
    "event_name": "User A event",
    "event_type": "Workshop",
    "event_date": "2026-12-23",
    "venue": "Hall",
    "status": "active",
}


class FakeResult:
    def __init__(self, row=None, rows=None):
        self.row = row
        self.rows = rows if rows is not None else ([] if row is None else [row])

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows


class FakeConnection:
    def execute(self, sql, params=()):
        query = " ".join(sql.lower().split())
        if "where username = ? and role = 'super_admin'" in query:
            return FakeResult(ACCOUNTS[1])
        if query.startswith("select id, username, password_hash, is_active, role from users where username"):
            account = next((row for row in ACCOUNTS.values() if row["username"] == params[0]), None)
            return FakeResult(account)
        if query.startswith("select role, is_active from users where id"):
            account = ACCOUNTS.get(params[0])
            row = {"role": account["role"], "is_active": account["is_active"]} if account else None
            return FakeResult(row)
        if query.startswith("select id, username, role, is_active from users where id"):
            return FakeResult(ACCOUNTS.get(params[0]))
        if "from users u" in query:
            return FakeResult(rows=[])
        if "select (select count(*)" in query:
            return FakeResult({
                "total_users": 2,
                "active_users": 2,
                "inactive_users": 0,
                "total_events": 1,
                "total_students": 0,
                "total_attendance": 0,
            })
        if "select * from events where id = ? and owner_id = ?" in query:
            return FakeResult(EVENT if params == (EVENT["id"], EVENT["owner_id"]) else None)
        if "from events e" in query and "where e.owner_id = ?" in query:
            return FakeResult(rows=[])
        if "from attendance a" in query and "where a.event_id = ?" in query:
            return FakeResult(rows=[])
        return FakeResult()

    def close(self):
        pass

    def commit(self):
        pass

    def rollback(self):
        pass


class ApiSecurityTests(unittest.TestCase):
    def setUp(self):
        self.connection_patch = patch.object(application, "get_db_connection", FakeConnection)
        self.connection_patch.start()
        self.client = application.app.test_client()

    def tearDown(self):
        self.connection_patch.stop()

    def login(self, username, password):
        csrf = self.client.get("/api/auth/session").json["csrf_token"]
        return self.client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
            headers={"X-CSRFToken": csrf},
        )

    def test_session_bootstrap_and_unauthenticated_api_responses(self):
        response = self.client.get(
            "/api/auth/session",
            headers={"Origin": "https://frontend.example"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json["authenticated"])
        self.assertTrue(response.headers["Cache-Control"].startswith("no-store"))
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "https://frontend.example")
        self.assertEqual(self.client.get("/api/dashboard").status_code, 401)
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 401)
        self.assertEqual(self.client.post("/api/events", json={}).status_code, 401)
        missing = self.client.get("/api/not-a-route")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.mimetype, "application/json")

    def test_login_roles_admin_permissions_and_logout(self):
        admin_login = self.login("test-admin", "test-admin-password")
        self.assertEqual(admin_login.status_code, 200)
        self.assertEqual(admin_login.json["user"]["role"], "super_admin")
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 200)

        self.client = application.app.test_client()
        user_login = self.login("user-a", "password-a")
        self.assertEqual(user_login.status_code, 200)
        self.assertEqual(user_login.json["user"]["role"], "user")
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 403)

        logout = self.client.post(
            "/api/auth/logout",
            headers={"X-CSRFToken": user_login.json["csrf_token"]},
        )
        self.assertEqual(logout.status_code, 200)
        self.assertIn("Max-Age=0", logout.headers.get("Set-Cookie", ""))
        self.assertEqual(self.client.get("/api/dashboard").status_code, 401)

    def test_legacy_login_form_still_uses_shared_authentication(self):
        self.assertEqual(self.client.get("/login").status_code, 200)
        with self.client.session_transaction() as user_session:
            csrf_token = user_session["csrf_token"]
        response = self.client.post("/login", data={
            "username": "user-a",
            "password": "password-a",
            "csrf_token": csrf_token,
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/dashboard")
        with self.client.session_transaction() as user_session:
            self.assertEqual(user_session["role"], "user")

    def test_event_access_is_limited_to_owning_user(self):
        self.assertEqual(self.login("user-a", "password-a").status_code, 200)
        self.assertEqual(self.client.get("/api/events/100").status_code, 200)
        self.assertEqual(self.client.get("/api/events/200").status_code, 404)

        self.client = application.app.test_client()
        self.assertEqual(self.login("user-b", "password-b").status_code, 200)
        self.assertEqual(self.client.get("/api/events/100").status_code, 404)

    def test_deactivated_account_invalidates_api_session(self):
        with self.client.session_transaction() as user_session:
            user_session.update(user_id=2, username="user-a", role="user")
        ACCOUNTS[2]["is_active"] = False
        try:
            response = self.client.get("/api/dashboard")
            self.assertEqual(response.status_code, 403)
            self.assertTrue(response.json["session_expired"])
            with self.client.session_transaction() as user_session:
                self.assertNotIn("user_id", user_session)
        finally:
            ACCOUNTS[2]["is_active"] = True

    def test_logout_only_stops_the_current_users_scanner(self):
        previous_event = application.scanner_event_id
        previous_owner = application.scanner_owner_id
        try:
            application.scanner_event_id = 501
            application.scanner_owner_id = 3
            with self.client.session_transaction() as user_session:
                user_session.update(user_id=2, username="user-a", role="user", csrf_token="csrf-a")
            with patch.object(application, "stop_scanner_processes") as stop_scanner:
                response = self.client.post("/api/auth/logout", headers={"X-CSRFToken": "csrf-a"})
                self.assertEqual(response.status_code, 200)
                stop_scanner.assert_not_called()

            self.client = application.app.test_client()
            application.scanner_owner_id = 2
            with self.client.session_transaction() as user_session:
                user_session.update(user_id=2, username="user-a", role="user", csrf_token="csrf-a")
            with patch.object(application, "stop_scanner_processes") as stop_scanner:
                response = self.client.post("/api/auth/logout", headers={"X-CSRFToken": "csrf-a"})
                self.assertEqual(response.status_code, 200)
                stop_scanner.assert_called_once_with()
        finally:
            application.scanner_event_id = previous_event
            application.scanner_owner_id = previous_owner


if __name__ == "__main__":
    unittest.main()