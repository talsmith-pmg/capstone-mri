"""Small synthetic checks; no MRI data, inference or full-volume preprocessing."""
import contextlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from capstone_mri.segmentation import edge_refine


class InterfaceTests(unittest.TestCase):
    def test_custom_weights_are_visible_in_plan(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            edge_refine.main(['--t1','absent','--labels','absent','--output','absent',
                              '--prior-weight','1','--intensity-weight','0.75',
                              '--smoothness-weight','0.25'])
        args = json.loads(stream.getvalue())['arguments']
        self.assertEqual([args[k] for k in ['prior_weight','intensity_weight','smoothness_weight']],
                         [1, .75, .25])

    def test_invalid_weights_are_rejected_before_execution(self):
        for flag, value in [('--prior-weight','-1'), ('--intensity-weight','nan'),
                            ('--smoothness-weight','inf')]:
            with self.subTest(flag=flag), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    edge_refine.main(['--t1','absent','--labels','absent','--output','absent',
                                      flag,value])
                self.assertEqual(error.exception.code, 2)

    def test_plan_does_not_execute_or_require_inputs(self):
        with patch.object(edge_refine, 'execute', side_effect=AssertionError), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(edge_refine.main(['--t1','absent','--labels','absent','--output','absent']),0)

    def test_execution_guard_precedes_reading_data(self):
        with patch.object(edge_refine, 'require_compute_job', side_effect=RuntimeError('compute required')):
            with self.assertRaisesRegex(RuntimeError, 'compute required'):
                edge_refine.execute(None)


class SyntheticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import numpy
            import scipy
        except ImportError:
            raise unittest.SkipTest('Scientific dependencies absent; run in dedicated environment')

    def arrays(self):
        import numpy as np
        labels = np.full((12,12,12), 2, dtype=np.uint8)
        labels[:4] = 1
        labels[5,5,5] = 1
        labels[0] = 0
        labels[-1] = 5
        t1 = np.full(labels.shape, 1000., dtype=np.float32)
        edges = np.zeros_like(t1)
        edges[2,2,:] = 10
        return t1, labels, edges

    def test_edges_change_refinement_and_excluded_labels_stay_fixed(self):
        import numpy as np
        t1, labels, edges = self.arrays()
        weak, changed, band, report = edge_refine.refine(t1,labels,edges,[.5]*3)
        self.assertEqual(weak[5,5,5], 2)
        edges[5,5,5] = 100
        strong, _, _, _ = edge_refine.refine(t1,labels,edges,[.5]*3)
        self.assertEqual(strong[5,5,5], 1)
        self.assertTrue(np.array_equal(weak[labels == 0],labels[labels == 0]))
        self.assertTrue(np.array_equal(weak[labels == 5],labels[labels == 5]))
        self.assertFalse(np.any(changed & ~band))
        self.assertTrue(np.isin(weak, [0,1,2,5]).all())

    def test_empty_edges_and_invalid_labels_are_rejected(self):
        t1, labels, edges = self.arrays()
        with self.assertRaisesRegex(ValueError, 'No positive edges'):
            edge_refine.refine(t1,labels,edges*0,[.5]*3)
        labels[3,3,3] = 9
        with self.assertRaisesRegex(ValueError, 'labels'):
            edge_refine.refine(t1,labels,edges,[.5]*3)

    def test_lower_smoothing_preserves_small_original_wm_component(self):
        import numpy as np
        t1, labels, edges = self.arrays()
        default, _, _, _ = edge_refine.refine(t1, labels, edges, [.5]*3)
        reduced, changed, band, report = edge_refine.refine(
            t1, labels, edges, [.5]*3, smoothness_weight=.1)
        self.assertEqual(default[5,5,5], 2)
        self.assertEqual(reduced[5,5,5], 1)
        self.assertEqual(report['smoothness_weight'], .1)
        self.assertFalse(np.any(changed & ~band))
        self.assertTrue(np.array_equal(reduced[labels == 5], labels[labels == 5]))


if __name__ == '__main__':
    unittest.main()
