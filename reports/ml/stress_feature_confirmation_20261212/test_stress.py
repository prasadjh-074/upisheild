"""Focused checks for paired generation, causal feature transforms and cutoff selection."""

import unittest

import numpy as np

from feature_dev import ACTIVITY,FAMILIARITY,extend,threshold_at_recall
from generate_paired import DAY,generate_day,population
from stress_study import CAP, read
from transfer_protocol import causal_admissions


class PairedStressTest(unittest.TestCase):
    def test_streams_are_coupled_except_for_intended_changes(self):
        fixed = {"seed":233,"start":1767225600,"evaluation_days":30,
                 "daily_background":120,"accounts":10000,"daily_benign":8,"held_shapes":False}
        def events(config):
            return generate_day(config,*population(config),1)
        core = events(fixed)
        volume = events({**fixed,"daily_background":180})
        benign = events({**fixed,"daily_benign":16})
        enlarged = events({**fixed,"accounts":14000})
        self.assertEqual(core[0],volume[0][:120])
        self.assertEqual(core[1:],volume[1:])
        self.assertEqual(core[0],benign[0])
        self.assertEqual(core[1],benign[1][:8])
        self.assertEqual(core[2],benign[2])
        self.assertEqual(core[1:],enlarged[1:])
        self.assertNotEqual(core[0],enlarged[0])

    def test_ratios_use_strictly_prior_feature_windows_and_keep_missingness(self):
        stems = [f"{side}_{direction}_transfers" for side in ("sender","receiver") for direction in ("in","out")]
        cols = [f"{stem}_{seconds}s" for stem in (*stems,"pair_prior_transfers") for seconds in (3600,86400)]
        x = np.array([[3,12,1,10,1,7,0,0,1,3],[0,0,0,0,0,0,0,0,0,0]],dtype=np.float32)
        updated,names = extend(x,cols,ACTIVITY)
        first = names.index("sender_in_recent_activity_deviation")
        earlier = (12-3)/23
        self.assertAlmostEqual(float(updated[0,first]),(3-earlier)/np.sqrt(1+earlier),places=6)
        self.assertTrue(np.isnan(updated[1,first]))
        self.assertTrue(np.isnan(updated[0,names.index("receiver_in_recent_activity_deviation")]))
        repeated,names = extend(x,cols,FAMILIARITY)
        sender_share = names.index("sender_out_transfers_familiar_pair_share_before_hour")
        self.assertAlmostEqual(float(repeated[0,sender_share]),2/9,places=6)
        self.assertTrue(np.isnan(repeated[1,sender_share]))

    def test_cutoff_sweep_agrees_with_bruteforce_and_preserves_ties(self):
        scores = (np.arange(360)*17 % 13).astype(float)/13
        labels = np.arange(360)%11 == 0
        stamps = np.repeat([1,2,DAY+1,DAY+2],90)
        selected = threshold_at_recall(scores,labels,stamps,0.20)
        viable = []
        for cutoff in np.unique(scores):
            decisions = causal_admissions(scores,stamps,cutoff,CAP)
            alerts = int(decisions.sum())
            tp = int(np.count_nonzero(decisions & labels))
            recall = tp/int(labels.sum())
            if alerts>=50 and recall>=0.20:
                viable.append((tp/alerts,recall,cutoff))
        self.assertEqual((selected["precision"],selected["recall"],selected["threshold"]),max(viable))


if __name__=="__main__":
    unittest.main()
