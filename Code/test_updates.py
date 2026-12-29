from hashlib import sha256
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from updates import INSTALLER, REPO, download, parse_release


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.body = b'package for integrity check'
        self.asset = dict(name=INSTALLER, size=len(self.body),
                          browser_download_url=f'{REPO}/releases/download/v1.0.12/{INSTALLER}',
                          digest='sha256:' + sha256(self.body).hexdigest())
        self.payload = dict(tag_name='v1.0.12', assets=[self.asset])

    def test_numeric_version_and_origin(self):
        self.assertIsNone(parse_release(self.payload, '1.0.12'))
        self.assertIsNone(parse_release(self.payload, '2.0.0'))
        self.assertEqual(parse_release(self.payload, '1.0.9').version, '1.0.12')
        self.asset['browser_download_url'] = 'https://example.org/' + INSTALLER
        with self.assertRaises(ValueError):
            parse_release(self.payload, '1.0.9')

    def test_incomplete_or_changed_download_is_never_installed(self):
        release = parse_release(self.payload, '1.0.0')
        with tempfile.TemporaryDirectory() as folder, patch.dict('os.environ', LOCALAPPDATA=folder):
            for data in (self.body[:-1], b'X' + self.body[1:], self.body + b'X'):
                with patch('updates.urlopen', return_value=BytesIO(data)), self.assertRaises(ValueError):
                    download(release)
            self.assertFalse(list(Path(folder).rglob('*.exe')))
            self.assertFalse(list(Path(folder).rglob('*.part')))
            with patch('updates.urlopen', return_value=BytesIO(self.body)):
                self.assertEqual(download(release).read_bytes(), self.body)
