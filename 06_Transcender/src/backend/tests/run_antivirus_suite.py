#!/usr/bin/env python3
"""Isolated antivirus regression suite; run in a dedicated Python process.

Uses real Pydantic, antivirus adapter and upload service. ClamAV, persistence,
encryption, MIME inspection and notifications are mocked. All files are temporary.
Does not import application settings, read .env/Vault or use encryption keys.
Requires the backend dependencies. From src, with its image already built:

    docker run --rm --network none --read-only --tmpfs /tmp \
      -v "$PWD/backend:/app:ro" -w /app --entrypoint python backend:IO_moon \
      -B tests/run_antivirus_suite.py

Does not validate live ClamAV, HTTP routing, authentication or PostgreSQL.
"""

import asyncio
import io
import logging
from pathlib import Path
import stat
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def stub(name, **attributes):
    module = ModuleType(name)
    module.__dict__.update(attributes)
    sys.modules[name] = module


# Install stubs before importing production modules, preventing real clients/config.
settings = SimpleNamespace(CLAMAV_HOST='unused.invalid', CLAMAV_PORT=3310,
                           ALLOWED_MIMES=['application/pdf'], MAX_FILE_SIZE=1024)
stub('services.core.config', settings=settings)
stub('repository.repositories.document', DocumentRepository=Mock())
stub('services.notifications.notification', NotificationService=Mock())
stub('infra.security.encryption', encryption_service=Mock())

from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers
from infra.security.antivirus import AntivirusService, ScanStatus
import services.documents.upload.upload as upload


INVALID_RESPONSES = (
    None, [], {}, {'other': ('OK', None)}, {'stream': None},
    {'stream': ['OK', None]}, {'stream': ('OK',)},
    {'stream': ('OK', None, None)}, {'stream': (None, None)},
    {'stream': (12, None)}, {'stream': ('OK', 'unexpected')},
    {'stream': ('FOUND', None)}, {'stream': ('FOUND', '')},
    {'stream': ('FOUND', '  ')}, {'stream': ('FOUND', 12)},
)
UNKNOWN_RESPONSES = tuple({'stream': (value, 'detail')}
                          for value in ('ERROR', 'UNKNOWN', 'ok', ''))


class AntivirusTests(unittest.TestCase):
    def setUp(self):
        storage = tempfile.TemporaryDirectory(prefix='antivirus_test_')
        self.addCleanup(storage.cleanup)
        self.root = Path(storage.name)
        self.path = self.root / 'sample.pdf'
        self.content = b'%PDF-1.4\nfixture'
        self.path.write_bytes(self.content)
        self.service = AntivirusService()
        self.scanner = Mock()
        self.socket = self.enterContext(patch(
            'infra.security.antivirus.clamd.ClamdNetworkSocket',
            return_value=self.scanner))

    def assert_result(self, status, threat=None, error=None):
        result = self.service.scan_stream(str(self.path))
        self.assertEqual(result.status, status)
        self.assertEqual(result.threat_name, threat)
        self.assertEqual(result.error_message, error)

    def test_clean(self):
        def read_stream(stream):
            self.assertEqual(stream.read(), self.content)
            return {'stream': ('OK', None)}
        self.scanner.instream.side_effect = read_stream
        self.assert_result(ScanStatus.CLEAN)
        self.scanner.ping.assert_called_once_with()
        self.scanner.instream.assert_called_once()
        self.assertTrue(self.scanner.instream.call_args.args[0].closed)

    def test_infected(self):
        self.scanner.instream.return_value = {'stream': ('FOUND', 'Test-Signature')}
        self.assert_result(ScanStatus.INFECTED, threat='Test-Signature')

    def test_malformed_responses(self):
        for response in INVALID_RESPONSES:
            with self.subTest(response=response):
                self.scanner.instream.return_value = response
                self.assert_result(ScanStatus.ERROR, error='Invalid antivirus response')

    def test_unknown_responses(self):
        for response in UNKNOWN_RESPONSES:
            with self.subTest(response=response):
                self.scanner.instream.return_value = response
                self.assert_result(ScanStatus.ERROR, error='Unknown antivirus response')

    def test_scanner_failures(self):
        for stage in ('connect', 'ping', 'instream'):
            with self.subTest(stage=stage), patch(
                    'infra.security.antivirus.clamd.ClamdNetworkSocket') as socket:
                target = socket if stage == 'connect' else getattr(socket.return_value, stage)
                target.side_effect = OSError('simulated outage')
                self.assert_result(ScanStatus.ERROR,
                                   error='Antivirus unavailable or scan failed')

    def test_file_open_failure(self):
        with patch('builtins.open', side_effect=PermissionError('unreadable')):
            self.assert_result(ScanStatus.ERROR, error='Antivirus unavailable or scan failed')
        self.scanner.instream.assert_not_called()

    def test_file_read_failure(self):
        self.scanner.instream.side_effect = lambda stream: stream.read()
        with patch('builtins.open') as opened:
            opened.return_value.__enter__.return_value.read.side_effect = OSError('read failed')
            self.assert_result(ScanStatus.ERROR, error='Antivirus unavailable or scan failed')
            opened.return_value.__exit__.assert_called_once()

    def check_upload(self, response, expected_code):
        with tempfile.TemporaryDirectory(dir=self.root) as directory:
            root = Path(directory)
            for name in ('temp', 'secure'):
                (root / name).mkdir()
            config = dict(TEMP_DIR=str(root / 'temp'), SECURE_DIR=str(root / 'secure'),
                          QUARANTINE_DIR=str(root / 'quarantine'))
            self.scanner.instream.side_effect = response if isinstance(response, Exception) else None
            self.scanner.instream.return_value = response
            file = UploadFile(io.BytesIO(self.content), filename='sample.pdf',
                              headers=Headers({'content-type': 'application/pdf'}))
            self.addCleanup(file.file.close)
            session = Mock()
            actor = SimpleNamespace(user_id='test-user', email='test@example.invalid')
            with patch.multiple(settings, create=True, **config), \
                 patch.object(upload, 'antivirus', self.service), \
                 patch.object(upload.magic, 'from_file', return_value='application/pdf'), \
                 patch.object(upload, 'DocumentRepository') as repository, \
                 patch.object(upload, 'encryption_service') as encryption, \
                 patch.object(upload, 'NotificationService') as notifications:
                repository.get_by_hash.return_value = None
                repository.create.return_value.document_id = 'test-document'
                encryption.encrypt_file_data.return_value = b'fake-encrypted-fixture'
                notifications.notify_document_change_async = AsyncMock()
                notifications.notify_document_upload_telegram = AsyncMock()
                if expected_code is None:
                    result = asyncio.run(upload.DocumentUploadService.execute(session, actor, file))
                    self.assertEqual(result['status'], 'success')
                    session.commit.assert_called_once_with()
                    session.rollback.assert_not_called()
                    repository.create.assert_called_once()
                    encryption.encrypt_file_data.assert_called_once_with(self.content)
                    secured = list((root / 'secure').iterdir())
                    self.assertEqual(len(secured), 1)
                    self.assertEqual(secured[0].read_bytes(), b'fake-encrypted-fixture')
                    notifications.notify_document_change_async.assert_awaited_once()
                    notifications.notify_document_upload_telegram.assert_awaited_once()
                else:
                    with self.assertRaises(HTTPException) as raised:
                        asyncio.run(upload.DocumentUploadService.execute(session, actor, file))
                    self.assertEqual(raised.exception.status_code, expected_code)
                    session.rollback.assert_called_once_with()
                    session.commit.assert_not_called()
                    repository.get_by_hash.assert_not_called()
                    repository.create.assert_not_called()
                    encryption.encrypt_file_data.assert_not_called()
                    notifications.notify_document_change_async.assert_not_called()
                    notifications.notify_document_upload_telegram.assert_not_called()
                    self.assertEqual(list((root / 'secure').iterdir()), [])
                self.assertEqual(list((root / 'temp').iterdir()), [])
                if expected_code == 422:
                    isolated = list((root / 'quarantine').iterdir())
                    self.assertEqual(len(isolated), 1)
                    self.assertEqual(isolated[0].read_bytes(), self.content)
                    self.assertEqual(stat.S_IMODE(isolated[0].stat().st_mode), 0o600)
                    self.assertEqual(stat.S_IMODE((root / 'quarantine').stat().st_mode), 0o700)
                else:
                    self.assertFalse((root / 'quarantine').exists())

    def test_upload_clean_continues(self):
        self.check_upload({'stream': ('OK', None)}, None)

    def test_upload_infected_quarantines_and_returns_422(self):
        self.check_upload({'stream': ('FOUND', 'Test-Signature')}, 422)

    def test_upload_invalid_responses_return_503(self):
        for response in INVALID_RESPONSES + UNKNOWN_RESPONSES:
            with self.subTest(response=response):
                self.check_upload(response, 503)

    def test_upload_scanner_failure_returns_503(self):
        self.check_upload(OSError('scanner unavailable'), 503)


if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    unittest.main(verbosity=2)
