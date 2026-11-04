import json
import unittest
from pathlib import Path


class EventTimeV2FixtureTests(unittest.TestCase):
    def test_reference_fixture_is_causal_and_deterministic(self):
        fixture = json.loads((Path(__file__).parents[1] / "event_time_v2/feature_parity_fixture.json").read_text())
        inbound = {}
        for group in fixture["groups"]:
            timestamp = group["timestamp"]
            for expected in group["expected_sender_features"]:
                records = [r for r in inbound.get(expected["sender_id"], []) if r[0] >= timestamp - 3600]
                lag = timestamp - records[-1][0] if records and records[-1][0] < timestamp else -1
                total = sum(r[1] for r in records if r[0] < timestamp)
                fraction = min(1.0, expected["amount"] / total) if total else 0.0
                self.assertEqual(lag, expected["lag_seconds"])
                self.assertAlmostEqual(fraction, expected["fraction"], places=12)
            # Apply the whole group only after all expectations are checked.
            for tx in group["transactions"]:
                inbound.setdefault(tx["to_id"], []).append((timestamp, tx["amount"]))


if __name__ == "__main__":
    unittest.main()
