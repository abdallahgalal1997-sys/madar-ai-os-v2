"""Real disposable PostgreSQL provisioner acceptance; never a customer DB."""
from contextlib import closing
import os
import secrets
import unittest
from unittest.mock import patch

from psycopg import connect, sql
from psycopg.conninfo import make_conninfo

from madar import core, postgres_live_http, postgres_storage as pg
from preview.phone_postgres import DATABASE, SCHEMA, MARKER, checked_dsn, provision
from preview.phone_seed import ACCOUNTS, new_credentials
from tools.run_staging_acceptance import preflight

class PhonePreviewPostgresTests(unittest.TestCase):
    def test_configuration_refuses_non_preview_target(self):
        with patch.dict(os.environ, {"MADAR_ENV":"test", "MADAR_DATABASE_ENGINE":"sqlite",
                "MADAR_PHONE_PREVIEW_PROVISION":"synthetic-new-database-only",
                "MADAR_PHONE_PREVIEW_TARGET":"isolated-hosted",
                "MADAR_PHONE_PREVIEW_APPROVED_DB_HOST":"db.example.test",
                "MADAR_PHONE_PREVIEW_DSN":"host=db.example.test port=5432 dbname=not_preview user=owner password=synthetic sslmode=verify-full"}):
            with self.assertRaises(ValueError):
                checked_dsn()
            with patch.dict(os.environ, {"MADAR_PHONE_PREVIEW_DSN":
                    "host=db.example.test port=5432 dbname=madar_phone_preview user=owner password=synthetic sslmode=disable"}):
                with self.assertRaises(ValueError):
                    checked_dsn()

    def test_real_once_only_import_and_role_scope(self):
        preflight()
        admin = os.environ["MADAR_TEST_POSTGRES_DSN"]
        login = "phone_seed_" + secrets.token_hex(8)
        password = secrets.token_urlsafe(32)
        with closing(connect(admin, autocommit=True)) as db:
            db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(login),sql.Literal(password)))
        def drop_role():
            with closing(connect(admin,autocommit=True)) as db:
                db.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(login)))
        self.addCleanup(drop_role)
        with closing(connect(admin, autocommit=True)) as db:
            db.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(sql.Identifier(DATABASE),sql.Identifier(login)))
        def drop_database():
            with closing(connect(admin,autocommit=True)) as db:
                db.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(DATABASE)))
        self.addCleanup(drop_database)
        dsn=make_conninfo(admin,dbname=DATABASE,user=login,password=password,sslmode="disable")
        credentials=new_credentials()
        with patch.dict(os.environ, {"MADAR_PHONE_PREVIEW_PROVISION":"synthetic-new-database-only",
                "MADAR_PHONE_PREVIEW_TARGET":"ci", "MADAR_PHONE_PREVIEW_DSN":dsn}):
            result=provision(credentials)
            self.assertEqual(result["status"],"synthetic_database_provisioned")
            self.assertEqual(result["mapped_tables"],94)
            self.assertFalse(result["runtime_enabled"])
            with self.assertRaisesRegex(ValueError,"not empty"):
                provision(new_credentials())
            with closing(pg.connect(dsn,SCHEMA)) as db:
                self.assertEqual(pg.one(db,"SELECT scope FROM phone_preview_marker")["scope"],MARKER)
                identities={}
                for role,email in ACCOUNTS.items():
                    token=core.login(db,{"email":email,"password":credentials[role]},backend=pg)
                    user=core.identity(db,token,backend=pg)
                    self.assertEqual(user["email"],email)
                    membership=pg.one(db,"SELECT company,role FROM members WHERE user_id=%s",user["id"])
                    identities[role]=(user,membership,token)
                company=identities["owner"][1]["company"]
                other=identities["other_owner"][1]["company"]
                self.assertNotEqual(company,other)
                for role in ("owner","accountant","rep"):
                    user,membership,_=identities[role]
                    self.assertEqual(membership["company"],company)
                    self.assertEqual(postgres_live_http.access(db,company,user)[0],role)
                    with self.assertRaises(core.Problem) as denied:
                        postgres_live_http.access(db,other,user)
                    self.assertEqual(denied.exception.status,404)
                other_user=identities["other_owner"][0]
                with self.assertRaises(core.Problem):
                    postgres_live_http.access(db,company,other_user)
                for _,_,token in identities.values():
                    with pg.write(db):
                        core.revoke_session(db,token,backend=pg)
                self.assertEqual(pg.one(db,"SELECT count(*) AS n FROM sessions")["n"],0)
