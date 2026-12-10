#!/usr/bin/env python3
"""Run all Python staging tests, refusing skipped PostgreSQL acceptance or shared clusters.
Only use disposable CI databases. Never supplies production approval.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import unittest
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]


def preflight():
    if os.environ.get('MADAR_ENV') != 'test' or os.environ.get('MADAR_DISPOSABLE_TEST_CLUSTERS') != 'yes':
        raise ValueError('Explicit test environment and disposable cluster confirmation required.')
    if os.environ.get('MADAR_DATABASE_ENGINE', 'sqlite') != 'sqlite':
        raise ValueError('Legacy local tests require the SQLite test runtime; PostgreSQL adapters use separate test DSNs.')
    from psycopg import connect
    clusters = []
    for key in ('MADAR_TEST_POSTGRES_DSN', 'MADAR_TEST_POSTGRES_RESTORE_DSN'):
        dsn = os.environ.get(key)
        if not dsn:
            raise ValueError(f'Missing {key}.')
        with closing(connect(dsn, connect_timeout=5, autocommit=True)) as db:
            database, cluster = db.execute('SELECT current_database(), system_identifier::text FROM pg_control_system()').fetchone()
            if database not in ('madar_ci_source', 'madar_ci_restore'):
                raise ValueError('Only dedicated madar_ci_source / madar_ci_restore databases accepted.')
            expected = 'madar_ci_restore' if 'RESTORE' in key else 'madar_ci_source'
            if database != expected:
                raise ValueError('Source and restore database names do not match their assigned roles.')
            clusters.append(cluster)
    if clusters[0] == clusters[1]:
        raise ValueError('Source and restore must be separate PostgreSQL clusters.')


def postgres_skip(test, reason):
    return ('postgres' in test.id().lower() or 'postgresql' in reason.lower()
            or 'dsn' in reason.lower() or 'cluster' in reason.lower())


class EvidenceResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cases = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.cases.append({'test': test.id(), 'status': 'passed'})

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.cases.append({'test': test.id(), 'status': 'skipped', 'reason': reason})

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.cases.append({'test': test.id(), 'status': 'failed'})

    def addError(self, test, err):
        super().addError(test, err)
        self.cases.append({'test': test.id(), 'status': 'error'})

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.cases.append({'test': test.id(), 'status': 'expected_failure'})

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.cases.append({'test': test.id(), 'status': 'unexpected_success'})

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.cases.append({'test': subtest.id(), 'status': 'subtest_failed'})


def unique_suite(suite):
    """unittest discovery also discovers imported TestCase classes; run each ID once."""
    seen = set()
    result = unittest.TestSuite()
    def add(node):
        if isinstance(node, unittest.TestSuite):
            for child in node:
                add(child)
        elif node.id() not in seen:
            seen.add(node.id())
            result.addTest(node)
    add(suite)
    return result


def acceptance_complete(result, expected):
    """Staging cannot pass on optional skips, missing tests, or expected failures."""
    return (expected > 0 and result.testsRun == expected and result.wasSuccessful()
            and not result.skipped and not result.expectedFailures
            and not result.unexpectedSuccesses
            and sum(c['status'] == 'passed' for c in result.cases) == expected)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--report', type=Path, required=True)
    args = p.parse_args()
    report = {'production_approved': False, 'environment': 'disposable_staging', 'status': 'blocked'}
    code = 2
    try:
        preflight()
        suite = unittest.defaultTestLoader.discover(str(ROOT / 'tests'), pattern='test_*.py')
        discovered = suite.countTestCases()
        suite = unique_suite(suite)
        expected = suite.countTestCases()
        result = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult).run(suite)
        pg_skips = [t.id() for t, why in result.skipped if postgres_skip(t, why)]
        passed = sum(c['status'] == 'passed' for c in result.cases)
        success = acceptance_complete(result, expected)
        report.update(status='staging_tests_passed' if success else 'blocked', tests_run=result.testsRun,
                      passed=passed, discovered_tests=discovered, expected_tests=expected, failures=len(result.failures), errors=len(result.errors),
                      expected_failures=len(result.expectedFailures), unexpected_successes=len(result.unexpectedSuccesses),
                      source_commit=os.environ.get('GITHUB_SHA'),
                      test_source_hashes={str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT/'tests').glob('test_*.py'))},
                      skipped=len(result.skipped), postgres_skips=pg_skips, cases=result.cases)
        code = 0 if success else 1
    except (Exception, KeyboardInterrupt) as exc:
        # Do not print DSNs or provider connection errors in report.
        report['preflight_error_type'] = type(exc).__name__
        if isinstance(exc, ValueError):
            report['preflight_error'] = str(exc)
    finally:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return code


if __name__ == '__main__':
    raise SystemExit(main())
