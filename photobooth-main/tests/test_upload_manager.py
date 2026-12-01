import os
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from upload_manager import UploadManager


class UploadManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.sample_jpg = os.path.join(self.tmpdir.name, "foto.jpg")
        with open(self.sample_jpg, "wb") as f:
            f.write(b"\xff\xd8\xff\xe0dummyjpg")

    def _make_manager(self, key="sb_secret_testkey123"):
        with patch.dict(
            os.environ,
            {
                "SUPABASE_URL": "https://demo.supabase.co",
                "SUPABASE_KEY": key,
                "SUPABASE_BUCKET": "Foto",
            },
            clear=False,
        ):
            return UploadManager()

    def test_upload_uses_standard_mime_and_returns_public_url(self):
        mgr = self._make_manager()
        fake_resp = Mock(status_code=200, text='{"Key":"Foto/abc.jpg"}')
        with patch("upload_manager.requests.post", return_value=fake_resp) as mock_post:
            url = mgr.upload_file(self.sample_jpg)

        self.assertIsNotNone(url)
        self.assertTrue(url.startswith("https://demo.supabase.co/storage/v1/object/public/Foto/"))
        self.assertTrue(url.endswith(".jpg"))
        self.assertEqual(mgr.last_error, "")
        sent_headers = mock_post.call_args.kwargs["headers"]
        self.assertEqual(sent_headers["Content-Type"], "image/jpeg")
        self.assertEqual(sent_headers["apikey"], "sb_secret_testkey123")
        self.assertNotIn("Authorization", sent_headers)

    def test_modern_key_falls_back_to_bearer_when_gateway_requests_authorization(self):
        mgr = self._make_manager()
        first_resp = Mock(
            status_code=400,
            text='{"message":"Missing authorization header"}',
        )
        first_resp.json.return_value = {"message": "Missing authorization header"}
        second_resp = Mock(status_code=200, text='{"Key":"Foto/ok.jpg"}')

        with patch(
            "upload_manager.requests.post", side_effect=[first_resp, second_resp]
        ) as mock_post:
            url = mgr.upload_file(self.sample_jpg)

        self.assertIsNotNone(url)
        self.assertEqual(mock_post.call_count, 2)
        second_headers = mock_post.call_args_list[1].kwargs["headers"]
        self.assertEqual(second_headers["Authorization"], "Bearer sb_secret_testkey123")

    def test_ipv6_only_dns_error_sets_clear_actionable_last_error(self):
        mgr = self._make_manager()
        dns_err = requests.ConnectionError(
            "Failed to resolve 'demo.supabase.co' ([Errno 11001] getaddrinfo failed)"
        )
        with patch("upload_manager.requests.post", side_effect=dns_err), patch.object(
            UploadManager, "_has_ipv4_route", return_value=False
        ):
            url = mgr.upload_file(self.sample_jpg)

        self.assertIsNone(url)
        self.assertIn("IPv4", mgr.last_error)
        self.assertIn("ipconfig /renew", mgr.last_error)

    def test_http_404_bucket_not_found_sets_specific_last_error(self):
        mgr = self._make_manager()
        resp = Mock(status_code=404, text='{"error":"Bucket not found"}')
        resp.json.return_value = {"error": "Bucket not found"}
        with patch("upload_manager.requests.post", return_value=resp):
            url = mgr.upload_file(self.sample_jpg)

        self.assertIsNone(url)
        self.assertIn("HTTP 404", mgr.last_error)
        self.assertIn("Foto", mgr.last_error)


if __name__ == "__main__":
    unittest.main()
