import base64
import io
import unittest
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

from madar import core, customer_workbook
import test_workflows
from openpyxl import Workbook


def workbook(rows, second=None):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    if second:
        sheet = book.create_sheet('Second')
        for row in second:
            sheet.append(row)
    stream = io.BytesIO()
    book.save(stream)
    return base64.b64encode(stream.getvalue()).decode('ascii')


class WorkbookTests(unittest.TestCase):
    def setUp(self):
        self.f = test_workflows.FlowTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.c, self.o = self.f.approval, self.f.owner_b
        self.url = self.c + '/customers/import'

    def post(self, suffix, data, user=None, expected=200, key=None):
        return self.f.request(self.url + suffix, user or self.o, data, key, expected=expected)[0]

    def test_real_xlsx_mapping_preview_and_import(self):
        file = workbook([['Address','Phone','Name'],['طنطا','01012345678','عميل جديد'],['','','']],
                        [['Name','Address'],['عميل آخر','المحلة']])
        parsed = self.post('/workbook', {'file':file,'sheet':0})
        self.assertEqual(parsed['headers'], ['Address','Phone','Name'])
        self.assertEqual(parsed['rows'], [{'row':2,'cells':['طنطا','01012345678','عميل جديد']}])
        self.assertEqual(self.post('/workbook', {'file':file,'sheet':1})['rows'][0]['cells'], ['عميل آخر','المحلة'])
        payload = {'rep':self.f.rep_id, 'items':[dict(zip(('address','phone','name'),r['cells'])) for r in parsed['rows']]}
        self.assertEqual(self.post('/preview',payload), {'count':1,'valid_count':1,'errors':[]})
        self.assertEqual(self.f.request(self.c+'/receivables?status=all',self.o)[0]['count'],0)
        key=uuid4(); result=self.post('',payload,key=key)
        self.assertEqual(result,self.post('',payload,key=key))
        rows=self.f.request(self.c+'/receivables?status=all',self.f.rep)[0]['items']
        self.assertEqual([(r['name'],r['phone'],r['address']) for r in rows],[('عميل جديد','01012345678','طنطا')])
        self.assertEqual(self.f.request(self.f.direct+'/receivables?status=all',self.f.owner_a)[0]['count'],0)

    def test_preview_invalid_duplicate_and_atomic_recheck(self):
        self.f.request(self.c+'/customers',self.o,{'name':'existing','phone':'01012345678'})
        file=workbook([['Name','Phone','Address'],['good','01055555555',''],['existing','',''],['numeric',1012345678,''],['formula','=1+1','']])
        parsed=self.post('/workbook',{'file':file,'sheet':0})
        payload={'rep':None,'items':[dict(zip(('name','phone','address'),r['cells'])) for r in parsed['rows']]}
        result=self.post('/preview',payload)
        self.assertEqual(result['valid_count'],1)
        self.assertEqual([(e['index'],e['error']) for e in result['errors']],[(1,'customer_import_duplicate'),(2,'invalid_phone'),(3,'invalid_phone')])
        self.post('',payload,expected=409,key=uuid4())
        good={'rep':None,'items':[payload['items'][0]]}
        self.assertEqual(self.post('/preview',good)['valid_count'],1)
        self.f.request(self.c+'/customers',self.o,{'name':'another','phone':'01055555555'})
        self.post('',good,expected=409,key=uuid4())
        self.assertEqual(self.f.request(self.c+'/receivables?status=all',self.o)[0]['count'],2)

    def test_access_limits_and_malformed_files(self):
        payload={'file':workbook([['Name'],['x']]),'sheet':0}
        for user in (self.f.rep,self.f.accountant):
            self.post('/workbook',payload,user=user,expected=403)
            self.post('/preview',{'items':[{'name':'x','phone':'','address':''}],'rep':None},user=user,expected=403)
        self.post('/workbook',payload,user=self.f.owner_a,expected=404)
        self.post('/workbook',{'file':'bad','sheet':0},expected=400)
        self.post('/workbook',{'file':payload['file'],'sheet':1},expected=400)
        self.post('/workbook',{'file':workbook([['Name']]+[['x']]*101),'sheet':0},expected=400)
        self.post('/workbook',{'file':workbook([['a']*31,['b']*31]),'sheet':0},expected=400)

    def test_full_batch_and_phone_normalization(self):
        items=[{'name':f'عميل {i}','phone':'','address':'طنطا'} for i in range(100)]
        payload={'items':items,'rep':None}
        self.assertEqual(self.post('/preview',payload)['valid_count'],100)
        self.assertEqual(self.post('',payload,key=uuid4())['count'],100)
        self.assertEqual(self.f.request(self.c+'/receivables?status=all',self.o)[0]['count'],100)
        self.post('/preview',{'items':items+[items[0]],'rep':None},expected=400)
        dup={'items':[{'name':'unique','phone':'٠١٠١٢٣٤٥٦٧٨','address':''},{'name':'different','phone':'01012345678','address':''}],'rep':None}
        self.assertEqual(self.post('/preview',dup)['errors'][0]['error'],'customer_import_duplicate')

    def test_expanded_zip_rejected(self):
        buffer=io.BytesIO()
        with ZipFile(buffer,'w',compression=ZIP_DEFLATED) as archive:
            archive.writestr('[Content_Types].xml','x')
            archive.writestr('xl/workbook.xml','x')
            archive.writestr('xl/oversize.xml',' '* (customer_workbook.MAX_EXPANDED_BYTES+1))
        with self.assertRaises(core.Problem) as ctx:
            customer_workbook.inspect({'file':base64.b64encode(buffer.getvalue()).decode(),'sheet':0})
        self.assertEqual(ctx.exception.code,'invalid_customer_workbook')
