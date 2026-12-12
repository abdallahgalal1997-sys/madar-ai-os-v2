import unittest
from madar import core, stock_dispatch_incidents as incident


class IncidentContractTests(unittest.TestCase):
    def problem(self, code, operation, *args):
        with self.assertRaises(core.Problem) as exc:
            operation(*args)
        self.assertEqual(code,exc.exception.code)

    def test_reporting_does_not_settle_and_validates_bounds(self):
        self.assertEqual((2,'short'),incident.report_details({'remaining':3},{'qty':2,'reason':' short '}))
        self.problem('stock_dispatch_quantity_exceeded',incident.report_details,{'remaining':1},{'qty':2,'reason':'short'})
        self.problem('invalid_qty',incident.report_details,{'remaining':3},{'qty':True,'reason':'short'})
        self.problem('invalid_stock_incident',incident.report_details,{'remaining':3},{'qty':2,'reason':'short','stock':9})

    def test_partial_approval_and_dismissal(self):
        record={'qty':3,'status':'pending'}
        self.assertEqual(('approved',1,'confirmed'),incident.review_details({'remaining':2},record,'approve',{'qty':1,'reason':'confirmed'}))
        self.assertEqual(('dismissed',0,'arrived'),incident.review_details({'remaining':0},record,'dismiss',{'reason':'arrived'}))
        self.problem('stock_incident_quantity_exceeded',incident.review_details,{'remaining':2},record,'approve',{'qty':3,'reason':'confirmed'})
        self.problem('stock_incident_quantity_exceeded',incident.review_details,{'remaining':4},record,'approve',{'qty':4,'reason':'confirmed'})

    def test_missing_reviewed_and_invalid_review(self):
        data={'qty':1,'reason':'confirmed'}
        self.problem('stock_incident_not_found',incident.review_details,{'remaining':1},None,'approve',data)
        self.problem('stock_incident_reviewed',incident.review_details,{'remaining':1},{'qty':1,'status':'approved'},'approve',data)
        self.problem('invalid_stock_incident',incident.review_details,{'remaining':1},{'qty':1,'status':'pending'},'dismiss',data)
