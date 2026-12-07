import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from madar import backup_worker, core, operations


class AutomaticBackupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.database = self.root / 'live.sqlite3'
        self.archives = self.root / 'archives'
        self.archives.mkdir()
        self.start = datetime(2026, 11, 30, 6, tzinfo=timezone.utc)
        self.interval = timedelta(days=1)
        core.initialize(self.database)

    def tick(self, date, retain=2, **options):
        return backup_worker.tick(self.database,self.archives,self.interval,retain,at=date,**options)

    def test_schedule_survives_restart_and_rotates_only_worker_archives(self):
        first = self.tick(self.start)
        self.assertIsNone(self.tick(self.start + timedelta(hours=23,minutes=59)))
        self.assertEqual(first, self.tick(self.start, force=True))
        second = self.tick(self.start + self.interval)
        external = self.archives / 'exported-manually.sqlite3'
        external.write_text('operator file')
        link = self.archives / 'madar-20200101T000000Z.sqlite3'
        link.symlink_to(external)
        third = self.tick(self.start + 2*self.interval)
        self.assertFalse(first.exists())
        self.assertTrue(second.exists())
        self.assertTrue(third.exists())
        self.assertTrue(link.is_symlink())
        self.assertEqual('operator file', external.read_text())
        self.assertEqual(len(core.MIGRATIONS),operations.verify(third))
        self.assertEqual(0o600,third.stat().st_mode & 0o777)

    def test_failed_copy_preserves_last_known_backup(self):
        first = self.tick(self.start,retain=1)
        missing = self.root / 'missing.sqlite3'
        with self.assertRaises(sqlite3.OperationalError):
            backup_worker.tick(missing,self.archives,self.interval,1,at=self.start+self.interval)
        self.assertEqual([first],list(self.archives.iterdir()))
        self.assertEqual(len(core.MIGRATIONS),operations.verify(first))

    def test_worker_cli_saves_live_data_and_reports_latest_file(self):
        env = dict(os.environ,MADAR_DATABASE=str(self.database),MADAR_BACKUP_DIRECTORY=str(self.archives),
                   MADAR_BACKUP_INTERVAL_HOURS='24',MADAR_BACKUP_RETAIN='7')
        command = [sys.executable,'-m','madar.backup_worker']
        before = subprocess.run(command+['--healthcheck'],env=env,capture_output=True,text=True,check=False)
        self.assertEqual(1,before.returncode)
        with closing(core.connect(self.database)) as live:
            with core.write(live):
                live.execute("INSERT INTO companies VALUES ('company','Company')")
            run = subprocess.run(command+['--once'],env=env,capture_output=True,text=True,check=True)
            self.assertIn('Backup ready:',run.stdout)
        check = subprocess.run(command+['--healthcheck'],env=env,capture_output=True,text=True,check=True)
        latest = self.archives / check.stdout.strip()
        with closing(operations.open_readonly(latest)) as db:
            self.assertEqual('Company',db.execute('SELECT name FROM companies').fetchone()[0])

    def test_verify_latest_rejects_corrupt_archive(self):
        env = dict(os.environ,MADAR_DATABASE=str(self.database),MADAR_BACKUP_DIRECTORY=str(self.archives))
        command = [sys.executable,'-m','madar.backup_worker']
        subprocess.run(command+['--once'],env=env,capture_output=True,check=True)
        valid = subprocess.run(command+['--verify-latest'],env=env,capture_output=True,text=True,check=True)
        latest = self.archives / valid.stdout.strip()
        latest.write_bytes(b'corrupt')
        bad = subprocess.run(command+['--verify-latest'],env=env,capture_output=True,text=True)
        self.assertEqual(1,bad.returncode)
        self.assertEqual(b'corrupt',latest.read_bytes())
