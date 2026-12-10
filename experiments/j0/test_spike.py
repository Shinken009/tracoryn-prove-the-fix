import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import spike

class Negative(unittest.TestCase):
    def test_valid_envelope(self):
        self.assertEqual(spike.parse_envelope(json.dumps({'columns':['id'],'rows':[{'id':'A'}],'truncated':False}), ['id']), [{'id':'A'}])
    def test_truncated(self):
        with self.assertRaises(ValueError): spike.parse_envelope('{"columns":["id"],"rows":[],"truncated":true}', ['id'])
    def test_row_cap(self):
        with self.assertRaises(ValueError): spike.parse_envelope('{"columns":["id"],"rows":[],"truncated":false,"rowCap":{}}', ['id'])
    def test_error_object(self):
        with self.assertRaises(ValueError): spike.parse_envelope('{"error":{}}', ['id'])
    def test_invalid_json(self):
        with self.assertRaises(ValueError): spike.parse_envelope('not-json', ['id'])
    def test_wrong_columns(self):
        with self.assertRaises(ValueError): spike.parse_envelope('{"columns":["x"],"rows":[],"truncated":false}', ['id'])
    def test_missing_truncation_metadata(self):
        with self.assertRaises(ValueError): spike.parse_envelope('{"columns":["id"],"rows":[]}', ['id'])
    def test_empty_valid_not_evidence(self):
        self.assertEqual(spike.parse_envelope('{"columns":["id"],"rows":[],"truncated":false}', ['id']), [])
        self.assertEqual(spike.policy('A',{},1),'DENY')
    def test_old_evidence_denied(self):
        self.assertEqual(spike.policy('A',spike.receipts(['shape'],1),2),'DENY')
    def test_wrong_digest_denied(self):
        evidence=spike.receipts(['shape'],3); evidence['shape']['input_sha256']='0'*64
        self.assertEqual(spike.policy('A',evidence,3),'DENY')
    def test_unknown_denied(self):
        self.assertEqual(spike.policy('B',spike.receipts(['shape','range'],2),2),'DENY')
    def test_check_bool_not_int(self): self.assertEqual(spike.check('shape',True),'FAIL')
    def test_range(self): self.assertEqual(spike.check('range',101),'FAIL')
    def test_unknown_check(self):
        with self.assertRaises(ValueError): spike.check('untrusted-command',1)
    def test_no_gap_or_incomplete_plan(self):
        with tempfile.TemporaryDirectory() as td:
            s=spike.Reference(Path(td)/'test.sqlite'); s.seed()
            with self.assertRaises(ValueError): spike.apply(s,2,['range','shape'])
            with self.assertRaises(ValueError): spike.apply(s,1,['shape'])
            self.assertEqual(s.history(),[])
    def test_duplicate_does_not_rerun_checks(self):
        with tempfile.TemporaryDirectory() as td:
            s=spike.Reference(Path(td)/'test.sqlite'); s.seed(); names=['control','range','shape']; spike.apply(s,1,names)
            with patch.object(spike,'check',side_effect=AssertionError('duplicate executed')):
                self.assertEqual(spike.apply(s,1,names),'duplicate')
    def test_tampered_chain_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            s=spike.Reference(Path(td)/'test.sqlite'); s.seed(); spike.apply(s,1,['control','range','shape']); spike.apply(s,2,['range','shape']); event=s.history()[1]; event['previous']='bad'
            s.query('UPDATE events SET payload=? WHERE seq=2',(spike.canonical(event),))
            with self.assertRaises(ValueError): spike.state(s)
    def test_fixture_full_loop(self):
        with tempfile.TemporaryDirectory() as td:
            result=spike.exercise(lambda:spike.Reference(Path(td)/'test.sqlite'))
            self.assertEqual(len(result['checks']),9); self.assertEqual(set(result['checks'].values()),{'PASS'})

if __name__=='__main__': unittest.main()
