import argparse
import json
import re
import ssl
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, build_opener

from madar import __version__

TIMEOUT = 5
MAX_RESPONSE = 1024 * 1024


class CheckError(Exception):
    def __init__(self, message, *, retryable=False):
        super().__init__(message)
        self.retryable = retryable


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def origin_url(value, allow_local_http=False):
    try:
        url = urlsplit(value)
        host = url.hostname
        port = url.port
        local_http = allow_local_http and url.scheme == 'http' and host in ('localhost','127.0.0.1','::1')
        if (not host or not (url.scheme == 'https' or local_http) or url.username is not None
                or url.password is not None or url.path not in ('','/') or url.query or url.fragment
                or any(char.isspace() for char in value) or port == 0):
            raise ValueError()
    except ValueError:
        raise CheckError('Provide an HTTPS origin, such as https://madar.example.com.') from None
    network_host = f'[{host}]' if ':' in host else host
    default_port = 443 if url.scheme == 'https' else 80
    suffix = f':{port}' if port is not None and port != default_port else ''
    return f'{url.scheme}://{network_host}{suffix}'


def get(opener, url):
    try:
        try:
            response = opener.open(url,timeout=TIMEOUT)
        except HTTPError as error:
            response = error
        with response:
            body = response.read(MAX_RESPONSE+1)
            if len(body) > MAX_RESPONSE:
                raise CheckError(f'Response exceeded the check size limit at {url}.')
            return response.code,response.headers,body
    except URLError as error:
        if isinstance(error.reason,ssl.SSLCertVerificationError):
            raise CheckError(f'TLS certificate validation failed for {url}: {error.reason}') from None
        raise CheckError(f'Could not reach {url}: {error.reason}',retryable=True) from None
    except (TimeoutError, OSError) as error:
        raise CheckError(f'Could not reach {url}: {error}',retryable=True) from None


def expect_status(response, expected, route):
    code, headers, body = response
    if code != expected:
        raise CheckError(f'{route} returned HTTP {code}; expected {expected}.',
                         retryable=code in (429,502,503,504))
    return headers,body


def expect_json(response, status, route, expected):
    headers,body = expect_status(response,status,route)
    try:
        payload = json.loads(body)
    except (ValueError,UnicodeError):
        raise CheckError(f'{route} did not return valid JSON.') from None
    if headers.get_content_type()!='application/json' or payload!=expected:
        raise CheckError(f'{route} returned an unexpected response.')
    return headers


def check(origin, *, expected=__version__, ca_file=None, verify_redirect=False, verify_push=False):
    context = ssl.create_default_context(cafile=ca_file)
    opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context), NoRedirect())
    if verify_redirect:
        url = urlsplit(origin)
        if url.scheme != 'https' or url.port not in (None,443):
            raise CheckError('HTTP redirect checks require the public HTTPS origin on port 443.')
        insecure = 'http://' + url.netloc.removesuffix(':443') + '/'
        code, headers, _ = get(opener,insecure)
        target = headers.get('Location','')
        if code not in (301,302,307,308) or urljoin(insecure,target).rstrip('/') != origin.rstrip('/'):
            raise CheckError('HTTP does not redirect to the configured HTTPS origin.')
    expect_json(get(opener,origin+'/healthz'),200,'/healthz',{'status':'ok'})
    info = expect_json(get(opener,origin+'/readyz'),200,'/readyz',{'status':'ready'})
    if info.get('X-Madar-Release') != expected:
        raise CheckError(f"Unexpected release: {info.get('X-Madar-Release','missing')}; expected {expected}.")
    if origin.startswith('https://') and not re.search(
            r'(?:^|;)\s*max-age\s*=\s*[1-9]\d*(?:\s*;|\s*$)',
            info.get('Strict-Transport-Security',''), re.IGNORECASE):
        raise CheckError('HTTPS responded without an active Strict-Transport-Security header.')
    _, root = expect_status(get(opener,origin + '/'),200,'/')
    if b'id="workspace"' not in root or b'src="/app.js"' not in root:
        raise CheckError('The origin did not serve the MADAR interface.')
    for route, expected_type in (('/app.js','text/javascript'),('/style.css','text/css')):
        headers, body = expect_status(get(opener, origin+route),200,route)
        if headers.get_content_type() != expected_type or headers.get('X-Madar-Release') != expected or not body:
            raise CheckError(f'{route} failed the static asset check.')
    expect_json(get(opener,origin+'/api/v1/me'),401,'/api/v1/me',{'error':'login_required'})
    if verify_push:
        if not origin.startswith('https://'):
            raise CheckError('Push readiness requires HTTPS.')
        headers, body = expect_status(get(opener,origin+'/sw.js'),200,'/sw.js')
        if headers.get_content_type() != 'text/javascript' or headers.get('X-Madar-Release') != expected or not body:
            raise CheckError('/sw.js failed the Service Worker check.')
        response = get(opener,origin+'/push-readyz')
        if response[0] == 503:
            try:
                disabled = json.loads(response[2]) == {'status':'disabled'}
            except (ValueError,UnicodeError):
                disabled = False
            if disabled:
                raise CheckError('Web Push is disabled. Check MADAR_WEB_PUSH_PUBLIC_KEY and HTTPS configuration.')
            raise CheckError('Web Push worker is unavailable or uses a different public key.',retryable=True)
        expect_json(response,200,'/push-readyz',{'status':'ready'})
    return info['X-Madar-Release']


def main():
    parser = argparse.ArgumentParser(description='Read-only check of an independently hosted MADAR deployment')
    parser.add_argument('origin')
    parser.add_argument('--expect-release', default=__version__)
    parser.add_argument('--ca-file',help='CA certificates for an installation using a private certificate authority')
    parser.add_argument('--verify-redirect',action='store_true')
    parser.add_argument('--verify-push',action='store_true',help='Check the Service Worker asset and Push worker readiness')
    parser.add_argument('--allow-http-loopback',action='store_true')
    parser.add_argument('--wait',type=int,default=0,metavar='SECONDS')
    args = parser.parse_args()
    if args.wait < 0:
        parser.error('--wait requires a non-negative number of seconds.')
    try:
        origin = origin_url(args.origin, args.allow_http_loopback)
        deadline = monotonic()+args.wait
        while True:
            try:
                release = check(origin,expected=args.expect_release,ca_file=args.ca_file,
                                verify_redirect=args.verify_redirect,verify_push=args.verify_push)
                break
            except CheckError as error:
                time_left = deadline-monotonic()
                if not error.retryable or time_left <= 0:
                    raise
                sleep(min(2,time_left))
    except (CheckError, OSError) as error:
        parser.exit(1, f'Deployment check failed: {error}\n')
    print(f'MADAR {release} passed deployment checks at {origin}.')


if __name__ == '__main__':
    main()
