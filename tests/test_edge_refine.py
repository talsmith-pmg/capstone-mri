"""Small synthetic checks; no MRI data, inference or full-volume preprocessing."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from capstone_mri.segmentation import edge_refine


class InterfaceTests(unittest.TestCase):
    def test_t2_plan_has_edge_and_sensitivity_defaults_without_io(self):
        stream = io.StringIO()
        with patch.object(edge_refine, 'execute', side_effect=AssertionError), contextlib.redirect_stdout(stream):
            edge_refine.main(['--t2','missing','--labels','missing','--output','missing'])
        args = json.loads(stream.getvalue())['arguments']
        self.assertEqual(args['edge_sigma_mm'], .5)
        self.assertEqual(args['smoothness_weight'], .25)
        self.assertEqual(args['wm_sensitivity'], .5)

    def test_invalid_t2_controls_and_ambiguous_modality_are_rejected(self):
        for extra in [['--wm-sensitivity','nan'], ['--wm-sensitivity','-1'],
                      ['--wm-sensitivity','2.1'], ['--edge-sigma-mm','0'],
                      ['--edge-sigma-mm','inf'], ['--t1','another']]:
            with self.subTest(extra=extra), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    edge_refine.main(['--t2','missing','--labels','missing','--output','missing'] + extra)
                self.assertEqual(error.exception.code, 2)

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

    def test_wm_sensitivity_favors_wm_only_in_allowed_band(self):
        import numpy as np
        image, labels, edges = self.arrays()
        neutral, _, band, _ = edge_refine.refine(
            image, labels, edges, [.5]*3, smoothness_weight=0, intensity_weight=0)
        sensitive, changed, _, report = edge_refine.refine(
            image, labels, edges, [.5]*3, smoothness_weight=0, intensity_weight=0,
            wm_sensitivity=2)
        self.assertTrue(np.array_equal(neutral, labels))
        self.assertGreater(report['gm_to_wm'], 0)
        self.assertTrue(np.array_equal(sensitive[~band], labels[~band]))
        self.assertFalse(np.any(changed & ~band))

    def test_t2_defaults_preserve_thin_original_wm_sheet(self):
        image, labels, edges = self.arrays()
        labels[6,3:9,3:9] = 1
        old, _, _, _ = edge_refine.refine(image, labels, edges, [.5]*3)
        sensitive, _, _, _ = edge_refine.refine(
            image, labels, edges, [.5]*3, smoothness_weight=.25, wm_sensitivity=.5)
        self.assertEqual(old[6,5,5], 2)
        self.assertEqual(sensitive[6,5,5], 1)

    def test_gradient_edges_localize_boundary_and_are_contrast_polarity_independent(self):
        import numpy as np
        image = np.zeros((17,17,17), dtype=np.float32)
        image[8:] = 100
        edges = edge_refine.detect_edges(image, [.5]*3)
        reverse = edge_refine.detect_edges(100-image, [.5]*3)
        self.assertTrue(np.allclose(edges, reverse, atol=1e-5))
        self.assertIn(int(np.argmax(edges[:,8,8])), [7,8])
        self.assertLess(edges[0,8,8], edges[7,8,8] * .01)
        self.assertTrue(np.isfinite(edges).all())
        self.assertTrue((edges >= 0).all())

    def test_gradient_respects_physical_spacing(self):
        import numpy as np
        x = np.arange(21, dtype=np.float32)[:,None,None]
        isotropic = np.broadcast_to(x, (21,21,21)).copy()
        anisotropic = isotropic * 2  # same physical ramp with twice the x spacing
        a = edge_refine.detect_edges(isotropic, [1,1,1], sigma_mm=2)
        b = edge_refine.detect_edges(anisotropic, [2,1,1], sigma_mm=2)
        self.assertAlmostEqual(float(a[10,10,10]), float(b[10,10,10]), places=3)

    def test_fitted_intensities_work_with_dark_t2_white_matter(self):
        import numpy as np
        _, labels, edges = self.arrays()
        image = np.where(labels == 1, 50., 100.).astype(np.float32)
        labels[3,5,5] = 2  # deliberate WM undercall at the interface, image remains dark
        result, _, _, report = edge_refine.refine(
            image, labels, edges, [.5]*3, smoothness_weight=0, prior_weight=.1,
            intensity_weight=1)
        self.assertEqual(result[3,5,5], 1)
        self.assertLess(report['gm_wm_intensity_statistics'][1]['median'],
                        report['gm_wm_intensity_statistics'][0]['median'])

    def test_t2_edges_are_saved_before_label_optimization(self):
        import numpy as np
        try:
            import nibabel as nib
        except ImportError:
            self.skipTest('nibabel not installed')
        image, labels, _ = self.arrays()
        image[:4] = 500
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, data in [('t2', image), ('labels', labels)]:
                im = nib.Nifti1Image(data, np.diag([.5,.5,.5,1]))
                im.header.set_xyzt_units('mm')
                nib.save(im, root / (name+'.nii.gz'))
            def stop_after_edges(*args, **kwargs):
                edge_path = root/'run/T2_edges.nii.gz'
                self.assertTrue(edge_path.is_file())
                np.testing.assert_allclose(args[2], nib.load(edge_path).get_fdata())
                self.assertEqual(kwargs['wm_sensitivity'], .5)
                raise RuntimeError('synthetic optimization checkpoint')
            # Only tiny synthetic fixtures; never invent a Slurm environment or process MRI.
            with patch.object(edge_refine, 'require_compute_job'), \
                 patch.object(edge_refine, 'refine', side_effect=stop_after_edges):
                with self.assertRaisesRegex(RuntimeError, 'synthetic optimization checkpoint'):
                    edge_refine.main(['--t2',str(root/'t2.nii.gz'), '--labels',str(root/'labels.nii.gz'),
                                      '--output',str(root/'run'), '--execute', '--no-qc'])
            self.assertFalse((root/'run/COMPLETED.json').exists())

    def test_geometry_rejects_shift_and_shear_before_optimization(self):
        import numpy as np
        try:
            import nibabel as nib
        except ImportError:
            self.skipTest('nibabel not installed')
        image, labels, _ = self.arrays()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, data, shift in [('t2',image,0), ('labels',labels,1)]:
                affine = np.diag([.5,.5,.5,1.])
                affine[0,3] = shift
                im = nib.Nifti1Image(data, affine)
                im.header.set_xyzt_units('mm')
                nib.save(im, root/(name+'.nii.gz'))
            with patch.object(edge_refine, 'require_compute_job'), \
                 patch.object(edge_refine, 'detect_edges', side_effect=AssertionError('must validate first')):
                with self.assertRaisesRegex(ValueError, 'Grid mismatch'):
                    edge_refine.main(['--t2',str(root/'t2.nii.gz'), '--labels',str(root/'labels.nii.gz'),
                                      '--output',str(root/'run'), '--execute'])
            affine[0,1] = .2
            im = nib.Nifti1Image(image, affine)
            im.header.set_xyzt_units('mm')
            with self.assertRaisesRegex(ValueError, 'Sheared'):
                edge_refine.validate_geometry(im)


if __name__ == '__main__':
    unittest.main()
