import unittest
import numpy as np
from experiment import UnionFind,duplicate_groups,folds_for,make_matrices,metrics,LABELS


class LeakageTests(unittest.TestCase):
    def test_metric_probability_columns_match_class_names(self):
        rows=[dict(label=label) for label in LABELS]
        m=metrics(rows,np.arange(4),np.eye(4),dict(precision_k=[1]))
        self.assertAlmostEqual(m['macro_f1'],1)
        self.assertLess(m['log_loss'],1e-10)

    def test_exact_and_url_groups_are_transitive(self):
        rows=[dict(id=str(i),normal=text,fineweb_id=str(i),url=url,crawl_res_url='',fineweb_urls='[]') for i,(text,url) in enumerate([
            ('alpha learning article','https://one.org/a'),('alpha learning article','https://two.org/b'),
            ('entirely different body','http://two.org/b'),('unrelated matter','https://three.org/c')])]
        groups,_=duplicate_groups(rows,dict(group_cosine_screen=.6,group_jaccard=.8,group_containment=.9,group_min_chars=10000))
        self.assertEqual(groups[0],groups[1]);self.assertEqual(groups[1],groups[2]);self.assertNotEqual(groups[0],groups[3])

    def test_fold_partitions_exclude_duplicate_and_domain_neighbors(self):
        rows=[dict(label=LABELS[i%4],site=f'site{i//4}.org') for i in range(40)]
        groups=np.arange(40);groups[4]=0
        for scheme in ['duplicate_grouped','source_disjoint']:
            folds=folds_for(rows,np.arange(40),groups,dict(folds=5,seed=42),scheme)
            self.assertEqual(sorted(i for _,test in folds for i in test),list(range(40)))
            for train,test in folds:
                self.assertFalse(set(groups[train])&set(groups[test]))
                if scheme=='source_disjoint':self.assertFalse({rows[i]['site'] for i in train}&{rows[i]['site'] for i in test})

    def test_vocabulary_is_fitted_on_training_texts_only(self):
        rows=[dict(model_text='alpha educational text'),dict(model_text='zzzznovelword')]
        features=([dict(length=1),dict(length=2)],[dict(wiki=False),dict(wiki=True)],[dict(site='a'),dict(site='b')])
        _,vector=make_matrices(rows,[0],[1],dict(ngram_range=[3,3],min_df=1,max_features=1000),features)
        self.assertFalse(any('zzz' in word for word in vector.vocabulary_))


if __name__=='__main__':unittest.main()
