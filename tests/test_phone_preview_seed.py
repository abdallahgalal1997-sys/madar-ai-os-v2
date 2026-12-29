"""Isolated synthetic seed: verify actual account hashes, scope, and source mapping."""
from contextlib import closing
import os
import unittest
from unittest.mock import patch

from madar import core, current_snapshot
from preview.phone_seed import ACCOUNTS, MASTER, new_credentials, seed_snapshot, validate_credentials

class PhonePreviewSeedTests(unittest.TestCase):
    def test_credentials_are_generated_distinct_and_reject_known_values(self):
        credentials = new_credentials()
        validate_credentials(credentials)
        self.assertEqual(len(set(credentials.values())), 4)
        with self.assertRaises(ValueError):
            validate_credentials(dict.fromkeys(ACCOUNTS, "test-password-only"))
        with self.assertRaises(ValueError):
            validate_credentials({**credentials, "master": credentials["rep"]})

    def test_seed_refuses_non_test_runtime(self):
        with patch.dict(os.environ, {"MADAR_ENV":"production"}):
            with self.assertRaises(ValueError), seed_snapshot(new_credentials()):
                self.fail("Production seed generation must be refused.")

    def test_real_seed_snapshot_identity_sessions_and_tenant_scope(self):
        credentials = new_credentials()
        with patch.dict(os.environ, {"MADAR_ENV":"test","MADAR_DATABASE_ENGINE":"sqlite"}):
            with seed_snapshot(credentials) as snapshot:
                self.assertTrue(snapshot.is_file())
                report=current_snapshot.preflight(snapshot)
                self.assertEqual(report["excluded_sessions"], 0)
                with closing(core.connect(snapshot)) as db:
                    users={r["email"]:r for r in db.execute("SELECT id,email,password,master FROM users")}
                    # The schema itself includes a non-login dispatch audit actor.
                    self.assertEqual(set(users), set(ACCOUNTS.values()) | {MASTER, "system:dispatch-overdue"})
                    with self.assertRaises(core.Problem):
                        core.email_address({"email":"system:dispatch-overdue"})
                    for role,email in ACCOUNTS.items():
                        core.verify_login({"password":credentials[role]},users[email])
                        with self.assertRaises(core.Problem):
                            core.verify_login({"password":"test-password-only"},users[email])
                        self.assertNotIn(credentials[role],users[email]["password"])
                        self.assertEqual(users[email]["master"],0)
                    self.assertEqual(users[MASTER]["master"],1)
                    memberships={r["email"]:(r["company"],r["role"]) for r in db.execute(
                        "SELECT u.email,m.company,m.role FROM members m JOIN users u ON u.id=m.user_id")}
                    for role in ("owner","rep","accountant"):
                        self.assertEqual(memberships[ACCOUNTS[role]],(memberships[ACCOUNTS["owner"]][0],role))
                    self.assertNotEqual(memberships[ACCOUNTS["other_owner"]][0],memberships[ACCOUNTS["owner"]][0])
                    self.assertNotIn("system:dispatch-overdue",memberships)
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],0)
            self.assertFalse(snapshot.exists())
