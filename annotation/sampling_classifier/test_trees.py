import unittest
import numpy as np
from scipy import sparse
from trees import effective_weights,compact_matrices,aligned


class TreeComparisonTests(unittest.TestCase):
    def test_effective_class_balance_accounts_for_source_weights(self):
        y=np.array([0,0,0,1,1,2,3]);base=np.array([1,1,.5,1,.5,1,.5])
        w=effective_weights(y,base)
        sums=[w[y==label].sum() for label in range(4)]
        np.testing.assert_allclose(sums,np.repeat(base.sum()/4,4))

    def test_svd_does_not_fit_on_test_rows(self):
        rng=np.random.default_rng(42);x=sparse.csr_matrix(rng.random((12,20)));xt=sparse.csr_matrix(rng.random((3,20)))
        config=dict(svd_components=4,svd_iterations=3,seed=42)
        n=sparse.csr_matrix(rng.random((12,2)));nt=sparse.csr_matrix(rng.random((3,2)))
        a,_=compact_matrices(x,xt,n,nt,config);b,_=compact_matrices(x,xt*100,n,nt,config)
        np.testing.assert_allclose(a['svd'][0],b['svd'][0])
        self.assertEqual(a['svd_heuristics'][0].shape,(12,6))

    def test_probability_alignment_uses_encoded_label_order(self):
        class Model:
            classes_=np.array([2,0,3,1])
            def predict_proba(self,x):return np.array([[.4,.3,.2,.1]])
        p=aligned(Model(),np.zeros((1,2)))
        np.testing.assert_allclose(p,[[.3,.1,.4,.2]])


if __name__=='__main__':unittest.main()
