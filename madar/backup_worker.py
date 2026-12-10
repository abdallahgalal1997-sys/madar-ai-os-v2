import argparse
import os
import re
import signal
import stat
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event

from madar import operations, storage
from madar.runtime_policy import require_sqlite_development

NAME = re.compile(r'madar-(\d{8}T\d{6}Z)\.sqlite3')
STAMP = '%Y%m%dT%H%M%SZ'
RETRY_SECONDS = 60
HEALTH_GRACE = timedelta(minutes=5)


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def archive_entries(directory, at):
    entries = []
    for path in directory.iterdir():
        match = NAME.fullmatch(path.name)
        if match is None:
            continue
        try:
            timestamp = datetime.strptime(match[1], STAMP).replace(tzinfo=timezone.utc)
            if timestamp <= at and stat.S_ISREG(path.lstat().st_mode):
                entries.append((timestamp, path))
        except (ValueError, FileNotFoundError):
            continue
    return sorted(entries, reverse=True)


def tick(source, directory, interval, retain, *, at, force=False):
    require_sqlite_development()
    directory = Path(directory)
    known = archive_entries(directory, at)
    if known and not force and at - known[0][0] < interval:
        return None
    target = directory / ('madar-' + at.strftime(STAMP) + '.sqlite3')
    try:
        operations.snapshot(source, target)
    except FileExistsError:
        # A forced run in the same UTC second can reuse a validated archive.
        if target.is_symlink():
            raise
        operations.verify(target)
    entries = archive_entries(directory, at)
    for _, old in entries[retain:]:
        old.unlink(missing_ok=True)
    return target


def positive(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError('Use a positive whole number.') from None
    if not 1 <= number <= 8760:
        raise argparse.ArgumentTypeError('Use a whole number between 1 and 8760.')
    return number


def main():
    parser = argparse.ArgumentParser(description='MADAR automatic SQLite backups')
    parser.add_argument('--database', default=os.environ.get('MADAR_DATABASE','madar.sqlite3'))
    parser.add_argument('--directory', type=Path, default=os.environ.get('MADAR_BACKUP_DIRECTORY','backups'))
    parser.add_argument('--interval-hours', type=positive, default=os.environ.get('MADAR_BACKUP_INTERVAL_HOURS','24'))
    parser.add_argument('--retain', type=positive, default=os.environ.get('MADAR_BACKUP_RETAIN','7'))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--once', action='store_true')
    mode.add_argument('--healthcheck', action='store_true')
    mode.add_argument('--verify-latest', action='store_true', help='Verify integrity of the latest recent backup (read-only)')
    args = parser.parse_args()
    try:
        require_sqlite_development()
    except ValueError as error:
        parser.exit(1, str(error) + '\n')
    interval = timedelta(hours=args.interval_hours)

    def run_backup(force=False):
        target = tick(args.database,args.directory,interval,args.retain,at=now(),force=force)
        if target:
            print(f'Backup ready: {target.name}',flush=True)

    try:
        if args.healthcheck or args.verify_latest:
            entries = archive_entries(args.directory, now())
            if not entries or now() - entries[0][0] > interval + HEALTH_GRACE:
                parser.exit(1, 'No recent automatic backup.\n')
            if args.verify_latest:
                operations.verify(entries[0][1])
            print(entries[0][1].name)
            return
        args.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if args.once:
            run_backup(force=True)
            return
    except (OSError, ValueError, storage.DatabaseError) as error:
        parser.exit(1, str(error) + '\n')
    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    while not stop.is_set():
        try:
            run_backup()
        except (OSError, ValueError, storage.DatabaseError) as error:
            print(f'Automatic backup failed: {error}',flush=True)
        stop.wait(RETRY_SECONDS)


if __name__ == '__main__':
    main()
