import unittest
from madar.fcm_transport import FCMTransport


class FCMTransportTests(unittest.TestCase):
    def test_data_only_payload_and_error_classification(self):
        calls=[]
        payload=dict(company='synthetic-company',device='synthetic-device',revision='1',event_id='42')
        def transport(path,token,body):
            calls.append((path,token,body));return response[0]
        response=[(200,None,{'name':'projects/test-project/messages/42'})]
        fcm=FCMTransport('test-project',lambda:'synthetic-access',transport)
        self.assertEqual('accepted',fcm('synthetic-registration-token',payload)['status'])
        path,_,body=calls[0]
        self.assertEqual('/v1/projects/test-project/messages:send',path)
        self.assertEqual(payload,body['message']['data'])
        self.assertEqual('com.madar.field',body['message']['android']['restricted_package_name'])
        self.assertNotIn('notification',body['message'])
        response[0]=(404,None,{'error':{'details':[{'@type':'type.googleapis.com/google.firebase.fcm.v1.FcmError','errorCode':'UNREGISTERED'}]}})
        self.assertEqual('invalid_token',fcm('synthetic-registration-token',payload)['status'])
        response[0]=(404,None,{'error':{'status':'NOT_FOUND'}})
        self.assertEqual('retry',fcm('synthetic-registration-token',payload)['status'])
        response[0]=(429,'120',{})
        self.assertEqual({'status':'retry','retry_after':120},fcm('synthetic-registration-token',payload))
        response[0]=(401,None,{})
        self.assertEqual('retry',fcm('synthetic-registration-token',payload)['status'])
        response[0]=(400,None,{})
        self.assertEqual('permanent',fcm('synthetic-registration-token',payload)['status'])
        with self.assertRaises(ValueError):fcm('synthetic-registration-token',{**payload,'customer':'private'})
        with self.assertRaises(ValueError):FCMTransport('https://other.test',lambda:'synthetic-access',transport)
