"""Offline regression checks for the reader, protocol and summary."""
import json
import unittest

from analyze import DATA, bootstrap, compare, pooled, quantile, read_csv, validate
from extract import code_block, syntax
from tasks import plan


class AnalysisTests(unittest.TestCase):
    def test_pooling_weights_elapsed_seconds(self):
        rows = [dict(tokens=40,decode_s=1),dict(tokens=60,decode_s=3)]
        self.assertEqual(pooled(rows),25)

    def test_preserve_pairs(self):
        pairs = [dict(serial=dict(tokens=t,decode_s=s),four=dict(tokens=t,decode_s=s/2))
                 for t,s in [(100,10),(250,4),(40,3)]]
        self.assertEqual(bootstrap(pairs),[2,2])
        self.assertEqual(quantile([1,4,8],.25),2.5)

    def test_extract_untrusted_text_without_execution(self):
        src = 'def f(x): return x'
        self.assertEqual(code_block('Answer\n```python\n'+src+'\n```'),src)
        self.assertTrue(syntax('```\n'+src,'f'))
        self.assertFalse(syntax('def f(x):','f'))
        self.assertFalse(syntax('def g(x): return x','f'))
        self.assertFalse(syntax('class A:\n    def f(self): pass','f'))
        self.assertTrue(syntax('raise RuntimeError()\n'+src,'f'))

    def test_design(self):
        design = json.loads((DATA/'plan.json').read_text())
        self.assertEqual(len(design),25)
        self.assertEqual(len({t for b in design for t in b['ids']}),100)
        synthetic = [{'task_id':str(i),'prompt':'sample'} for i in range(100)]
        self.assertEqual([b['order'] for b in plan(synthetic)],[b['order'] for b in design])

    @unittest.skipUnless((DATA/'runs.csv').exists(),'No published measurement file')
    def test_release(self):
        design = json.loads((DATA/'plan.json').read_text())
        runs = read_csv(DATA/'runs.csv')
        answers = read_csv(DATA/'answers.csv')
        got = compare(runs,answers,design)
        want = json.loads((DATA/'summary.json').read_text())
        self.assertAlmostEqual(got['ratio'],want['ratio'],places=9)
        self.assertEqual(got['matched_answers'],want['matched_answers'])
        self.assertEqual(len(runs),50)
        self.assertEqual(len(answers),200)
        answers[0]['token_sha256'] = 'tampered'
        with self.assertRaises(AssertionError):
            validate(runs,answers,design)


if __name__ == '__main__':
    unittest.main()
