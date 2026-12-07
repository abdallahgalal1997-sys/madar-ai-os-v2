import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from madar import storage


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.path = self.directory / 'storage.sqlite3'

    def test_storage_read_holds_snapshot_and_releases_it_on_failure(self):
        first = self.directory / '001.sql'
        first.write_text("CREATE TABLE items (id INTEGER PRIMARY KEY, label TEXT);", encoding='utf-8')
        storage.migrate(self.path, (first,))
        with closing(storage.connect(self.path)) as reader, closing(storage.connect(self.path)) as writer:
            with self.assertRaisesRegex(RuntimeError, 'stop snapshot'), storage.read(reader):
                self.assertEqual([], storage.rows(reader, 'SELECT label FROM items'))
                with storage.write(writer):
                    self.assertEqual(1, storage.insert_id(writer, 'INSERT INTO items(label) VALUES (?)', 'row; one'))
                self.assertEqual([], storage.rows(reader, 'SELECT label FROM items'))
                raise RuntimeError('stop snapshot')
            self.assertFalse(reader.in_transaction)
            self.assertEqual([{'label':'row; one'}], storage.rows(reader, 'SELECT label FROM items'))

    def test_storage_rolls_back_when_commit_fails_a_deferred_constraint(self):
        with closing(storage.connect(self.path)) as db:
            with storage.write(db):
                db.execute('CREATE TABLE parents (id INTEGER PRIMARY KEY)')
                db.execute("""CREATE TABLE children (id INTEGER REFERENCES parents(id)
                                                      DEFERRABLE INITIALLY DEFERRED)""")
            with self.assertRaises(sqlite3.IntegrityError) as error, storage.write(db):
                db.execute('INSERT INTO children VALUES (1)')
            self.assertEqual('constraint', storage.error_kind(error.exception))
            self.assertFalse(db.in_transaction)
            self.assertIsNone(storage.one(db, 'SELECT id FROM children'))
            with storage.write(db):
                db.execute('INSERT INTO parents VALUES (1)')
                db.execute('INSERT INTO children VALUES (1)')
            self.assertEqual(1, storage.one(db, 'SELECT id FROM children')[0])

    def test_storage_failed_migration_restores_schema_and_version_then_retries(self):
        first = self.directory / '001.sql'
        second = self.directory / '002.sql'
        third = self.directory / '003.sql'
        first.write_text("CREATE TABLE base (note TEXT); INSERT INTO base VALUES ('seed; value');", encoding='utf-8')
        second.write_text("""CREATE TABLE derived (note TEXT);
            CREATE TRIGGER copy_note AFTER INSERT ON base BEGIN
                INSERT INTO derived VALUES (NEW.note || '; first');
                INSERT INTO derived VALUES (NEW.note || '; second');
            END;
            INSERT INTO base VALUES ('event');
        """, encoding='utf-8')
        third.write_text('INSERT INTO missing VALUES (1);', encoding='utf-8')
        storage.migrate(self.path, (first,))
        with self.assertRaises(sqlite3.OperationalError):
            storage.migrate(self.path, (first,second,third))
        with closing(storage.open_readonly(self.path)) as db:
            self.assertEqual(1, storage.schema_version(db))
            self.assertFalse(storage.has_table(db,'derived'))
            self.assertEqual([('seed; value',)], db.execute('SELECT note FROM base').fetchall())
        third.write_text("INSERT INTO base VALUES ('retry');", encoding='utf-8')
        storage.migrate(self.path, (first,second,third))
        storage.migrate(self.path, (first,second,third))
        with closing(storage.open_readonly(self.path)) as db:
            self.assertEqual(3, storage.schema_version(db))
            self.assertEqual([('event; first',),('event; second',),('retry; first',),('retry; second',)],
                             db.execute('SELECT note FROM derived ORDER BY rowid').fetchall())
