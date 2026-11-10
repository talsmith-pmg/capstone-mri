"""Orchestration/contracts only: no MRI analysis, inference, tracking or Slurm submission."""
import contextlib
import copy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from capstone_mri import cli
from capstone_mri.pipeline import config,workflow

TEMPLATE = Path(__file__).resolve().parents[1]/'configs/pipeline/subjects.template.json'


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        patcher=patch.object(workflow,'outputs_dir',return_value=self.root/'outputs')
        patcher.start();self.addCleanup(patcher.stop)
        raw = json.loads(TEMPLATE.read_text())
        raw['review_policy'] = 'manual'
        raw['output_root'] = str(self.root/'outputs')
        subject = raw['subjects'][0]
        subject.pop('t2',None)
        subject['segmentation']={'mode':'provided','labels':'labels.nii.gz'}
        subject['t1']='t1.nii.gz'
        subject['registration']['target_t1']='target.nii.gz'
        subject['rumba'].update(fodf='fodf.nii.gz',reference='b0.nii.gz',vertices='vertices.txt',ordering_evidence='Synthetic unit-test fixtures only')
        self.path = self.root/'config.json'
        self.path.write_text(json.dumps(raw))
        self.cfg = config.load_config(self.path)
        self.s = self.cfg['subjects'][0]
        for path in config.input_paths(self.s).values(): Path(path).write_text('dummy unit-test input, not MRI')

    def prepare(self):
        def segment(s,run):
            p=run/'initial.nii.gz'; p.write_text('initial labels'); return p
        def boundaries(labels,run):
            self.assertEqual(labels.name,'initial.nii.gz')
            d=run/'segmentation_boundaries'; d.mkdir()
            p=d/'segmentation_edges.nii.gz'; p.write_text('label boundaries')
            mask=d/'segmentation_edges_mask.nii.gz'; mask.write_text('boundary mask')
            (d/'COMPLETED.json').write_text(json.dumps({'status':'complete','source_sha256':config.sha256(labels),
                'output_sha256':{p.name:config.sha256(p),mask.name:config.sha256(mask)}}))
            return p
        def refine(s,labels,run):
            self.assertEqual(labels.name,'initial.nii.gz')
            d=run/'edge_refinement'; d.mkdir()
            p=d/'segmentation_refined_experimental.nii.gz'; p.write_text('REFINED labels')
            (d/'COMPLETED.json').write_text(json.dumps({'converged':True,'output_sha256':{p.name:config.sha256(p)}}))
            return p
        def align(s,labels,run):
            self.assertEqual(labels.read_text(),'REFINED labels')
            d=run/'alignment'; d.mkdir()
            p=d/'labels_dwi.nii.gz'; p.write_text('refined labels in diffusion space')
            audit=d/'alignment_audit.json'; audit.write_text(json.dumps({'passed':True,'sources':{str(labels):config.sha256(labels)}}))
            return p,audit
        with patch.object(workflow,'require_compute_job'), patch.object(workflow,'outputs_dir',return_value=self.root/'outputs'), patch.object(workflow,'preflight',return_value={k:workflow.artifact(v) for k,v in config.input_paths(self.s).items()}), patch.object(workflow.importlib.metadata,'version',return_value='unit-test'), patch.object(workflow,'segment',side_effect=segment),patch.object(workflow,'segmentation_boundaries',side_effect=boundaries),patch.object(workflow,'refine',side_effect=refine),patch.object(workflow,'align',side_effect=align):
            return workflow.prepare(self.cfg,self.s)

    def test_plan_imports_no_scientific_packages_or_submits(self):
        with contextlib.redirect_stdout(io.StringIO()),patch.object(workflow,'prepare',side_effect=AssertionError('No execution in plan')):
            self.assertEqual(cli.main(['pipeline','run','--config',str(self.path)]),0)
        probe=subprocess.run([sys.executable,'-c',"import sys; sys.path.insert(0,'src'); import capstone_mri.pipeline.command; assert not {'numpy','nibabel','dipy','scipy'} & set(sys.modules)"],cwd=TEMPLATE.parents[2],capture_output=True,text=True)
        self.assertEqual(probe.returncode,0,probe.stderr)

    def test_compute_guards_before_file_reads(self):
        with patch.object(workflow,'require_compute_job',side_effect=RuntimeError('compute required')),patch.object(workflow,'preflight',side_effect=AssertionError('No data reads')):
            with self.assertRaisesRegex(RuntimeError,'compute required'): workflow.prepare(self.cfg,self.s)
            with self.assertRaisesRegex(RuntimeError,'compute required'): workflow.track(self.cfg,'absent')

    def test_requires_anatomical_reference_and_explicit_sphere_contract(self):
        for key in ['reference','vertices','coordinate_frame','ordering_evidence','sphere_type']:
            raw=json.loads(self.path.read_text());raw['subjects'][0]['rumba'].pop(key)
            self.path.write_text(json.dumps(raw))
            with self.assertRaises(ValueError): config.load_config(self.path)
            self.path.write_text(json.dumps(json.loads(TEMPLATE.read_text())))
        raw=json.loads(TEMPLATE.read_text());raw['subjects'][0]['registration'].pop('target_t1')
        self.path.write_text(json.dumps(raw))
        with self.assertRaisesRegex(ValueError,'target_t1'): config.load_config(self.path)

    def test_t2_only_rejected_and_safe_unique_subjects_required(self):
        raw=json.loads(self.path.read_text());raw['subjects'][0].pop('t1');raw['subjects'][0]['t2']='t2.nii.gz'
        self.path.write_text(json.dumps(raw))
        with self.assertRaisesRegex(ValueError,'T2-only'): config.load_config(self.path)
        raw=json.loads(TEMPLATE.read_text());raw['subjects']*=2
        self.path.write_text(json.dumps(raw))
        with self.assertRaisesRegex(ValueError,'unique safe'): config.load_config(self.path)

    def test_prepare_creates_review_checkpoint_and_does_not_track(self):
        run=self.prepare()
        r=workflow.verify(run,self.cfg)
        self.assertEqual(r['status'],'awaiting_review')
        self.assertFalse((run/'COMPLETED.json').exists())
        with self.assertRaisesRegex(ValueError,'Manual policy'): workflow.review_record(self.cfg,r,None)
        review=json.loads((run/'review.template.json').read_text())
        review.update(accepted=True,evidence='Reviewed synthetic fixture only')
        (run/'review.json').write_text(json.dumps(review))
        self.assertEqual(workflow.review_record(self.cfg,r,run/'review.json')['policy'],'manual')
        review['aligned_labels_sha256']='0'*64
        (run/'review.json').write_text(json.dumps(review))
        with self.assertRaisesRegex(ValueError,'does not match'): workflow.review_record(self.cfg,r,run/'review.json')

    def test_changed_input_or_config_cannot_be_tracked(self):
        run=self.prepare()
        other=copy.deepcopy(self.cfg);other['review_policy']='automatic_experimental'
        with self.assertRaisesRegex(ValueError,'Configuration differs'): workflow.verify(run,other)
        Path(self.s['t1']).write_text('changed after preparation')
        with self.assertRaisesRegex(ValueError,'changed since preparation'): workflow.verify(run,self.cfg)

    def test_full_orchestration_tracks_refined_labels_and_packages_results(self):
        from capstone_mri.tractography import corrected
        self.cfg['review_policy']='automatic_experimental'
        run=self.prepare()
        def fake_track(c,stride,limit):
            self.assertEqual(Path(c['source_labels']).read_text(),'REFINED labels')
            self.assertEqual(Path(c['aligned_labels']).read_text(),'refined labels in diffusion space')
            self.assertEqual(c['sphere_vertices'],self.s['rumba']['vertices'])
            self.assertEqual((stride,limit),(1,None))
            d=Path(c['output_root'])/'test';d.mkdir(parents=True)
            for name in ['tractography.trk','density_map.nii.gz']:(d/name).write_text('fake result')
            (d/'summary.json').write_text(json.dumps({'streamlines':1}))
            (d/'COMPLETED.json').write_text('{}')
            return d
        with patch.object(workflow,'require_compute_job'),patch.object(corrected,'execute',side_effect=fake_track):
            workflow.track(self.cfg,run)
        self.assertEqual(json.loads((run/'COMPLETED.json').read_text())['status'],'complete')
        self.assertTrue((run/'deliverables.zip').exists())
        with zipfile.ZipFile(run/'deliverables.zip') as z:
            self.assertEqual(z.read('segmentation_boundaries/segmentation_edges.nii.gz'),b'label boundaries')
            self.assertIn('segmentation_boundaries/segmentation_edges_mask.nii.gz',z.namelist())
        self.assertIn('No human anatomical review',json.loads((run/'review.json').read_text())['evidence'])

    def test_modified_boundary_artifacts_prevent_tracking(self):
        run=self.prepare()
        (run/'segmentation_boundaries/segmentation_edges_mask.nii.gz').write_text('modified')
        with self.assertRaisesRegex(ValueError,'Segmentation boundary artifact changed'):
            workflow.verify(run,self.cfg)

    def test_concurrent_tracking_is_refused(self):
        self.cfg['review_policy']='automatic_experimental'
        run=self.prepare()
        (run/'tracking.lock').write_text('another process')
        with patch.object(workflow,'require_compute_job'):
            with self.assertRaisesRegex(ValueError,'already has a tracking process'):
                workflow.track(self.cfg,run)
        self.assertEqual((run/'tracking.lock').read_text(),'another process')

    def test_failed_preparation_preserves_failure_and_stops_later_stages(self):
        with patch.object(workflow,'require_compute_job'),patch.object(workflow,'preflight',return_value={}),patch.object(workflow.importlib.metadata,'version',return_value='unit-test'),patch.object(workflow,'segment',side_effect=RuntimeError('inference failure')),patch.object(workflow,'refine',side_effect=AssertionError('Later stages must not execute')):
            with self.assertRaisesRegex(RuntimeError,'inference failure'):
                workflow.prepare(self.cfg,self.s)
        runs=list((self.root/'outputs'/self.s['id']).glob('run_*'))
        self.assertEqual(len(runs),1)
        self.assertEqual(json.loads((runs[0]/'run.json').read_text())['status'],'failed')
        self.assertFalse((runs[0]/'COMPLETED.json').exists())

    def test_failed_tracking_cannot_claim_completion(self):
        from capstone_mri.tractography import corrected
        self.cfg['review_policy']='automatic_experimental'
        run=self.prepare()
        with patch.object(workflow,'require_compute_job'),patch.object(corrected,'execute',side_effect=RuntimeError('backend failure')):
            with self.assertRaisesRegex(RuntimeError,'backend failure'): workflow.track(self.cfg,run)
        self.assertEqual(json.loads((run/'run.json').read_text())['status'],'failed')
        self.assertFalse((run/'COMPLETED.json').exists())


if __name__ == '__main__': unittest.main()
