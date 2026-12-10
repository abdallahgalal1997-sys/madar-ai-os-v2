"""Fail closed until the PostgreSQL-only production runtime is accepted."""
import os


def require_runtime(environment, *, engine='sqlite', pilot=False):
    if environment not in ('development', 'test', 'production'):
        raise ValueError('MADAR_ENV must be development, test, or production.')
    if environment == 'production':
        raise ValueError('M280: production disabled until full PostgreSQL runtime and cutover are verified.')
    if engine != 'sqlite':
        raise ValueError('M280: SQLite fallback forbidden for the configured database engine.')


def require_sqlite_development():
    require_runtime(os.environ.get('MADAR_ENV', 'development'),
                    engine=os.environ.get('MADAR_DATABASE_ENGINE', 'sqlite'))
