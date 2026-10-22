"""HTTP security and process supervision, without opening desktop viewers."""
import json
from pathlib import Path
import tempfile
import time
import unittest
try:
    from fastapi.testclient import TestClient
    from app_fixtures import fixture
    from capstone_mri.app.server import create_app
    from capstone_mri.app.jobs import Jobs
except ImportError as error:
    raise unittest.SkipTest('Install the app extra to run scientific/app tests') from error


class AppTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
        self.r=fixture(self.root/'inputs');self.app=create_app(self.root/'inputs',self.root/'outputs')
        self.client=TestClient(self.app);self.headers={'X-Session-Token':self.app.state.token}

    def tearDown(self):
        self.app.state.jobs.close();self.client.close();self.tmp.cleanup()

    def wait(self, job):
        for _ in range(100):
            result=self.client.get('/api/jobs/'+job).json()
            if result['status']!='running':return result
            time.sleep(.05)
        self.fail('Worker did not finish')

    def test_security_and_confined_browsing(self):
        self.assertEqual(self.client.get('/').status_code,200)
        self.assertEqual(self.client.post('/api/jobs/select',json=self.r).status_code,403)
        self.assertEqual(self.client.post('/api/jobs/select',json=self.r,headers={**self.headers,'Origin':'https://evil.example'}).status_code,403)
        self.assertEqual(self.client.get('/api/browse?path=/etc').status_code,400)
        (self.root/'inputs'/'escape').symlink_to('/etc',target_is_directory=True)
        listing=self.client.get('/api/browse',params={'path':str(self.root/'inputs')}).json()
        self.assertNotIn('escape',[x['name'] for x in listing['entries']])
        bad_brain=dict(self.r,brain_mask='/etc/passwd')
        self.assertEqual(self.client.post('/api/jobs/select',json=bad_brain,headers=self.headers).status_code,400)
        r=dict(self.r,reference='/etc/passwd')
        self.assertEqual(self.client.post('/api/jobs/select',json=r,headers=self.headers).status_code,400)
        self.assertEqual(self.client.get('/api/artifacts/bad/status.json').status_code,404)

    def test_worker_result_and_download(self):
        response=self.client.post('/api/jobs/select',json=self.r,headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        job=response.json()['id'];state=self.wait(job)
        self.assertEqual(state['status'],'complete',state)
        summary=self.client.get(f'/api/artifacts/{job}/summary.json').json()
        self.assertEqual(summary['counts']['retained'],2)
        preview=self.client.get(f'/api/runs/{job}/preview-recipe').json()
        self.assertEqual(Path(preview['tractogram']).name,'selected.trk')
        self.assertEqual(preview['selection'],{})
        snapshot=self.app.state.jobs.folder(job)/'recipe.json'
        value=json.loads(snapshot.read_text());value.pop('output_dir',None);snapshot.write_text(json.dumps(value))
        self.assertEqual(self.client.get(f'/api/runs/{job}/preview-recipe').json()['tractogram'],preview['tractogram'])
        trk=self.client.get(f'/api/artifacts/{job}/selected.trk?download=true')
        self.assertEqual(trk.content[:5],b'TRACK')
        self.assertIn('attachment',trk.headers['content-disposition'])
        self.assertEqual(self.client.get('/api/runs').json()[0]['status'],'complete')
        self.assertEqual(self.client.get(f'/api/artifacts/{job}/request.json').status_code,404)

    def test_cancellation_and_single_worker(self):
        response=self.client.post('/api/jobs/validate',json=self.r,headers=self.headers)
        job=response.json()['id']
        again=self.client.post('/api/jobs/validate',json=self.r,headers=self.headers)
        self.assertEqual(again.status_code,400)
        self.client.post('/api/jobs/'+job+'/cancel',json={},headers=self.headers)
        self.assertEqual(self.wait(job)['status'],'cancelled')

    def test_save_and_reload_recipe(self):
        saved=self.client.post('/api/recipes',json=self.r,headers=self.headers)
        self.assertEqual(saved.status_code,200,saved.text)
        path=Path(saved.json()['path'])
        self.assertTrue(path.is_relative_to(self.root/'inputs/recipes'))
        loaded=self.client.get('/api/recipe',params={'path':str(path)})
        self.assertEqual(loaded.json()['selection'],self.r['selection'])

    def test_memory_supervision(self):
        jobs=Jobs(self.root/'limited',budget=1)
        try:
            job=jobs.start('validate',self.r)['id']
            for _ in range(100):
                s=jobs.status(job)
                if s['status']!='running':break
                time.sleep(.05)
            self.assertEqual(s['status'],'failed')
            self.assertIn('memory',s['error'].lower())
        finally:jobs.close()


if __name__=='__main__':unittest.main()
