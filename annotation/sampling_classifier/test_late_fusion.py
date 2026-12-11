import unittest
import numpy as np
from late_fusion import blend,choose_alpha,heuristic_inputs,validate_split
from experiment import LABELS
from text_utils import canonical


class FusionTests(unittest.TestCase):
    def test_blending_zero_recovers_text_and_stays_normalized(self):
        text=np.array([[.2,.3,.4,.1],[.1,.2,.3,.4]])
        heur=np.array([[0,0,1,0],[1,0,0,0]])
        np.testing.assert_allclose(blend(text,heur,0),text)
        np.testing.assert_allclose(blend(text,heur,.2).sum(axis=1),[1,1])

    def test_alpha_selection_ignores_rows_outside_inner_validation(self):
        rows=[dict(source='golden',label=label) for label in LABELS]+[dict(source='pilot',label=label) for label in LABELS]
        config=dict(alpha_grid=[0,.05,.1,.2],rank_fraction=.1)
        text=np.full((4,4),.25);heur=np.eye(4)
        first,_=choose_alpha(rows,[0,1,2,3],text,heur,config,'source_macro_f1')
        self.assertEqual(first,.05)
        for r in rows[4:]:r['label']='WRONG OUTER LABEL'
        second,_=choose_alpha(rows,[0,1,2,3],text,heur,config,'source_macro_f1')
        self.assertEqual(first,second)
        alpha,_=choose_alpha(rows,[0,1,2,3],heur,heur,config,'source_macro_f1')
        self.assertEqual(alpha,0)

    def test_suspect_rule_abstains_and_inactive_holdout_not_processed(self):
        text=('Фән нәрсә ул? Мәсәлән, атом һәм молекула турында аңлату. '*30)
        rows=[dict(text=text,normal=canonical(text),url='https://tt.example.org/article',site='tt.example.org'),
              dict(text=None,normal=None,url=None)]
        f,p=heuristic_inputs(rows,[0])
        np.testing.assert_allclose(p[0],np.full(4,.25))
        self.assertEqual(f[1],{})

    def test_same_domain_is_rejected_by_domain_disjoint_validation(self):
        rows=[dict(id='a',site='one.org'),dict(id='b',site='one.org')]
        with self.assertRaises(AssertionError):validate_split(rows,np.array([0]),np.array([1]),np.array([0,1]),set(),'source_disjoint')
        with self.assertRaises(AssertionError):validate_split(rows,np.array([0]),np.array([1]),np.array([0,0]),set(),'duplicate_grouped')


if __name__=='__main__':unittest.main()
