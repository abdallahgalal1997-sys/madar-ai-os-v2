"""Release evidence tests; passing never authorizes a production launch."""
import io
import unittest
from tools.run_staging_acceptance import EvidenceResult, acceptance_complete, unique_suite


def execute(*methods):
    fixture = type('Fixture', (unittest.TestCase,), {f'test_{i}': f for i, f in enumerate(methods)})
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(fixture)
    return unittest.TextTestRunner(stream=io.StringIO(), resultclass=EvidenceResult).run(suite)


def passed(self):
    self.assertTrue(True)


def skipped(self):
    self.skipTest('optional browser or push dependency missing')


@unittest.expectedFailure
def expected_failure(self):
    self.fail('known unresolved defect')


class EvidenceGateTests(unittest.TestCase):
    def test_all_cases_required(self):
        result = execute(passed, passed)
        self.assertTrue(acceptance_complete(result, 2))
        self.assertFalse(acceptance_complete(result, 3))
        self.assertFalse(acceptance_complete(execute(), 0))

    def test_non_postgres_skip_blocks_staging(self):
        result = execute(passed, skipped)
        self.assertTrue(result.wasSuccessful())
        self.assertFalse(acceptance_complete(result, 2))

    def test_expected_failure_blocks_staging(self):
        result = execute(passed, expected_failure)
        self.assertTrue(result.wasSuccessful())
        self.assertFalse(acceptance_complete(result, 2))
        self.assertEqual(result.cases[-1]['status'], 'expected_failure')

    def test_duplicate_imported_cases_execute_once(self):
        class Unique(unittest.TestCase):
            def test_one(self): pass
            def test_two(self): pass
        loader = unittest.TestLoader()
        suite = unittest.TestSuite([loader.loadTestsFromTestCase(Unique), loader.loadTestsFromTestCase(Unique)])
        result = unique_suite(suite)
        self.assertEqual(suite.countTestCases(), 4)
        self.assertEqual(result.countTestCases(), 2)
        self.assertEqual(len({t.id() for t in result}), 2)
