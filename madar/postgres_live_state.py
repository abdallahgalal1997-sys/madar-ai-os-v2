"""Read-only, authenticated checkpoint-07 PostgreSQL rehearsal (no HTTP route)."""
from contextlib import closing
from madar import cloud_connectivity, core, postgres_storage as pg, postgres_transactions as tx


def live_state(dsn, schema, company, session_token):
    tx._test_scope(dsn, schema)
    if not schema.startswith('madar_pilot_c07_'):
        raise RuntimeError('Requires isolated checkpoint-07 schema')
    with closing(pg.connect(dsn,schema)) as db, pg.read(db):
        if [r['version'] for r in pg.rows(db,'SELECT version FROM storage_migrations ORDER BY version')] != list(range(1,36)):
            raise RuntimeError('Requires migration 035')
        user = core.identity(db, session_token, backend=pg)
        member = pg.one(db,'SELECT role FROM members WHERE company=%s AND user_id=%s',company,user['id'])
        if member is None:
            raise core.Problem(404,'company_not_found')
        # Published custom policy interpretation remains unsupported in this pilot.
        if member['role'] != 'owner' or pg.one(db,'SELECT version FROM access_releases WHERE company=%s LIMIT 1',company):
            raise core.Problem(403,'event_scope_unavailable')
        return {'scope':'owner_snapshot','database_runtime':'postgresql_test',
                **cloud_connectivity.live_projection(db,company,session_token,backend=pg,placeholder='%s')}
