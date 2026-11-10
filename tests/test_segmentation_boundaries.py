"""Small synthetic input/output contracts; no AFNI analysis or MRI inference."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from capstone_mri.segmentation import boundaries


class BoundarySafetyTests(unittest.TestCase):
    def test_guard_precedes_data_reads(self):
        with patch.object(boundaries,'require_compute_job',side_effect=RuntimeError('compute required')), patch.object(boundaries,'sha256',side_effect=AssertionError('No input reads')):
            with self.assertRaisesRegex(RuntimeError,'compute required'):
                boundaries.execute('absent','absent')

    def test_import_is_lightweight(self):
        result=subprocess.run([sys.executable,'-c',"import sys; sys.path.insert(0,'src'); import capstone_mri.segmentation.boundaries; assert not {'numpy','nibabel','matplotlib'} & set(sys.modules)"],cwd=Path(__file__).resolve().parents[1],text=True,capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr)


class BoundaryDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import numpy
            import nibabel
        except ImportError:
            raise unittest.SkipTest('Scientific dependencies absent')

    def fixture(self,tmp):
        import numpy as np
        import nibabel as nib
        data=np.zeros((6,6,6),dtype=np.uint8)
        data[1:5,1:5,1:3]=1
        data[1:5,1:5,3:5]=2
        data[2,2,3]=3;data[2,3,3]=4;data[3,3,3]=5
        image=nib.Nifti1Image(data,np.diag([.5,.5,.5,1]))
        image.header.set_xyzt_units('mm')
        source=Path(tmp)/'labels.nii.gz'
        nib.save(image,source)
        return source,data

    def test_uses_segmentation_values_and_preserves_source_geometry(self):
        import json
        import numpy as np
        import nibabel as nib
        with tempfile.TemporaryDirectory() as tmp:
            source,original=self.fixture(tmp)
            source_hash=boundaries.sha256(source)
            def fake_afni(argv,**kwargs):
                self.assertEqual(argv[0],'3dedge3')
                self.assertEqual(argv[argv.index('-scale_floats')+1],'1000')
                staged=nib.load(argv[argv.index('-input')+1])
                self.assertEqual(staged.get_data_dtype(),np.dtype('float32'))
                np.testing.assert_array_equal(staged.get_fdata(),original)
                edges=np.zeros(original.shape,dtype=np.float32);edges[2,2,2]=1
                nib.save(nib.Nifti1Image(edges,staged.affine,staged.header),argv[argv.index('-prefix')+1])
            def fake_preview(labels,mask,path): Path(path).write_bytes(b'preview fixture')
            out=Path(tmp)/'new-run'
            with patch.object(boundaries,'require_compute_job'),patch.object(boundaries.subprocess,'run',side_effect=fake_afni),patch.object(boundaries,'preview',side_effect=fake_preview):
                result=boundaries.execute(source,out)
            self.assertEqual(boundaries.sha256(source),source_hash)
            np.testing.assert_allclose(nib.load(result).affine,nib.load(source).affine)
            self.assertEqual(int(nib.load(out/'segmentation_edges_mask.nii.gz').get_fdata().sum()),1)
            report=json.loads((out/'COMPLETED.json').read_text())
            self.assertEqual(report['source_sha256'],source_hash)
            self.assertEqual(report['input_kind'],'segmentation labels, not T1 intensities')

    def test_afni_failure_cannot_create_completion_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            source,_=self.fixture(tmp)
            out=Path(tmp)/'failed-run'
            with patch.object(boundaries,'require_compute_job'),patch.object(boundaries.subprocess,'run',side_effect=subprocess.CalledProcessError(1,'3dedge3')):
                with self.assertRaises(subprocess.CalledProcessError): boundaries.execute(source,out)
            self.assertFalse((out/'COMPLETED.json').exists())


if __name__=='__main__': unittest.main()
