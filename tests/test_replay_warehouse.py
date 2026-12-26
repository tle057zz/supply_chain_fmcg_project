"""Warehouse replay helpers keep injected flags and checksums consistent."""

import unittest

from pipelines.replay.warehouse import lock_key, missing_status, sha256_bytes


class ReplayWarehouseTest(unittest.TestCase):
    def test_payload_checksum_uses_sha256_prefix(self):
        digest = sha256_bytes(b"order,1\n")
        self.assertTrue(digest.startswith("sha256:"))
        self.assertEqual(digest, sha256_bytes(b"order,1\n"))
        self.assertNotEqual(digest, sha256_bytes(b"order,2\n"))

    def test_lock_key_is_stable_and_profile_specific(self):
        first = lock_key("anomaly_delay_spike")
        self.assertEqual(first, lock_key("anomaly_delay_spike"))
        self.assertNotEqual(first, lock_key("clean"))
        self.assertGreaterEqual(first, 0)
        self.assertLess(first, 2**31 - 1)

    def test_missing_status_has_no_next_batch(self):
        status = missing_status()
        self.assertEqual(status["status"], "missing")
        self.assertEqual(status["released_count"], 0)
        self.assertIsNone(status["next_batch"])


if __name__ == "__main__":
    unittest.main()
