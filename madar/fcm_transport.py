"""FCM HTTP v1 data-only transport. Explicit, optional and not started by staging.
Server credentials remain in protected environment; no token or response body is logged.
Reference: https://firebase.google.com/docs/cloud-messaging/send/v1-api
"""
import http.client
import json
import os
import re

SCOPE='https://www.googleapis.com/auth/firebase.messaging'
HOST='fcm.googleapis.com'
FIELDS={'company','device','revision','event_id'}


def _http(path,access,payload):
    connection=http.client.HTTPSConnection(HOST,timeout=10)
    try:
        connection.request('POST',path,body=json.dumps(payload,separators=(',',':')).encode(),
                           headers={'Authorization':'Bearer '+access,'Content-Type':'application/json'})
        response=connection.getresponse()
        raw=response.read(65537)
        if len(raw)>65536:raise ValueError('FCM response too large')
        return response.status,response.getheader('Retry-After'),json.loads(raw)
    finally:
        connection.close()


class FCMTransport:
    def __init__(self,project,access_token,request=_http):
        if not isinstance(project,str) or not re.fullmatch(r'[a-z][a-z0-9-]{4,28}[a-z0-9]',project):
            raise ValueError('Explicit valid FCM project required.')
        self.path='/v1/projects/'+project+'/messages:send'
        self.access_token=access_token;self.request=request

    @classmethod
    def from_environment(cls):
        # Explicit credentials and project lock. Never discover/use an unrelated
        # ambient credential or fall back to a legacy server key.
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request
        project=os.environ.get('MADAR_FCM_PROJECT_ID','')
        path=os.environ.get('GOOGLE_APPLICATION_CREDENTIALS','')
        if not project or not path:raise ValueError('Authorized FCM project and credentials are required.')
        credentials=service_account.Credentials.from_service_account_file(path,scopes=[SCOPE])
        if credentials.project_id!=project:raise ValueError('FCM credential project mismatch.')
        def access():
            if not credentials.valid:credentials.refresh(Request())
            return credentials.token
        return cls(project,access)

    def __call__(self,token,payload):
        if set(payload)!=FIELDS or any(not isinstance(v,str) or len(v)>100 for v in payload.values()):
            raise ValueError('Invalid opaque FCM message.')
        message={'message':{'token':token,'data':dict(payload),
                            'android':{'priority':'normal','ttl':'3600s','restricted_package_name':'com.madar.field'}}}
        try:status,after,body=self.request(self.path,self.access_token(),message)
        except (OSError,ValueError,TypeError):return {'status':'retry'}
        if status==200 and isinstance(body,dict) and re.fullmatch(r'[A-Za-z0-9_:/.-]{1,200}',str(body.get('name',''))):
            return {'status':'accepted','id':body['name']}
        error=body.get('error',{}) if isinstance(body,dict) else {}
        details=error.get('details',[]) if isinstance(error,dict) else []
        codes={item.get('errorCode') for item in details if isinstance(item,dict) and item.get('@type')=='type.googleapis.com/google.firebase.fcm.v1.FcmError'}
        if status==404 and 'UNREGISTERED' in codes:return {'status':'invalid_token'}
        if 'SENDER_ID_MISMATCH' in codes or status==400:return {'status':'permanent'}
        # Auth/project misconfiguration is not proof that a client's token is invalid.
        try:retry=max(60 if status==429 else 0,min(3600,max(0,int(after))))
        except (ValueError,TypeError):retry=60 if status==429 else 0
        return {'status':'retry','retry_after':retry}
