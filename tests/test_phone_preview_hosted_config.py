"""Fail-closed Render HTTPS and dedicated Neon DB configuration."""
import os
import unittest
from unittest.mock import patch
from psycopg.conninfo import conninfo_to_dict
from preview.phone_https import require_render_acceptance
from preview.phone_postgres import checked_dsn

HOST = "ep-test-demo.c-9.eu-central-1.aws.neon.tech"
ADDRESS = f"dbname=madar_phone_preview host={HOST} port=5432 sslmode=verify-full sslrootcert=system channel_binding=require"
ENV = {"MADAR_ENV":"test","MADAR_PHONE_PREVIEW_HTTP":"render-synthetic-approved",
       "RENDER":"true","MADAR_PHONE_PREVIEW_DB_PROVIDER":"neon",
       "MADAR_PHONE_PREVIEW_APPROVED_DB_HOST":HOST,
       "RENDER_EXTERNAL_HOSTNAME":"madar-example.onrender.com","PORT":"10000"}

class HostedPhoneConfigTests(unittest.TestCase):
    def test_verified_neon_address_and_render_ingress(self):
        with patch.dict(os.environ,ENV,clear=True):
            self.assertEqual(require_render_acceptance(ADDRESS),("madar-example.onrender.com",10000))
            for invalid in (ADDRESS+" user=owner password=synthetic",ADDRESS.replace("verify-full","require"),
                            ADDRESS.replace("madar_phone_preview","production"),ADDRESS.replace("sslrootcert=system","sslrootcert=/tmp/unknown"),
                            ADDRESS.replace("channel_binding=require","channel_binding=prefer"),ADDRESS.replace("port=5432","port=5433")):
                with self.subTest(invalid="unsafe configuration"),self.assertRaises(ValueError):
                    require_render_acceptance(invalid)
            for mutation in ({"MADAR_ENV":"production"},{"RENDER":"false"},{"RENDER_EXTERNAL_HOSTNAME":"other.example"},
                             {"MADAR_PHONE_PREVIEW_APPROVED_DB_HOST":"other.neon.tech"},{"PORT":"0"},
                             {"MADAR_PHONE_PREVIEW_DB_PROVIDER":"render"},{"MADAR_PHONE_PREVIEW_HTTP":"local-tls-acceptance"}):
                with patch.dict(os.environ,mutation),self.assertRaises(ValueError):
                    require_render_acceptance(ADDRESS)
            for host in ("ep-test-demo-pooler.c-9.eu-central-1.aws.neon.tech","ep-example.neon.tech.example.org","dpg-demo.render.com"):
                with patch.dict(os.environ,{"MADAR_PHONE_PREVIEW_APPROVED_DB_HOST":host}),self.assertRaises(ValueError):
                    require_render_acceptance(ADDRESS.replace(HOST,host))

    def test_operator_requires_explicit_neon_mode_and_restricted_role(self):
        dsn=ADDRESS+" user=madar_preview_provisioner password=synthetic-test-not-a-secret"
        env=dict(ENV,MADAR_DATABASE_ENGINE="sqlite",MADAR_PHONE_PREVIEW_PROVISION="synthetic-new-database-only",
                 MADAR_PHONE_PREVIEW_TARGET="isolated-neon",MADAR_PHONE_PREVIEW_DSN=dsn)
        with patch.dict(os.environ,env,clear=True):
            self.assertEqual(conninfo_to_dict(checked_dsn())["user"],"madar_preview_provisioner")
            for invalid in (dsn.replace("madar_preview_provisioner","madar_preview_owner"),dsn.replace("verify-full","require"),
                            dsn.replace("channel_binding=require","channel_binding=prefer"),ADDRESS):
                with patch.dict(os.environ,{"MADAR_PHONE_PREVIEW_DSN":invalid}),self.assertRaises(ValueError):
                    checked_dsn()
            with patch.dict(os.environ,{"MADAR_PHONE_PREVIEW_DB_PROVIDER":"render"}),self.assertRaises(ValueError):
                checked_dsn()
