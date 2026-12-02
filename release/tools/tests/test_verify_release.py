import importlib.util,pathlib,tempfile,unittest,json
P=pathlib.Path(__file__).resolve().parents[1]/'verify_release.py'
spec=importlib.util.spec_from_file_location('release_verifier',P);r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
class LockTests(unittest.TestCase):
 def lock(self):return {'schema':1,'version':'1.8.0','mode':'stable','sources':dict(launcher='a'*40,link='b'*40,site='c'*40),'androidCertificateSha256':'d'*64}
 def test_valid_lock(self):r.validate_lock(self.lock())
 def test_incomplete_sources(self):
  x=self.lock();del x['sources']['link']
  with self.assertRaises(ValueError):r.validate_lock(x)
 def test_candidate_version_rejected(self):
  x=self.lock();x['version']='1.8.0-rc.1'
  with self.assertRaises(ValueError):r.validate_lock(x)
 def test_unknown_mode_rejected(self):
  x=self.lock();x['mode']='debug'
  with self.assertRaises(ValueError):r.validate_lock(x)
 def test_ref_instead_of_sha_rejected(self):
  x=self.lock();x['sources']['link']='main'
  with self.assertRaises(ValueError):r.validate_lock(x)
 def test_certificate_required(self):
  x=self.lock();x['androidCertificateSha256']=''
  with self.assertRaises(ValueError):r.validate_lock(x)
 def test_conflicting_inventory_is_not_overwritten(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'manifest.json';r.save(p,{'sha':'first'});r.save(p,{'sha':'first'})
   with self.assertRaises(ValueError):r.save(p,{'sha':'other'})
   self.assertEqual(json.loads(p.read_text(encoding='utf-8')),{'sha':'first'})
if __name__=='__main__':unittest.main()
