"""Full 035 schema recovery drill on two disposable PostgreSQL clusters.
Not a production migration or recovery implementation.
"""
import hashlib
import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch, Mock

from tools import run_staging_acceptance as runner


class StagingGateTests(unittest.TestCase):
    def test_missing_disposable_confirmation_fails_closed(self):
        with patch.dict(os.environ, {'MADAR_ENV': 'test', 'MADAR_DISPOSABLE_TEST_CLUSTERS': 'no'}):
            with self.assertRaisesRegex(ValueError, 'disposable'):
                runner.preflight()

    def test_production_refused(self):
        with patch.dict(os.environ, {'MADAR_ENV': 'production', 'MADAR_DISPOSABLE_TEST_CLUSTERS': 'yes'}):
            with self.assertRaises(ValueError):
                runner.preflight()

    def test_postgres_skip_is_not_accepted(self):
        self.assertTrue(runner.postgres_skip(self, 'Isolated PostgreSQL DSN missing'))
        self.assertFalse(runner.postgres_skip(Mock(**{'id.return_value': 'test_browser.test_smoke'}), 'opt-in browser test'))


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV') == 'test',
                     'Two isolated PostgreSQL test cluster DSNs required')
class LatestSchemaPostgresRecovery(unittest.TestCase):
    def test_schema_035_restore_and_commerce_financial_state(self):
        from psycopg import sql
        from madar import postgres_storage as pg, postgres_recovery as recovery
        from test_v102_checkpoint07 import AffiliatePostgres

        # This fixture uses an automatically generated dedicated schema; no live data.
        runner.preflight()
        f = AffiliatePostgres()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.activate()
        order = f.order()
        f.deliver(order, 1500)
        before_commission = f.dashboard()['estimated_commission']
        self.assertGreater(before_commission, 0)
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        schema = f.schema

        def clean_target():
            with closing(pg.connect(target, schema)) as db, pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))

        def state(db):
            with pg.read(db):
                relations = recovery._relations(db, schema)
                data = {}
                for relation in relations:
                    if relation['kind'] != 'r':
                        continue
                    name = relation['name']
                    rows = db.execute(sql.SQL('SELECT to_jsonb(t)::text AS row FROM {} t ORDER BY to_jsonb(t)::text COLLATE "C"').format(sql.Identifier(name)))
                    digest = hashlib.sha256()
                    n = 0
                    for row in rows:
                        digest.update(row['row'].encode('utf-8') + b'\n')
                        n += 1
                    data[name] = (n, digest.hexdigest())
                # Compare schema security, constraints, indexes and policy definitions.
                metadata = {}
                for key, query in {
                    'constraints': '''SELECT c.relname, k.conname, pg_get_constraintdef(k.oid) AS definition
                        FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid
                        JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=%s ORDER BY 1,2''',
                    'policies': '''SELECT tablename, policyname, permissive, roles, cmd, qual, with_check
                        FROM pg_policies WHERE schemaname=%s ORDER BY 1,2''',
                    'indexes': '''SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname=%s ORDER BY 1,2''',
                    'relation_security': '''SELECT c.relname, c.relforcerowsecurity
                        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                        WHERE n.nspname=%s ORDER BY 1''',
                    # pg_dump can omit an explicit ACL that is identical to the default.
                    # Compare effective grants, including grantors and grant options.
                    'acl': '''SELECT c.relname, pg_get_userbyid(g.grantor) AS grantor,
                        CASE WHEN g.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(g.grantee) END AS grantee,
                        g.privilege_type, g.is_grantable
                        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                        CROSS JOIN LATERAL aclexplode(COALESCE(c.relacl,
                            acldefault((CASE WHEN c.relkind='S' THEN 's' ELSE 'r' END)::"char", c.relowner))) g
                        WHERE n.nspname=%s AND c.relkind IN ('r','p','v','m','S','f') ORDER BY 1,2,3,4,5''',
                    'column_acl': '''SELECT c.relname,a.attname,pg_get_userbyid(g.grantor) AS grantor,
                        CASE WHEN g.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(g.grantee) END AS grantee,
                        g.privilege_type,g.is_grantable
                        FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
                        JOIN pg_namespace n ON n.oid=c.relnamespace
                        CROSS JOIN LATERAL aclexplode(a.attacl) g
                        WHERE n.nspname=%s AND a.attnum>0 AND NOT a.attisdropped ORDER BY 1,2,3,4,5,6''',
                    'sequences': '''SELECT sequencename,increment_by,last_value FROM pg_sequences WHERE schemaname=%s ORDER BY 1''',
                }.items():
                    metadata[key] = pg.rows(db, query, schema)
                self.assertEqual(35, pg.one(db, 'SELECT max(version) AS n FROM storage_migrations')['n'])
                return relations, data, metadata

        with tempfile.TemporaryDirectory(prefix='madar-c12-restore-') as tmp:
            archive = Path(tmp) / 'fixture.dump'
            with closing(pg.connect(f.dsn, schema)) as source, closing(pg.connect(target, schema)) as dest:
                self.assertNotEqual(recovery._cluster(source), recovery._cluster(dest))
                self.assertIsNone(pg.one(dest, 'SELECT nspname FROM pg_namespace WHERE nspname=%s', schema))
                before = state(source)
                self.assertGreater(before[1]['affiliate_attributions'][0], 0)
                self.assertGreater(before[1]['journal'][0], 0)
                recovery._native(source, 'pg_dump', '--format=custom', '--schema='+schema, '--file='+str(archive))
                self.assertGreater(archive.stat().st_size, 0)
                self.addCleanup(clean_target)
                recovery._native(dest, 'pg_restore', '--exit-on-error', '--single-transaction', str(archive))
                self.assertEqual(before, state(dest))
                self.assertEqual(before, state(source))
        # This verifies recovery of the staging fixture, not live runtime or a
        # complete production backup procedure (external roles/secrets excluded).
