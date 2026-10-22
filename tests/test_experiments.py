import copy
import json
from pathlib import Path
import tempfile
import unittest
try:
    import numpy as np
    import nibabel as nib
    from app_fixtures import fixture
    from capstone_mri.imaging import cell, visited_voxels
    from capstone_mri.experiments.recipes import resolve_recipe
    from capstone_mri.experiments.engine import execute, validate, compare, sample, Control, Cancelled, atomic_json
    from capstone_mri.tractography.selection import select_streamlines
except ImportError as error:
    raise unittest.SkipTest('Install the app extra to run scientific/app tests') from error


class Experiments(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = Path(self.tmp.name).resolve()
        self.recipe = resolve_recipe(fixture(self.p / 'input'), self.p)

    def tearDown(self):
        self.tmp.cleanup()

    def run_recipe(self, name, recipe=None):
        p = self.p / name
        result = execute(recipe or self.recipe, p)
        atomic_json(p / 'status.json', {'status': 'complete'})
        return p, result

    def test_endpoint_reversal_metadata_and_density(self):
        p, s = self.run_recipe('a')
        self.assertEqual(s['counts']['examined'], 4)
        self.assertEqual(s['counts']['retained'], 2)
        self.assertEqual(s['length_mm']['mean'], 8)
        output = nib.streamlines.load(p / 'selected.trk')
        np.testing.assert_equal(output.tractogram.data_per_streamline['weight'].ravel(), [1, 2])
        np.testing.assert_equal(output.tractogram.data_per_point['scalar'][0].ravel(), [0, 1])
        np.testing.assert_allclose(output.streamlines[0], [[1, 2, 2], [9, 2, 2]])
        den = nib.load(p / 'density.nii.gz').get_fdata()
        self.assertEqual(den.sum(), 18)
        self.assertEqual(nib.load(p / 'density_normalized.nii.gz').get_fdata().sum(), 9)

    def test_passage_required_excluded_and_shape(self):
        r = copy.deepcopy(self.recipe);r['selection'].update(mode='through', include=['C'])
        _, s = self.run_recipe('b', r); self.assertEqual(s['counts']['retained'], 3)
        r['selection']['min_tortuosity'] = 1
        _, s = self.run_recipe('c', r); self.assertEqual(s['counts']['retained'], 2)
        r['selection']['exclude'] = ['C']
        p, s = self.run_recipe('d', r); self.assertEqual(s['counts'].get('retained', 0), 0)
        self.assertEqual(len(nib.streamlines.load(p / 'selected.trk').streamlines), 0)

    def test_length_filter(self):
        r = copy.deepcopy(self.recipe);r['selection']['min_length'] = 9
        _, s = self.run_recipe('length', r);self.assertEqual(s['counts'].get('retained', 0), 0)

    def test_boundaries_and_sparse_segments(self):
        np.testing.assert_equal(cell([.5, -.5, 1.499]), [1, 0, 1])
        cells = visited_voxels(np.array([[0., 1, 1], [3., 1, 1]]))
        np.testing.assert_equal(cells[:, 0], [0, 1, 2, 3])
        cells = visited_voxels(np.array([[.5, 1, 1], [2.5, 1, 1]]))
        np.testing.assert_equal(cells[:, 0], [1, 2, 3])

    def test_nonidentity_affine_and_geometry_rejection(self):
        affine=np.diag([2., 2., 2., 1.]);affine[:3,3]=[-10, 20, 5]
        r=resolve_recipe(fixture(self.p/'scaled',affine),self.p)
        _, s=self.run_recipe('scaled_run',r);self.assertEqual(s['length_mm']['mean'],16)
        im=nib.Nifti1Image(np.zeros((12,12,6)),np.eye(4));nib.save(im,self.p/'wrong.nii.gz')
        r['regions']['A']['path']=str(self.p/'wrong.nii.gz')
        with self.assertRaises(ValueError):validate(r)

    def test_invalid_streamlines(self):
        for points, reason in [(np.array([[np.nan,0,0],[1,1,1]]),'invalid_coordinates'),(np.array([[0,0,0],[100,1,1]]),'outside_reference')]:
            result=select_streamlines(points,np.eye(4),(12,12,6),{}, {})
            self.assertEqual(result[1],reason)

    def test_invalid_all_fails(self):
        r=copy.deepcopy(self.recipe)
        tr=nib.streamlines.Tractogram([np.array([[50.,0,0],[60.,0,0]])],affine_to_rasmm=np.eye(4))
        nib.streamlines.save(tr,self.p/'bad.tck');r['tractogram']=str(self.p/'bad.tck')
        with self.assertRaisesRegex(ValueError,'no valid'):self.run_recipe('bad',r)

    def test_recipe_validation_and_probability(self):
        r=copy.deepcopy(self.recipe);r['selection']['min_length']=20;r['selection']['max_length']=10
        with self.assertRaises(ValueError):resolve_recipe(r,self.p)
        r=copy.deepcopy(self.recipe);r['alignment_confirmed']=False
        with self.assertRaises(ValueError):resolve_recipe(r,self.p)
        nib.save(nib.Nifti1Image(np.ones((12,12,6),dtype=np.float32)*.8,np.eye(4)),self.p/'prob.nii.gz')
        r=copy.deepcopy(self.recipe);r['regions']['C']={'path':str(self.p/'prob.nii.gz')}
        with self.assertRaises(ValueError):validate(r)
        r['regions']['C']['threshold']=.5;self.assertTrue(validate(r)['valid'])

    def test_sampling_determinism_and_cache(self):
        r=copy.deepcopy(self.recipe);r['preview']['sample_size']=2
        a=sample(r,self.p,Control());b=sample(r,self.p,Control())
        for x,y in zip(a,b):np.testing.assert_equal(x,y)
        self.assertEqual(len(a),2)

    def test_comparisons(self):
        a,_=self.run_recipe('a');b,_=self.run_recipe('b')
        c=compare(a,b);self.assertEqual(c['jaccard'],1);self.assertEqual(c['occupancy_dice'],1)
        r=copy.deepcopy(self.recipe);r['selection']['mode']='through'
        d,_=self.run_recipe('d',r);self.assertEqual(compare(a,d)['shared'],2)
        import shutil
        other=self.p/'different.trk';shutil.copyfile(r['tractogram'],other)
        obj=nib.streamlines.load(other)
        obj.tractogram.streamlines[0][0,1] += .1
        obj.save(other)
        r['tractogram']=str(other)
        e,_=self.run_recipe('e',r);c=compare(a,e);self.assertFalse(c['same_source']);self.assertNotIn('jaccard',c)
        s=json.loads((e/'summary.json').read_text());s['space']='different';atomic_json(e/'summary.json',s)
        with self.assertRaises(ValueError):compare(a,e)

    def test_atlas_union_and_tck_input(self):
        atlas=np.zeros((12,12,6),dtype=np.int16);atlas[1,:,:]=1;atlas[2,:,:]=2
        nib.save(nib.Nifti1Image(atlas,np.eye(4)),self.p/'atlas.nii.gz')
        r=copy.deepcopy(self.recipe);r['regions']['A']={'path':str(self.p/'atlas.nii.gz'),'labels':[1,2]}
        _,s=self.run_recipe('atlas',r);self.assertEqual(s['counts']['retained'],2)
        obj=nib.streamlines.load(r['tractogram'])
        nib.streamlines.save(obj.tractogram,self.p/'source.tck')
        r['tractogram']=str(self.p/'source.tck')
        out,s=self.run_recipe('tck',r);self.assertEqual(s['counts']['retained'],2)
        np.testing.assert_allclose(nib.streamlines.load(out/'selected.trk').streamlines[0],[[1,2,2],[9,2,2]])

    def test_specific_labels_from_one_atlas_remain_distinct(self):
        atlas=np.zeros((12,12,6),dtype=np.int16);atlas[1,:,:]=1;atlas[9,:,:]=2
        path=self.p/'paired_atlas.nii.gz';nib.save(nib.Nifti1Image(atlas,np.eye(4)),path)
        r=copy.deepcopy(self.recipe)
        root={'path':str(path),'labels':[1,2],'label_names':{'1':'Test A','2':'Test B'}}
        r['regions']={'Cortex':root}
        for label in (1,2):
            r['regions'][f'Cortex / label {label}']={**root,'labels':[label],'derived_from':{'region':'Cortex','label':label}}
        r['selection']={'pair':['Cortex / label 1','Cortex / label 2'],'mode':'endpoints'}
        r=resolve_recipe(r,self.p)
        run,summary=self.run_recipe('specific_atlas',r)
        self.assertEqual(summary['counts']['retained'],2)
        snapshot=json.loads((run/'recipe.json').read_text())
        self.assertEqual(snapshot['regions']['Cortex / label 1']['labels'],[1])
        self.assertEqual(snapshot['regions']['Cortex / label 2']['labels'],[2])

    def test_brain_surface_mask_is_display_only_and_fingerprinted(self):
        r=copy.deepcopy(self.recipe);r['brain_mask']=r['regions']['A']['path']
        run,summary=self.run_recipe('brain_mask_run',r)
        self.assertEqual(summary['counts']['retained'],2)
        self.assertIn(r['brain_mask'],summary['fingerprints'])
        r['brain_mask']=str(self.p/'bad_brain.nii.gz')
        nib.save(nib.Nifti1Image(np.ones((4,4,4)),np.eye(4)),r['brain_mask'])
        with self.assertRaises(ValueError):validate(r)

    def test_camera_settings_do_not_invalidate_sample_cache(self):
        r=copy.deepcopy(self.recipe)
        sample(r,self.p,Control())
        before=[p.name for p in (self.p/'sample-cache').glob('*.npz')]
        r['preview']['camera']={'brain_opacity':.25,'mask_opacities':{'A':.7}}
        sample(r,self.p,Control())
        self.assertEqual(before,[p.name for p in (self.p/'sample-cache').glob('*.npz')])

    def test_cli_engine_equivalence(self):
        import subprocess,sys,os
        env=os.environ.copy();env['CAPSTONE_OUTPUTS']=str(self.p/'cli_outputs')
        result=subprocess.run([sys.executable,'scripts/capstone','tractography','select','--recipe',str(self.p/'input/recipe.json'),'--execute'],env=env,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        folder=Path(result.stdout.strip().splitlines()[-1])
        summary=json.loads((folder/'summary.json').read_text())
        self.assertEqual(summary['counts']['retained'],2)
        self.assertTrue(folder.is_relative_to(self.p/'cli_outputs'))

    def test_controls(self):
        p=self.p/'cancel';p.mkdir();(p/'cancel').touch()
        with self.assertRaises(Cancelled):Control(p).check()
        with self.assertRaises(MemoryError):Control(budget=1).check()


if __name__=='__main__':unittest.main()
