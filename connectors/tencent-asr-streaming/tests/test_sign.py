import base64
import hashlib
import hmac
import sys
import unittest
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tencent_asr_connector import sign  # noqa: E402

APPID = "1400000001"
SECRET_ID = "secret-id-for-tests"
SECRET_KEY = "secret-key-for-tests"


def fixed_params():
    return sign.build_params(
        secret_id=SECRET_ID,
        engine_model_type="16k_en",
        voice_id="voice-fixed",
        nonce=123456,
        timestamp=1700000000,
        expired=1700003600,
    )


class SignTests(unittest.TestCase):
    def test_signed_string_has_no_duplicated_host(self):
        source = sign.sign_string(APPID, fixed_params())
        self.assertEqual(source.count("asr.cloud.tencent.com"), 1)
        self.assertTrue(source.startswith(f"asr.cloud.tencent.com/asr/v2/{APPID}?"))

    def test_params_are_sorted(self):
        source = sign.sign_string(APPID, fixed_params())
        query = source.split("?", 1)[1]
        keys = [pair.split("=", 1)[0] for pair in query.split("&")]
        self.assertEqual(keys, sorted(keys))

    def test_signature_matches_independent_hmac(self):
        source = sign.sign_string(APPID, fixed_params())
        expected = base64.b64encode(
            hmac.new(SECRET_KEY.encode(), source.encode(), hashlib.sha1).digest()
        ).decode()
        self.assertEqual(sign.signature(source, SECRET_KEY), expected)

    def test_url_contains_one_host_and_encoded_signature(self):
        url = sign.signed_url(
            APPID,
            SECRET_ID,
            SECRET_KEY,
            engine_model_type="16k_en",
            voice_id="voice-fixed",
            nonce=123456,
            timestamp=1700000000,
            expired=1700003600,
        )
        self.assertTrue(url.startswith(f"wss://asr.cloud.tencent.com/asr/v2/{APPID}?"))
        self.assertEqual(url.count("asr.cloud.tencent.com"), 1)
        sig = url.split("signature=", 1)[1]
        # URL-encoded; decoding must yield a base64 string ending with '='
        self.assertTrue(unquote(sig).endswith("="))

    def test_optional_parameters_have_expected_defaults(self):
        params = sign.build_params(secret_id=SECRET_ID, timestamp=1700000000)
        self.assertEqual(params["needvad"], "1")
        self.assertEqual(params["voice_format"], "1")
        self.assertEqual(params["engine_model_type"], "16k_en")
        self.assertEqual(params["expired"], "1700003600")


if __name__ == "__main__":
    unittest.main()
