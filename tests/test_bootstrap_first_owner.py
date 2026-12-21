"""Offline tests for the one-time initial Owner bootstrap."""
import unittest
from types import SimpleNamespace
from scripts.bootstrap_first_owner import bootstrap_first_owner

class Query:
    def __init__(self, admin, table):
        self.admin, self.table, self.filters = admin, table, []
        self.op, self.payload = "select", None
    def select(self, *_): return self
    def eq(self, key, value): self.filters.append((key, value)); return self
    def limit(self, *_): return self
    def insert(self, payload): self.op, self.payload = "insert", payload; return self
    def delete(self): self.op = "delete"; return self
    def execute(self):
        rows = self.admin.rows.setdefault(self.table, [])
        matches = [r for r in rows if all(r.get(k) == v for k, v in self.filters)]
        if self.op == "select": return SimpleNamespace(data=[dict(r) for r in matches])
        if self.op == "insert":
            rows.extend([dict(x) for x in (self.payload if isinstance(self.payload, list) else [self.payload])])
            return SimpleNamespace(data=[])
        self.admin.rows[self.table] = [r for r in rows if r not in matches]
        return SimpleNamespace(data=[])

class FakeAdmin:
    def __init__(self, users=None):
        self.rows = {
            "organizations": [{"id": 9, "slug": "lacteos-rafa", "is_active": True}],
            "roles": [{"id": 91, "organization_id": 9, "slug": "owner"}],
            "organization_members": [], "profiles": [],
        }
        self.users, self.invites, self.deleted = users or [], [], []
        self.auth = SimpleNamespace(admin=SimpleNamespace(
            list_users=lambda **_: SimpleNamespace(users=self.users),
            invite_user_by_email=self.invite,
            delete_user=lambda uid: self.deleted.append(uid),
        ))
    def table(self, name): return Query(self, name)
    def invite(self, email, options=None):
        self.invites.append((email, options))
        return {"user": {"id": "new-auth-id", "email": email}}

def run(admin):
    return bootstrap_first_owner(
        admin=admin, organization_slug="lacteos-rafa",
        full_name="Owner Test", email="owner@example.com",
        redirect_url="https://pri-lacteos-rafa.streamlit.app",
    )

class BootstrapOwnerTests(unittest.TestCase):
    def test_invites_and_provisions_new_identity(self):
        admin = FakeAdmin()
        uid, invited = run(admin)
        self.assertEqual((uid, invited), ("new-auth-id", True))
        self.assertEqual(admin.invites[0][0], "owner@example.com")
        self.assertEqual(admin.rows["profiles"][0]["role"], "owner")
        self.assertEqual(admin.rows["organization_members"][0]["role_id"], 91)
    def test_reuses_existing_confirmed_auth_identity_without_inviting(self):
        admin = FakeAdmin([{"id": "existing-id", "email": "owner@example.com", "email_confirmed_at": "2026-12-01T00:00:00Z"}])
        uid, invited = run(admin)
        self.assertEqual((uid, invited), ("existing-id", False))
        self.assertEqual(admin.invites, [])
        self.assertEqual(admin.deleted, [])
    def test_refuses_existing_unconfirmed_identity(self):
        admin = FakeAdmin([{"id": "existing-id", "email": "owner@example.com", "email_confirmed_at": None}])
        with self.assertRaisesRegex(ValueError, "sin confirmar"): run(admin)
        self.assertEqual(admin.rows["profiles"], [])
        self.assertEqual(admin.invites, [])
    def test_refuses_when_owner_already_exists(self):
        admin = FakeAdmin()
        admin.rows["organization_members"].append({"organization_id": 9, "user_id": "owner-id", "role": "owner", "is_active": True})
        with self.assertRaisesRegex(ValueError, "ya tiene un Owner"): run(admin)
        self.assertEqual(admin.invites, [])
    def test_refuses_non_https_redirect(self):
        admin = FakeAdmin()
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            bootstrap_first_owner(admin=admin, organization_slug="lacteos-rafa", full_name="Owner Test", email="owner@example.com", redirect_url="http://localhost")
        self.assertEqual(admin.invites, [])

if __name__ == "__main__":
    unittest.main()
