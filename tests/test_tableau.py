import json
import unittest

from arm_nih_data.tableau import REDACTED_MAPBOX, REDACTED_SESSION, parse_chunks, redact_bootstrap, stored_config

SESSION = "0123456789ABCDEF0123456789ABCDEF-0:0"


def chunk(payload: dict) -> str:
    text = json.dumps(payload, ensure_ascii=False)
    return f"{len(text)};{text}"


class StoredSessionTest(unittest.TestCase):
    def test_stored_configuration_drops_the_guest_session_and_keeps_the_rest(self):
        live = {"sessionid": SESSION, "sessionIdHash": "1f2e", "vizqlRoutingKey": "MTAuMC4wLjE6ODA4MA==",
                "vizql_root": "/vizql/w/Demo/v/Main", "workbookLastPublishedAt": "2026-01-01T00:00:00Z", "traceId": ""}
        stored = stored_config(live)
        self.assertEqual({key for key in live if stored[key] != live[key]}, {"sessionid", "sessionIdHash", "vizqlRoutingKey"})
        self.assertEqual(stored["sessionid"], REDACTED_SESSION)
        self.assertEqual(live["sessionid"], SESSION)
        self.assertEqual(stored_config({"sessionIdHash": "", "vizql_root": "/v"}), {"sessionIdHash": "", "vizql_root": "/v"})

    def test_bootstrap_loses_the_session_id_and_keeps_valid_chunks(self):
        first = {"newSessionId": SESSION, "sheetName": "Երևան"}
        second = {"secondaryInfo": {"mapboxToken": "pk.abc.def", "note": f"session {SESSION}"}}
        text = chunk(first) + chunk(second)
        stored = redact_bootstrap(text, (SESSION,))
        self.assertNotIn(SESSION, stored)
        self.assertEqual(parse_chunks(stored), [
            {"newSessionId": REDACTED_SESSION, "sheetName": "Երևան"},
            {"secondaryInfo": {"mapboxToken": REDACTED_MAPBOX, "note": f"session {REDACTED_SESSION}"}},
        ])
        self.assertIn(SESSION, redact_bootstrap(text))
        self.assertIn(SESSION, redact_bootstrap(text, ("",)))


if __name__ == "__main__":
    unittest.main()
