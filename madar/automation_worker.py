"""Opt-in one-shot worker for a SQLite-primary deployment, e.g. cron.
Requires trusted local database write access. Never migrates or starts itself.
"""
import argparse
import json
from contextlib import closing
from pathlib import Path
from madar import automation, core, storage


def tick(database, company, master_email):
    path = Path(database)
    if not path.is_file():
        raise ValueError('Existing SQLite database required')
    with closing(storage.connect(path)) as db, storage.write(db):
        if storage.schema_version(db) != len(core.MIGRATIONS):
            raise ValueError('Migrate database before running automation')
        actor = core.one(db,'SELECT id,email,master FROM users WHERE email=? AND master=1',master_email)
        if actor is None:
            raise ValueError('Existing platform master required')
        return automation.run(db,company,actor,{'confirm':True})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',required=True)
    parser.add_argument('--company',required=True)
    parser.add_argument('--master-email',required=True)
    parser.add_argument('--sqlite-primary',required=True,action='store_true',help='Confirm no PostgreSQL pilot/dual runtime is active')
    args=parser.parse_args()
    try:
        print(json.dumps(tick(args.database,args.company,args.master_email)))
    except (ValueError,core.Problem,storage.DatabaseError) as error:
        parser.exit(1, f'Automation failed: {getattr(error,"code",str(error))}\n')


if __name__=='__main__':main()
