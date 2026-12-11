from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import run as pilot


class PilotTests(unittest.TestCase):
    def test_stratification_reproducibility_and_round_exclusion(self):
        rows=[]
        allocation=dict(high_original=2,high_expanded=2,none=4,uncertain=1,random_control=1)
        for name in allocation:
            for i in range(20):
                rows.append(dict(id=f'{name}-{i}',sampling_pool='high_candidates' if name.startswith('high_') else
                    'none_candidates' if name=='none' else name,high_candidate_tier=name[5:] if name.startswith('high_') else None))
        first=pilot.draw(rows,allocation,42)
        self.assertEqual(first,pilot.draw(list(reversed(rows)),allocation,42))
        self.assertEqual(dict(pilot.Counter(pilot.group(r) for r in first)),allocation)
        second=pilot.draw(rows,allocation,43,[r['id'] for r in first])
        self.assertFalse({r['id'] for r in first}&{r['id'] for r in second})

    def test_blinded_annotation_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp);prompt='Read {example}'
            (output/'prompt_snapshot.txt').write_text(prompt)
            config=dict(base_url='test',model='test-model',workers=1)
            manifest=dict(selected_ids=['a'],prompt_sha256=pilot.hashlib.sha256(prompt.encode()).hexdigest())
            rows=[dict(id='a',text='FULL TEXT',url='hidden',sampling_pool='hidden',high_candidate_tier='hidden')]
            def annotate(row,args,prompt,key):
                self.assertEqual(row,dict(id='a',text='FULL TEXT'))
                return dict(id='a',status='ok',label='None',reason='test')
            with patch.dict(pilot.os.environ,NEBIUS_API_KEY='test'),patch.object(pilot,'request',return_value={'data':[{'id':'test-model'}]}),patch.object(pilot,'annotate',side_effect=annotate) as call:
                pilot.infer(config,output,rows,manifest)
                pilot.infer(config,output,rows,manifest)
                self.assertEqual(call.call_count,1)

    def test_intervals_and_distinct_primary_secondary_targets(self):
        s=pilot.proportions(['None','Minimal','Basic','Good','Excellent','Problematic Content'])
        self.assertEqual(s['rates']['good_excellent']['count'],2)
        self.assertEqual(s['rates']['basic_or_higher']['count'],3)
        self.assertEqual(s['rates']['none']['count'],1)
        self.assertEqual(s['rates']['none_minimal']['count'],2)
        self.assertLess(pilot.wilson(0,20)[1],.2)
        self.assertGreater(pilot.wilson(20,20)[0],.8)


if __name__=='__main__':unittest.main()
