import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from crustlint import lint, explain, parse_curl, to_curl  # noqa: E402


class Basic(unittest.TestCase):
    def test_curl_roundtrip(self):
        req = parse_curl("curl -X POST https://api.crustdata.com/job/search "
                         "-H 'authorization: Bearer sk_secret' -H 'x-api-version: 2025-11-01' "
                         "--data-raw '{\"filters\":{\"field\":\"location.country\",\"type\":\"=\",\"value\":\"IN\"}}'")
        self.assertEqual(req["api"], "job")
        self.assertEqual(req["body"]["filters"]["value"], "IN")
        out = to_curl(req["path"], req["headers"], req["body"])
        self.assertNotIn("sk_secret", out)          # the key never comes back out

    def test_unrelated_endpoint(self):
        self.assertIsNone(parse_curl("curl https://api.crustdata.com/company/enrich")["api"])

    def test_explain_403_fields(self):
        self.assertFalse(explain(403, None, "Access denied to fields: x")["retry"])

    def test_input_not_mutated(self):
        body = {"filters": {"field": "headcount.total", "type": ">=", "value": 5}}
        lint("company", body)
        self.assertEqual(body["filters"]["type"], ">=")

    def test_non_object_body(self):
        self.assertTrue(lint("company", ["x"]).remaining)


if __name__ == "__main__":
    unittest.main()
