"""Safety contracts for the corrected-label runner; no MRI analysis."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from capstone_mri.tractography import corrected


class CorrectedTrackingTests(unittest.TestCase):
    def config(self):
        cfg = {'wm_labels': [1], 'gm_labels': [2,3,4], 'excluded_labels': [0,5], 'alignment_review': {'accepted': True, 'evidence': 'Synthetic review for configuration tests only'}}
        for key in ['source_labels', 'aligned_labels', 'alignment_audit', 'reference', 'fodf', 'output_root']:
            cfg[key] = 'absent-' + key
        for key in ['source_labels', 'aligned_labels', 'alignment_audit']:
            cfg[key + '_sha256'] = '0' * 64
        return cfg

    def write(self, tmp, cfg):
        p = Path(tmp) / 'config.json'
        p.write_text(json.dumps(cfg))
        return p

    def test_missing_alignment_review_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self.config()
            cfg['alignment_review']['accepted'] = False
            with self.assertRaisesRegex(ValueError, 'alignment audit'):
                corrected.load_config(self.write(tmp, cfg))

    def test_background_cannot_be_used_as_white_matter(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self.config()
            cfg['wm_labels'] = [0]
            with self.assertRaisesRegex(ValueError, 'WM=1'):
                corrected.load_config(self.write(tmp, cfg))

    def test_plan_does_not_read_data_or_execute(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.write(tmp, self.config())
            with patch.object(corrected, 'execute', side_effect=AssertionError('No tracking in plan mode')), contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(corrected.main(['--config', str(p)]), 0)
            self.assertEqual(json.loads(output.getvalue())['mode'], 'plan only')

    def test_compute_guard_runs_before_reading_images(self):
        with patch.object(corrected, 'require_compute_job', side_effect=RuntimeError('compute allocation required')), patch.object(corrected, 'sha256', side_effect=AssertionError('No input read')):
            with self.assertRaisesRegex(RuntimeError, 'compute allocation'):
                corrected.execute(self.config(), 1, None)

    def test_changed_reviewed_labels_are_rejected(self):
        with patch.object(corrected, 'require_compute_job'), patch.object(corrected, 'sha256', return_value='f' * 64):
            with self.assertRaisesRegex(ValueError, 'changed since review'):
                corrected.execute(self.config(), 1, None)

    def test_import_has_no_scientific_dependencies(self):
        result = subprocess.run([sys.executable, '-c', "import sys; sys.path.insert(0,'src'); import capstone_mri.tractography.corrected; assert not {'numpy','nibabel','dipy'} & set(sys.modules)"], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
