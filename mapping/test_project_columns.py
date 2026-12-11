import json
from pathlib import Path
import tempfile
import unittest

import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import DatasetCard

from project_dataset_columns import project_file
from published_schema import public_columns, make_card


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.policy = json.loads((Path(__file__).parent/'full_mapping_policy.json').read_text())
        names = public_columns(self.policy, 'test') + ['removed_diagnostic']
        fields = [pa.field(name, pa.list_(pa.string()) if name == 'fineweb_urls' or name.endswith('_labels') or name == 'human_annotator_ids' else pa.string()) for name in names]
        self.rows = []
        for i in range(7):
            row = {name:None for name in names}
            row.update(fineweb_id=f'fw-{i}', fineweb_text=None if i==2 else 'мәгариф 📚\n'*5000,
                       fineweb_urls=[] if i==2 else ['https://example.org/текст', 'https://mirror.org'],
                       crawl_res_id=f'crawl-{i}', crawl_res_text='# Башлык\n\n**Текст**\t' + str(i),
                       match_label='not_found' if i==2 else 'same_page', mapping_direction='golden',
                       human_annotator_ids=['a','b'], qwen_model='Qwen', muse_model='Muse', removed_diagnostic='drop')
            for prefix in ['human','qwen','muse']:
                row[prefix+'_educational_value'] = None if i==3 else 'Good'
                row[prefix+'_educational_value_labels'] = ['Good','Basic'] if i==3 else ['Good']
                row[prefix+'_educational_value_raw_labels'] = ['❗ Good']
                row[prefix+'_educational_value_three_classes'] = 'Basic–Good–Excellent'
                row[prefix+'_educational_value_four_classes'] = None if i==3 else 'Good–Excellent'
            self.rows.append(row)
        table = pa.Table.from_pylist(self.rows, schema=pa.schema(fields))
        self.source = self.root/'source.parquet'
        with pq.ParquetWriter(self.source, table.schema) as writer:
            writer.write_table(table.slice(0,3)); writer.write_table(table.slice(3))

    def tearDown(self):
        self.temp.cleanup()

    def check_projection(self, split, size):
        columns = public_columns(self.policy, split)
        output = self.root/(split+'.parquet')
        result = project_file(self.source, output, columns, batch_rows=2)
        self.assertEqual(len(columns), size)
        self.assertEqual(pq.read_schema(output).names, columns)
        self.assertTrue(pq.read_table(self.source, columns=columns).equals(pq.read_table(output)))
        self.assertEqual(result['rows'], len(self.rows))
        self.assertEqual(result['match_labels'], {'same_page':6,'not_found':1})

    def test_train_only_ten_columns_preserves_full_text_and_missing_values(self):
        self.check_projection('train',10)

    def test_test_preserves_all_label_variants_and_annotator_model_ids(self):
        self.check_projection('test',28)

    def test_card_exposes_separate_schemas_and_correct_match_percentages(self):
        old = json.loads((Path(__file__).parent/'reports/full_mapping/publication.json').read_text())
        old['test_match_labels'] = {'same_page':6,'not_found':1};old['test_rows']=7
        card = make_card(old,dict(policy=self.policy,repositories=old['source_repositories']))
        configs = DatasetCard(card).data.to_dict()['configs']
        self.assertEqual({item['config_name']:item['data_files'][0]['split'] for item in configs}, {'train':'train','test':'test'})
        self.assertIn('| 6 | 85.71% |',card)
        self.assertIn('| 1 | 14.29% |',card)


if __name__ == '__main__':
    unittest.main()
