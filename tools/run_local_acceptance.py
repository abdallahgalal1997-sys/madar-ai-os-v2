#!/usr/bin/env python3
"""Run selected local regression modules and emit per-test evidence (never live acceptance)."""
import argparse
import json
import os
import sys
import unittest
from pathlib import Path
from hashlib import sha256
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
from tools.run_staging_acceptance import EvidenceResult, unique_suite


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--report', type=Path, required=True)
    p.add_argument('modules', nargs='*')
    args = p.parse_args()
    if os.environ.get('MADAR_ENV') != 'test' or os.environ.get('MADAR_DATABASE_ENGINE', 'sqlite') != 'sqlite':
        p.error('Use MADAR_ENV=test and MADAR_DATABASE_ENGINE=sqlite.')
    if any(os.environ.get(key) for key in ('MADAR_TEST_POSTGRES_DSN', 'MADAR_TEST_POSTGRES_RESTORE_DSN')):
        p.error('Use the isolated staging runner for PostgreSQL; local runner must not have database DSNs.')
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(args.modules) if args.modules else loader.discover(str(ROOT / 'tests'), pattern='test_*.py')
    discovered = suite.countTestCases()
    suite = unique_suite(suite)
    result = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult).run(suite)
    report = {'environment': 'local_fixture', 'production_approved': False,
              'generated_at': datetime.now(timezone.utc).isoformat(), 'modules': args.modules,
              'discovered_tests': discovered, 'unique_tests': len(result.cases), 'tests_run': result.testsRun, 'passed': sum(c['status'] == 'passed' for c in result.cases),
              'failures': len(result.failures), 'errors': len(result.errors), 'skipped': len(result.skipped),
              'cases': result.cases,
              'source_test_hashes': {str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest()
                                     for p in sorted((ROOT/'tests').glob('test_*.py'))}}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n')
    return 0 if result.wasSuccessful() and report['passed'] > 0 and not result.unexpectedSuccesses else 1

if __name__ == '__main__':
    raise SystemExit(main())
