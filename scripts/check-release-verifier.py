"""Offline parser/fail-closed tests; no assertion about authenticity of real Relate."""
import importlib.util, pathlib, tempfile, unittest
p=pathlib.Path(__file__).with_name('verify-relate-release.py')
spec=importlib.util.spec_from_file_location('verify',p); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
class Tests(unittest.TestCase):
    def test_manifest(self):
        name='relate-linux-amd64'; h=m.ASSETS[name]; self.assertEqual(m.manifest_entry(f'# relate-release-version: v1.5.0\n{h}  {name}\n'.encode(),name),h)
    def test_wrong_version(self):
        with self.assertRaises(ValueError): m.manifest_entry(b'# relate-release-version: v1.4.0\n','relate-linux-amd64')
    def test_duplicate(self):
        name='relate-linux-amd64'; row=f'{m.ASSETS[name]}  {name}\n'
        with self.assertRaises(ValueError): m.manifest_entry(('# relate-release-version: v1.5.0\n'+row*2).encode(),name)
    def test_missing_asset(self):
        with self.assertRaises(ValueError): m.manifest_entry(b'# relate-release-version: v1.5.0\n','relate-linux-amd64')
    def test_bad_key(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/'key'; p.write_text('ssh-ed25519 AAAA')
            with self.assertRaises(ValueError): m.pinned_key(p)
if __name__=='__main__': unittest.main()
