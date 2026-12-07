import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from madar import web_push


@unittest.skipUnless(importlib.util.find_spec('pywebpush'), 'Optional Push dependencies are not installed')
class WebPushProviderTests(unittest.TestCase):
    def test_provider_builds_encrypted_vapid_request_without_following_redirects(self):
        import requests
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / 'push.env'
            web_push.create_keys(target)
            keys = dict(line.split('=',1) for line in target.read_text().splitlines())
            self.assertEqual(0o600,target.stat().st_mode & 0o777)
            with self.assertRaises(FileExistsError):
                web_push.create_keys(target)
        browser_curve = ec.generate_private_key(ec.SECP256R1())
        public = browser_curve.public_key().public_bytes(Encoding.X962,PublicFormat.UncompressedPoint)
        device = {'company':'tenant-secret-test','endpoint':'https://fcm.googleapis.com/fcm/send/browser-test',
                  'auth':web_push.b64(b'a'*16),'p256dh':web_push.b64(public)}
        response = requests.Response()
        response.status_code = 201
        with patch.dict(os.environ,keys), patch.object(requests.Session,'request',return_value=response) as post:
            send = web_push.provider(keys['MADAR_WEB_PUSH_PRIVATE_KEY'],'https://madar.example.test')
            self.assertEqual(201,send(device,123))
            kwargs = post.call_args.kwargs
            headers = {key.lower():str(value) for key,value in kwargs['headers'].items()}
            self.assertEqual('aes128gcm',headers['content-encoding'])
            self.assertTrue(headers['authorization'].startswith('vapid '))
            self.assertEqual('madar-123',headers['topic'])
            self.assertFalse(kwargs['allow_redirects'])
            self.assertNotIn(b'tenant-secret-test',kwargs['data'])
