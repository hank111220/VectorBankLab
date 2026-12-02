"""Boundary and no-lookahead contracts for the research extension."""
import unittest
import numpy as np
from vectorbanklab.research import batch_cycles,pruned_all_policies,select_prefix,POLICIES


class ResearchTests(unittest.TestCase):
    def test_partial_batch_and_same_line(self):
        a=[0,0,1,2,33,65,129]
        config=dict(banks=4,line_elements=16,width=4,ports=1)
        self.assertTrue(np.array_equal(pruned_all_policies(a,**config),np.stack([batch_cycles(a,**config,policy=p) for p in POLICIES])))

    def test_ports_cover_batch(self):
        self.assertTrue((pruned_all_policies([0,16,32,48,64],4,16,2,2)==1).all())

    def test_pruned_validation_even_when_no_batch_conflicts(self):
        for a,b,w in (([],4,2),([-1],4,2),([0],3,2),([0],4,0)):
            with self.assertRaises(ValueError):pruned_all_policies(a,b,16,w,1)

    def test_selection_cannot_read_suffix(self):
        a=np.array([[2,2,2,2,1,1],[1,1,1,1,9,9]])
        b=a.copy();b[:,4:]=100
        self.assertEqual(select_prefix(a,4,64),select_prefix(b,4,64))

    def test_fallback_has_nonzero_profile_cost(self):
        _,policy,charge,_=select_prefix(np.ones((7,20),dtype=int),4,64)
        self.assertEqual((policy,charge),(0,28))
