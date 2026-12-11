from collections import Counter
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import pyarrow.parquet as pq
import rebuild_tfidf_10k as rebuild


class RebuildTests(unittest.TestCase):
    def test_scoring_class_order_and_url_removal(self):
        class Vector:
            def transform(self,texts):
                self.texts=texts
                return np.zeros((len(texts),1))
        class Model:
            classes_=np.array(['Good–Excellent','None','Problematic Content','Minimal–Basic'])
            def predict_proba(self,x):return np.tile([.4,.3,.2,.1],(len(x),1))
        vector=Vector();p=rebuild.predict(dict(vector=vector,model=Model()),['Фән https://example.org/a аңлату'])
        np.testing.assert_allclose(p,[[.3,.1,.4,.2]])
        self.assertNotIn('https',vector.texts[0]);self.assertIn('Фән',vector.texts[0])

    def test_export_preserves_full_versions_and_existing_labels_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);cache=root/'cache';cache.mkdir()
            (cache/'population.json').write_text(json.dumps(dict(eligible_unique=2,length_quantiles=[579,1299])))
            rows=[]
            for i in range(2):
                rows.append(dict(id=str(i),fineweb_id='fw'+str(i),mapping_locator='file:'+str(i),sampling_pool='fixed_pilot' if i==0 else 'good_excellent_ranked',
                    annotation_status='qwen_existing' if i==0 else 'unannotated',qwen_label='Good' if i==0 else None,qwen_reason='Existing reason' if i==0 else None,
                    text='# ORIGINAL MARKDOWN',fineweb_text='Full plain text\nsecond paragraph '+str(i),crawl_res_text='# Full Markdown\n\n**body** '+str(i),
                    model_predicted_class='Good–Excellent',model_score_good_excellent=.8,source='source',length_bin='long'))
            selector=SimpleNamespace(selected=rows,site_counts=Counter({'example.org':2}),wiki_short=0,rejections=Counter(),handles={})
            p=dict(output_dir='out',seed=42,pools={'fixed_pilot':1,'good_excellent_ranked':1})
            with patch.object(rebuild,'ROOT',root),patch.object(rebuild,'REPORT',root/'reports'):
                rebuild.export_sample(selector,cache,{},p,{})
            exported=pq.read_table(root/'out/sample.parquet').to_pylist();index={r['id']:r for r in exported}
            self.assertEqual(index['0']['qwen_label'],'Good');self.assertIsNone(index['1']['qwen_label'])
            for row in exported:
                self.assertEqual(row['text'],row['fineweb_text']);self.assertIn('**body**',row['crawl_res_text'])


if __name__=='__main__':unittest.main()
