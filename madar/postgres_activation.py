"""Explicit isolated-staging tenant setup. Credentials never cross the web API."""
import argparse
from contextlib import closing
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from uuid import UUID

from psycopg.conninfo import make_conninfo

from madar import core, postgres_storage as pg, postgres_tenant, postgres_transactions as tx
from madar import postgres_sales_writer

REQUEST = 'company.staging_activation_requested'


def requested(db, company):
    return pg.one(db, 'SELECT id FROM audit WHERE company=%s AND action=%s AND subject=%s LIMIT 1',
                  company, REQUEST, company) is not None


def prepare(db, schema, user, data):
    core.require_master(user)
    if set(data) - {'name','email','password','approval','fulfillment'}:
        raise core.Problem(400,'invalid_company_fields')
    tx._lock_runtime(db,schema)
    record=core.provision(db,user,data,postgres=True)
    core.audit(db,record['id'],user['id'],REQUEST,record['id'],backend=pg)
    return {**record,'activation_state':'PENDING_WRITER'}


def state(db, company, writer):
    if writer is not None and company in writer.dsns:
        return 'WRITER_CONFIGURED'
    return 'PENDING_WRITER' if requested(db,company) else 'LEGACY_STAGING'


def require_ready(db, company, writer):
    if state(db,company,writer)=='PENDING_WRITER':
        raise core.Problem(503,'company_activation_pending')


def _private_file(path):
    path=Path(path)
    # Do not follow links, accept only private regular files owned by this operator.
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode & 0o077:
        raise ValueError('Use a private mode-0600 regular credential/configuration file.')
    return path


def _read(path):
    from madar.postgres_account_reader import unique_binding_fields
    return json.loads(_private_file(path).read_text(encoding='utf-8'),
                      object_pairs_hook=unique_binding_fields)


def bind_configured_writer(dsn, schema, company, credentials_file, config_file):
    """Operator prepares the scoped login, then restarts staging with the private map.

    Binding is irreversible across companies. A retry can verify an already-bound
    same-company login; no binding or configuration is overwritten for another tenant.
    """
    from tools.run_staging_acceptance import preflight
    preflight()
    if dsn!=os.environ['MADAR_TEST_POSTGRES_DSN'] or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}',schema):
        raise ValueError('Only disposable C14 staging is permitted.')
    if str(UUID(company))!=company:
        raise ValueError('Invalid company identifier.')
    credentials=_read(credentials_file)
    if not isinstance(credentials,dict) or set(credentials)!={'user','password'} or not all(isinstance(v,str) and v for v in credentials.values()):
        raise ValueError('Invalid private writer credentials.')
    config_path=_private_file(config_file)
    if config_path.resolve()==Path(credentials_file).resolve():
        raise ValueError('Use separate credential and configuration files.')
    # The lock stays on a separate inode across atomic replacement.
    fd=os.open(str(config_path)+'.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as lock:
        st=os.fstat(lock.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode & 0o077:
            raise ValueError('Invalid private configuration lock.')
        fcntl.flock(lock,fcntl.LOCK_EX)
        config=_read(config_path)
        from madar.postgres_account_reader import validate_company_bindings
        validate_company_bindings(config, allow_empty=True)
        if company in config and config[company]!=credentials:
            raise ValueError('Do not replace an existing company writer.')
        if any(c!=company and isinstance(v,dict) and v.get('user')==credentials['user'] for c,v in config.items()):
            raise ValueError('Do not reuse a writer login across companies.')
        with closing(pg.connect(dsn,schema)) as db, pg.read(db):
            if not requested(db,company):
                raise ValueError('Company has no isolated activation request.')
            role=postgres_tenant.eligible_role(db,schema,credentials['user'])
            if role is None:
                raise ValueError('Use a dedicated unprivileged database login.')
            binding=pg.one(db,'SELECT company FROM tenant_bindings WHERE principal=%s',role['oid'])
            if binding and binding['company']!=company:
                raise ValueError('The writer is already bound to another company.')
        # Validate credentials before granting privileges.
        with closing(pg.connect(make_conninfo(dsn,**credentials),schema)):
            pass
        if binding is None:
            postgres_sales_writer.bind(dsn,schema,credentials['user'],company)
        config={**config,company:credentials}
        candidate=None
        try:
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=config_path.parent,prefix='.madar-writer-',delete=False) as output:
                candidate=Path(output.name)
                json.dump(config,output)
                output.flush()
                os.fsync(output.fileno())
            # All existing and new credentials, RLS, binding and privilege checks
            # must pass before replacing the private map.
            postgres_sales_writer.SalesWriter(dsn,schema,candidate)
            os.replace(candidate,config_path)
            candidate=None
            directory=os.open(config_path.parent,os.O_DIRECTORY)
            try: os.fsync(directory)
            finally: os.close(directory)
        finally:
            if candidate is not None: candidate.unlink(missing_ok=True)
    return {'company':company,'state':'WRITER_CONFIGURED_RESTART_REQUIRED'}


def main():
    parser=argparse.ArgumentParser(description='Activate a pending company in isolated PostgreSQL staging only.')
    parser.add_argument('schema')
    parser.add_argument('company')
    parser.add_argument('--credentials-file',required=True)
    parser.add_argument('--config-file',required=True)
    args=parser.parse_args()
    try:
        print(json.dumps(bind_configured_writer(os.environ.get('MADAR_TEST_POSTGRES_DSN'),args.schema,args.company,
                                                args.credentials_file,args.config_file)))
    except (ValueError,OSError,PermissionError,pg.DatabaseError):
        parser.exit(1,'Activation refused. Check isolated staging, private credentials, and company binding.\n')


if __name__=='__main__':
    main()
