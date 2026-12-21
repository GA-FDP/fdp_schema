# Copyright 2024 General Atomics
# Licensed under the Apache License, Version 2.0.

import base64
import json
import os
import tempfile
import time
import unittest
import warnings
from pathlib import Path

from fdp_schema import devenv


def _jwt(exp_offset):
    claims = {"exp": int(time.time()) + exp_offset}
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
    return "h." + payload.rstrip("=") + ".s"


class TestEncoding(unittest.TestCase):
    def test_prefix_upper_cases_the_name(self):
        self.assertEqual(devenv.env_prefix("cmod"), "FDP_DEV_CMOD_")

    def test_prefix_maps_other_characters_to_underscore(self):
        self.assertEqual(devenv.env_prefix("mast-u.2"), "FDP_DEV_MAST_U_2_")

    def test_device_env_strips_the_prefix(self):
        env = {"FDP_DEV_CMOD_default_tree_path": "p", "FDP_DEV_D3D_x": "d",
               "default_tree_path": "raw", "FDP_DEV_CMOD_": "empty name"}
        self.assertEqual(devenv.device_env("cmod", env),
                         {"default_tree_path": "p"})


class TestExpiry(unittest.TestCase):
    def test_decode_exp(self):
        self.assertAlmostEqual(devenv.decode_exp(_jwt(3600)),
                               int(time.time()) + 3600, delta=2)

    def test_garbage_has_no_exp(self):
        for tok in ("", "opaque", "a.!!!.c", None, 12345):
            self.assertIsNone(devenv.decode_exp(tok))

    def test_unexpired_needs_the_margin(self):
        self.assertTrue(devenv.token_unexpired(_jwt(3600)))
        self.assertFalse(devenv.token_unexpired(_jwt(60)))
        self.assertFalse(devenv.token_unexpired(_jwt(-60)))
        self.assertFalse(devenv.token_unexpired("opaque"))

    def test_expired_jwt_trusts_opaque_tokens(self):
        self.assertTrue(devenv.expired_jwt(_jwt(-60)))
        self.assertFalse(devenv.expired_jwt(_jwt(3600)))
        self.assertFalse(devenv.expired_jwt("opaque"))


def _jwt_claims(claims):
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
    return "h." + payload.rstrip("=") + ".s"


class TestOddClaims(unittest.TestCase):
    def test_non_numeric_exp_is_none(self):
        for exp in ("abc", None, True, [1], {"a": 1}):
            self.assertIsNone(devenv.decode_exp(_jwt_claims({"exp": exp})))

    def test_infinite_exp_is_none(self):
        raw = base64.urlsafe_b64encode(b'{"exp": Infinity}').decode()
        self.assertIsNone(devenv.decode_exp("h." + raw.rstrip("=") + ".s"))
        raw = base64.urlsafe_b64encode(b'{"exp": 1e400}').decode()
        self.assertIsNone(devenv.decode_exp("h." + raw.rstrip("=") + ".s"))

    def test_json_list_payload_is_none(self):
        raw = base64.urlsafe_b64encode(b"[1, 2]").decode()
        self.assertIsNone(devenv.decode_exp("h." + raw.rstrip("=") + ".s"))


class TestStoredToken(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        (self.home / ".fdp" / "cache").mkdir(parents=True)

    def _write(self, rel, text):
        (self.home / ".fdp" / rel).write_text(text + "\n")

    def test_neither_file(self):
        self.assertIsNone(devenv.stored_token("cmod", home=self.home))

    def test_cache_wins(self):
        cached, legacy = _jwt(3600), _jwt(7200)
        self._write("cache/cmod.token", cached)
        self._write("token", legacy)
        self.assertEqual(devenv.stored_token("cmod", home=self.home), cached)

    def test_falls_back_to_the_legacy_file(self):
        legacy = _jwt(3600)
        self._write("cache/cmod.token", _jwt(-60))
        self._write("token", legacy)
        self.assertEqual(devenv.stored_token("cmod", home=self.home), legacy)

    def test_another_devices_cache_is_not_used(self):
        self._write("cache/d3d.token", _jwt(3600))
        self.assertIsNone(devenv.stored_token("cmod", home=self.home))

    def test_expired_legacy_warns_and_returns_none(self):
        self._write("token", _jwt(-60))
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            self.assertIsNone(devenv.stored_token("cmod", home=self.home))
        self.assertTrue(any("fdp login" in str(x.message) for x in w))

    def test_opaque_legacy_token_is_rejected(self):
        self._write("token", "opaque")
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("always")
            self.assertIsNone(devenv.stored_token("cmod", home=self.home))

    def test_cache_path_that_is_a_directory(self):
        (self.home / ".fdp" / "cache" / "cmod.token").mkdir()
        legacy = _jwt(3600)
        self._write("token", legacy)
        self.assertEqual(devenv.stored_token("cmod", home=self.home), legacy)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root reads anything")
    def test_unreadable_cache_file(self):
        self._write("cache/cmod.token", _jwt(3600))
        path = self.home / ".fdp" / "cache" / "cmod.token"
        path.chmod(0)
        self.addCleanup(path.chmod, 0o600)
        self.assertIsNone(devenv.stored_token("cmod", home=self.home))

    def test_no_device_reads_only_the_legacy_file(self):
        self._write("cache/cmod.token", _jwt(3600))
        self.assertIsNone(devenv.stored_token(None, home=self.home))
        legacy = _jwt(3600)
        self._write("token", legacy)
        self.assertEqual(devenv.stored_token(None, home=self.home), legacy)

    def test_path_like_device_names_read_nothing(self):
        self._write("token", _jwt(3600))
        for name in ("../x", "a/b", "a\\b", ".hidden"):
            self.assertIsNone(devenv.stored_token(name, home=self.home))


if __name__ == "__main__":
    unittest.main()
