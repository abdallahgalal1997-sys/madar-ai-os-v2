"""Shared schedule contract; no PostgreSQL dependency for these unit tests."""
from datetime import date
import unittest
from madar import core, stock_custody


class StockScheduleContractTests(unittest.TestCase):
    def record(self, **changes):
        return dict({'expected_on': date(2026, 12, 15), 'schedule_revision': 2,
                     'status': 'posted', 'remaining': 1}, **changes)

    def test_postgres_date_and_sqlite_text_have_identical_semantics(self):
        for value in (date(2026, 12, 15), '2026-12-15'):
            record = self.record(expected_on=value)
            self.assertEqual(('2026-12-15', '2026-12-16', 3), stock_custody.schedule_change(
                record, {'expected_on': '2026-12-16', 'revision': 2}))
            self.assertEqual(('2026-12-15', '2026-12-15', 2), stock_custody.schedule_change(
                record, {'expected_on': '2026-12-15', 'revision': 2}))

    def test_pending_can_clear_date(self):
        self.assertEqual(('2026-12-15', None, 3), stock_custody.schedule_change(
            self.record(status='pending', remaining=0), {'expected_on': None, 'revision': 2}))

    def test_stale_and_closed_are_rejected(self):
        for record, rev, code in ((self.record(), 1, 'stock_schedule_changed'),
                                  (self.record(remaining=0), 2, 'stock_dispatch_closed'),
                                  (None, 2, 'stock_dispatch_not_found')):
            with self.subTest(code=code), self.assertRaises(core.Problem) as error:
                stock_custody.schedule_change(record, {'expected_on': None, 'revision': rev})
            self.assertEqual(code, error.exception.code)

    def test_invalid_data(self):
        for data in ({'expected_on': '2026-02-30', 'revision': 2},
                     {'expected_on': None, 'revision': True}, {'expected_on': None, 'revision': -1},
                     {'expected_on': None, 'revision': 2, 'stock': 100}, {'revision': 2}):
            with self.subTest(data=data), self.assertRaises(core.Problem) as error:
                stock_custody.schedule_change(self.record(), data)
            self.assertEqual(400, error.exception.status)
