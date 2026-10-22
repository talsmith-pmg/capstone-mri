"""Small framework tests: no MRI arrays, inference, tracking or GUI actions."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from capstone_mri import cli, paths, runtime


class FrameworkTests(unittest.TestCase):
    def invoke(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_plan_does_not_launch_or_import_mri_libraries(self):
        with patch.object(cli.subprocess, "call", side_effect=AssertionError("No process should launch")):
            for args in [("tractography", "pilot"), ("tractography", "run"), ("segment", "unet"), ("inspect", "masks")]:
                code, out, err = self.invoke(*args)
                self.assertEqual(code, 0, err)
                self.assertEqual(json.loads(out)["mode"], "plan only")
        probe = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'src'); import capstone_mri.cli; assert 'numpy' not in sys.modules; assert 'nibabel' not in sys.modules; assert 'dipy' not in sys.modules"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(probe.returncode, 0, probe.stderr)

    def test_local_heavy_execution_is_rejected_before_launch(self):
        with patch.object(runtime.platform, "system", return_value="Darwin"), patch.object(cli.subprocess, "call", side_effect=AssertionError("No process should launch")):
            for args in [("segment", "unet", "--execute"), ("tractography", "pilot", "--execute"), ("tractography", "run", "--execute")]:
                code, _, err = self.invoke(*args)
                self.assertEqual(code, 1)
                self.assertIn("compute-node", err)

    def test_login_node_without_compute_allocation_is_rejected(self):
        with patch.object(runtime.platform, "system", return_value="Linux"), patch.dict(os.environ, {"SLURM_JOB_ID": "123"}, clear=True):
            with self.assertRaises(RuntimeError):
                runtime.require_compute_job()

    def test_planned_operations_return_explicit_not_implemented(self):
        cases = [("preprocess", "run"), ("segment", "unet", "--modality", "T2"),
                 ("tractography", "select", "--tractogram", "absent.trk", "--reference", "absent.nii.gz", "--output", "absent-out.trk"),
                 ("tractography", "bundle", "--definition", "absent.json", "--tractogram", "absent.trk", "--output", "absent-out.trk")]
        for args in cases:
            code, _, err = self.invoke(*args)
            self.assertEqual(code, 2)
            self.assertIn("Not implemented", err)

    def test_directory_initialization_and_root_override(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"CAPSTONE_ROOT": tmp}, clear=True):
            paths.prepare_directories()
            self.assertTrue((Path(tmp) / "inputs/models/unet_studio").is_dir())
            self.assertTrue((Path(tmp) / "outputs/logs").is_dir())
            self.assertEqual(paths.mono_data(), (Path(tmp) / "inputs/Mono20221220_Dec_78dir").resolve())

    def test_data_outputs_tools_and_local_configs_are_ignored(self):
        names = ["inputs/future-subject/scan.nii.gz", "inputs/future-subject/notes.txt", "outputs/new-run/summary.json", "outputs/any.txt", "tools/unet_studio.app/Contents/MacOS/unet_studio", "configs/segmentation/rorqual.local.json", "dsi_studio.app/Contents/Info.plist", "TalSmithResume.pdf"]
        result = subprocess.run(["git", "check-ignore", "--no-index", "--stdin"], input="\n".join(names) + "\n", cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(set(result.stdout.splitlines()), set(names), result.stderr)

    def test_archived_notebook_source_cells_match_complete_original(self):
        p = ROOT / "inputs/reference/original_notebooks/Rumba-For_different conditions of macaque 78dir.ipynb"
        if not p.exists():
            self.skipTest("Original notebook is private input data, absent from a fresh code clone")
        original = json.loads(p.read_text())
        archive = json.loads((ROOT / "legacy/supplied/Rumba_macaque_78dir.ipynb").read_text())
        self.assertEqual([c["source"] for c in original["cells"]], [c["source"] for c in archive["cells"]])
        self.assertTrue(all(not c.get("outputs") for c in archive["cells"]))


if __name__ == "__main__":
    unittest.main()
