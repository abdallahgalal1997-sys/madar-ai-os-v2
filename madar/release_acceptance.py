"""Read-only commercial acceptance report. Never authorizes production cutover."""
import argparse
import json
import shutil
from pathlib import Path
from madar import __version__, migration_readiness, operational_preflight, storage


def inspect(source):
    manifest = migration_readiness.inspect(source)
    audit = operational_preflight.preflight(source)
    return {
        'release': __version__,
        'sqlite_schema': manifest['sqlite_schema'],
        'tables_fingerprinted': len(manifest['tables']),
        'status': 'blocked',
        'production_approved': False,
        'gates': {
            'snapshot_integrity': 'passed',
            'financial_inventory_wallet_reconciliation': audit['status'],
            'postgres_runtime_parity': 'not_verified',
            'android_apk_build': 'not_verified',
            'physical_device_acceptance': 'not_verified',
            'production_https_and_restore': 'not_verified',
            'full_regression_and_business_acceptance': 'not_verified',
        },
        'local_tools': {name: bool(shutil.which(name)) for name in ('java','gradle','adb','psql','docker')},
        'companies_checked': len(audit['companies']),
        'companies_requiring_review': sum(c['status'] != 'consistent' for c in audit['companies']),
        'note': 'Snapshot audit is not full accounting certification. External gates need separate evidence.'
    }


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot',type=Path)
    args=parser.parse_args()
    try:
        result=inspect(args.snapshot)
    except (ValueError,OSError,storage.DatabaseError) as e:
        result={'release':__version__,'status':'blocked','production_approved':False,'reason':str(e)}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 2


if __name__=='__main__':
    raise SystemExit(main())
