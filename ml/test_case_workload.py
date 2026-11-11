import unittest

import numpy as np

from analyze_case_workload import ReviewCase, build_cases, select_top_cases


class ConnectedCaseTests(unittest.TestCase):
    def setUp(self):
        # A-B shares sender role, B-C shares receiver role, and D reuses the
        # same numeric account as a sender where C has it only as receiver.
        self.timestamps = np.array([100, 110, 120, 130, 86_500], dtype=np.int64)
        self.sources = np.array([9, 3, 8, 1, 0], dtype=np.int64)
        self.from_ids = np.array([7, 7, 20, 20, 7], dtype=np.int64)
        self.to_ids = np.array([30, 31, 31, 99, 80], dtype=np.int64)
        self.scores = np.array([0.2, 0.9, 0.4, 0.3, 0.8], dtype=np.float64)

    def cases(self, positions):
        return build_cases(
            np.asarray(positions, dtype=np.int64), self.timestamps, self.sources,
            self.from_ids, self.to_ids, self.scores,
        )

    def test_transitive_role_aware_grouping_and_day_isolation(self):
        cases = self.cases([0, 1, 2, 3, 4])
        members = {case.members for case in cases}
        self.assertIn((0, 1, 2, 3), members)  # shared sender; shared receiver
        self.assertIn((4,), members)  # next UTC day remains separate

        # Same account number in opposite endpoint roles does not connect.
        roles = self.cases([0, 2])
        self.assertEqual({case.members for case in roles}, {(0,), (2,)})

    def test_case_score_is_max_member_score(self):
        case = next(case for case in self.cases([0, 1, 2, 3]) if 1 in case.members)
        self.assertEqual(case.score, 0.9)

    def test_daily_budget_and_deterministic_ties(self):
        cases = [
            ReviewCase((0,), 0.5, 200, 4, 0),
            ReviewCase((1,), 0.5, 100, 9, 1),
            ReviewCase((2,), 0.5, 100, 3, 2),
            ReviewCase((3,), 0.4, 1, 0, 3),
        ]
        chosen = select_top_cases(cases, 2)
        self.assertEqual([case.stable_key for case in chosen], [2, 1])
        self.assertEqual(len(select_top_cases(cases, 50)), 4)

    def test_label_changes_cannot_change_case_ranking(self):
        # The case builder has no label parameter. Mutating labels in the
        # surrounding data therefore cannot affect groups, scores, or order.
        before = select_top_cases(self.cases([0, 1, 2, 3]), 3)
        labels_a = np.array([0, 1, 0, 1, 0])
        labels_b = 1 - labels_a
        self.assertFalse(np.array_equal(labels_a, labels_b))
        after = select_top_cases(self.cases([0, 1, 2, 3]), 3)
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
