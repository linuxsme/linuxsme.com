#!/usr/bin/env python3
"""Interactive local WordPress authorization. Never run through an AI/tool terminal with real secrets."""
import argparse
import getpass
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import time
import unittest
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPSHandler
from urllib.error import HTTPError, URLError
from traffic_report import API, NoRedirect, ReportError, token_file, validate_site, parse_visits

from settings import CLIENT_ID, SITE as SITE_ID, require_config
REDIRECT = "http://localhost:8080/callback"
SCOPES = {'sites', 'stats'}

class LoginError(Exception):
    pass

def authorization_url(state):
    return 'https://public-api.wordpress.com/oauth2/authorize?' + urlencode({
        'client_id': CLIENT_ID, 'redirect_uri': REDIRECT, 'response_type': 'code',
        'scope': 'sites stats', 'blog': SITE_ID, 'state': state})

def callback_code(path, expected_state):
    url = urlsplit(path)
    if url.scheme or url.netloc or url.path != '/callback' or len(path) > 8192:
        raise LoginError('Wrong callback path.')
    query = parse_qs(url.query, keep_blank_values=True, max_num_fields=20)
    states = query.get('state', [])
    if len(states) != 1 or not secrets.compare_digest(states[0], expected_state):
        raise LoginError('Callback state validation failed. No token requested.')
    if 'error' in query:
        raise LoginError('Authorization was denied or failed at WordPress.')
    codes = query.get('code', [])
    if len(codes) != 1 or not codes[0] or len(codes[0]) > 2048:
        raise LoginError('Missing or ambiguous authorization code.')
    return codes[0]

def callback_handler(state):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)
        def log_message(self, *_args):
            pass  # Request URLs contain a temporary code: never log them.
        def reply(self, status, text):
            body = ('<!doctype html><meta charset="utf-8"><title>your site authorization</title><p>' + text + '</p>').encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            if self.headers.get('Host') != 'localhost:8080':
                self.reply(400, 'Unexpected callback host.'); return
            try:
                code = callback_code(self.path, state)
            except (LoginError, ValueError):
                self.reply(400, 'Authorization callback not accepted. Return to the terminal; no credentials were displayed.')
                # A matching-state denial ends the flow; invalid unsolicited requests do not.
                try:
                    query = parse_qs(urlsplit(self.path).query, max_num_fields=20)
                    if query.get('state') == [state] and 'error' in query:
                        self.server.failure = 'Authorization was denied at WordPress.'
                except ValueError:
                    pass
                return
            self.server.code = code
            self.reply(200, 'Callback received. You may close this tab. Check your terminal for token validation and saving results.')
    return Handler

class ExclusiveServer(HTTPServer):
    allow_reuse_address = False
    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

def exchange_code(code, secret):
    body = urlencode({'client_id': CLIENT_ID, 'client_secret': secret, 'code': code,
                      'grant_type': 'authorization_code', 'redirect_uri': REDIRECT}).encode('ascii')
    opener = build_opener(HTTPSHandler(context=ssl.create_default_context()), NoRedirect())
    req = Request('https://public-api.wordpress.com/oauth2/token', data=body,
                  headers={'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json'}, method='POST')
    try:
        with opener.open(req, timeout=30) as response:
            raw = response.read(65537)
            if len(raw) > 65536:
                raise LoginError('Unexpectedly large token response.')
            data = json.loads(raw)
    except HTTPError as error:
        raise LoginError(f'Token exchange failed (HTTP {error.code}). Check the registered callback and local Client Secret. Response body withheld.') from None
    except (URLError, OSError, ValueError, ReportError):
        raise LoginError('Token exchange network/TLS/JSON error. Sensitive response details withheld.') from None
    return validate_token_response(data)

def validate_token_response(data):
    if not isinstance(data, dict) or data.get('error'):
        raise LoginError('WordPress did not return a successful token response.')
    token = data.get('access_token')
    if not isinstance(token, str) or not token or any(c.isspace() for c in token):
        raise LoginError('Missing or invalid bearer token.')
    if data.get('token_type', '').lower() != 'bearer':
        raise LoginError('Unexpected token type.')
    if str(data.get('blog_id')) != SITE_ID:
        raise LoginError('Token is not scoped to the intended your site site.')
    scopes = set(str(data.get('scope', '')).replace(',', ' ').split())
    if scopes != SCOPES:
        raise LoginError('Returned scopes differ from requested sites/stats. Token not stored; review the app permissions.')
    return token

def save_token(token, destination, replace=False):
    if os.name != 'nt':
        raise LoginError('Encrypted credential storage requires Windows.')
    if destination.exists() and not replace:
        raise LoginError('A credential already exists. Use --replace-token only to intentionally replace it.')
    # Native DPAPI replaces the unsigned PowerShell storage script; no policy changes.
    from windows_credentials import store_token, StorageError
    try:
        store_token(token, destination, replace)
    except StorageError as error:
        raise LoginError(str(error)) from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--replace-token', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(LoginTests)
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    if os.name != 'nt' or not sys.stdin.isatty():
        print('Run this helper in your own interactive Windows terminal. Never send the Client Secret to chat.', file=sys.stderr)
        return 2
    try:
        require_config()
        destination = token_file()
        if destination.exists() and not args.replace_token:
            raise LoginError('A credential already exists. No login started. Use --replace-token only if intended.')
        state = secrets.token_urlsafe(32)
        with ExclusiveServer(('127.0.0.1', 8080), callback_handler(state)) as server:
            server.timeout = 1
            server.code = None; server.failure = None
            print('Client ID: ' + CLIENT_ID + '\nCallback: ' + REDIRECT)
            print('This requests sites/stats access to your site only. No publishing permissions are requested.')
            secret = getpass.getpass('Client Secret (hidden; paste only in THIS terminal): ').strip()
            if not secret or any(c.isspace() for c in secret):
                raise LoginError('Empty or malformed Client Secret. Nothing saved.')
            print('\nOpen this authorization URL in your browser on this same computer:')
            print(authorization_url(state))
            print('\nReview the site and permissions, then approve. Waiting up to five minutes...')
            deadline = time.monotonic() + 300
            while not server.code and not server.failure and time.monotonic() < deadline:
                server.handle_request()
            if server.failure:
                raise LoginError(server.failure)
            if not server.code:
                raise LoginError('Callback timeout. Nothing stored. Retry the helper; do not paste the callback URL into chat.')
            token = exchange_code(server.code, secret)
            secret = None; server.code = None
        print('Validating read-only site identity, timezone and Stats access...')
        api = API(token)
        validate_site(api.get('v1.1', options='timezone'))
        parse_visits(api.get('v1', '/stats/visits', unit='day', quantity=2))
        save_token(token, destination, args.replace_token)
        token = None
        print('Authorization validated and token encrypted for this Windows user. No secrets were printed.')
        print('Next: python .\\traffic_report.py, then .\\install-schedule.ps1 after a complete report succeeds.')
        print('The daily schedule is NOT installed by this login helper.')
        return 0
    except (LoginError, ReportError, ValueError) as error:
        print('ERROR: ' + str(error), file=sys.stderr); return 2
    except (OSError, subprocess.SubprocessError):
        print('ERROR: Local callback port/storage/process failed. No raw diagnostic secrets displayed.', file=sys.stderr); return 2
    except (KeyboardInterrupt, EOFError):
        print('\nLogin cancelled. No schedule installed.', file=sys.stderr); return 2

class LoginTests(unittest.TestCase):
    def test_authorization_url(self):
        q=parse_qs(urlsplit(authorization_url('random-state')).query)
        self.assertEqual(q['client_id'],[CLIENT_ID]); self.assertEqual(q['redirect_uri'],[REDIRECT])
        self.assertEqual(q['scope'],['sites stats']); self.assertEqual(q['response_type'],['code'])
    def test_good_callback(self):
        self.assertEqual(callback_code('/callback?state=s&code=c','s'),'c')
    def test_wrong_state(self):
        with self.assertRaises(LoginError): callback_code('/callback?state=x&code=c','s')
    def test_duplicate_state(self):
        with self.assertRaises(LoginError): callback_code('/callback?state=s&state=s&code=c','s')
    def test_duplicate_code(self):
        with self.assertRaises(LoginError): callback_code('/callback?state=s&code=c&code=d','s')
    def test_wrong_path(self):
        with self.assertRaises(LoginError): callback_code('/other?state=s&code=c','s')
    def test_denial(self):
        with self.assertRaises(LoginError): callback_code('/callback?state=s&error=access_denied','s')
    def test_token_validation(self):
        d={'access_token':'synthetic-test-only','token_type':'bearer','blog_id':SITE_ID,'scope':'sites stats'}
        self.assertEqual(validate_token_response(d),'synthetic-test-only')
        for extra in ({'blog_id':0},{'scope':'global'},{'scope':'sites stats posts'},{'token_type':'other'},{'access_token':''}):
            with self.subTest(extra=extra), self.assertRaises(LoginError):validate_token_response(dict(d,**extra))
    def test_secret_not_in_authorization_url(self):
        self.assertNotIn('client_secret', authorization_url('s'))

if __name__ == '__main__':
    sys.exit(main())
