import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from do_ncf_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Dominican NCF', 'Dominican Republic NCF', 'DO NCF', 'do.ncf', 'Numero de Comprobante Fiscal', 'Comprobante Fiscal in Dominican Republic', 'Dominican Comprobante Fiscal', 'Dominican e-CF', 'Dominican receipt number', 'Dominican invoice number'):
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate NCF', 'We check comprobante fiscal'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```\nvalidate Dominican NCF\n```\n~~~\ncheck DO NCF\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.do.ncf\nstdnum.do.ncf.validate(x)', 'import stdnum.do.ncf as c\nc.is_valid(x)', 'from stdnum.do import ncf as c\nc.validate(x)', 'from stdnum.do.ncf import validate as v\nv(x)', 'validate_do_ncf(x)', 'is_valid_dominican_ncf(x)', 'check_dominican_republic_ncf(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('validate_ncf(x)', 'from stdnum.do.ncf import validate\nvalidate = other\nvalidate(x)', 'from stdnum.do import ncf as c\nc = other\nc.validate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)
        for module in ('stdnum.do.rnc', 'stdnum.do.cedula', 'stdnum.es.nif'):
            for source in (f'import {module}\n{module}.validate(x)', f'import {module} as c\nc.is_valid(x)', f'from {module} import validate as validate_do_ncf\nvalidate_do_ncf(x)'):
                self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Dominican NCF.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.do.ncf import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'do_ncf_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-do-ncf-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Dominican NCF.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.do.ncf import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-do-ncf-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check Dominican NCF.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'do_ncf_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        for args in (['audit', str(ROOT)], [str(ROOT)]):
            result = subprocess.run([sys.executable, '-m', 'do_ncf_validation_claim_audit'] + args, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        import pkgutil
        import stdnum.do
        from stdnum.do import ncf
        self.assertEqual({m.name for m in pkgutil.iter_modules(stdnum.do.__path__)}, {'cedula', 'ncf', 'rnc'})
        for name in ('compact', 'validate', 'is_valid', 'check_dgii'):
            self.assertTrue(callable(getattr(ncf, name)))
        for name in ('format', 'calc_check_digit', 'calc_check_digits', 'checksum', 'info', 'split', 'mask', 'get_type'):
            self.assertFalse(hasattr(ncf, name))

    def test_values(self):
        from stdnum.do import ncf
        for value in ('B0100000005', 'b0100000005', ' b01 00000005 ', 'E310000000005', 'A020010210100000005', 'P020010210100000005', 'B1700000005', 'E470000000005', 'B0100000000', 'E310000000000'):
            with self.subTest(value=value):
                self.assertEqual(ncf.validate(value), ncf.compact(value))
                self.assertTrue(ncf.is_valid(value))
        self.assertEqual(ncf.compact('b01-000 00005'), 'B01-00000005')
        for typ in ('01', '02', '03', '04', '11', '12', '13', '14', '15', '16', '17'):
            self.assertTrue(ncf.is_valid('B' + typ + '00000005'))
        for typ in ('31', '32', '33', '34', '41', '43', '44', '45', '46', '47'):
            self.assertTrue(ncf.is_valid('E' + typ + '0000000005'))

    def test_errors(self):
        from stdnum.do import ncf
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidComponent
        for error, values in ((InvalidLength, ('', '   ', 'B010000000', 'B01000000050', 'B01-00000005', 'B01.00000005', 'B01/00000005')), (InvalidFormat, ('Z0100000005', 'B010000000A', 'E31000000000A', '10100000005', '1310000000005')), (InvalidComponent, ('B9900000005', 'B0500000005', 'E990000000005', 'E010000000005', 'A020010299100000005'))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        ncf.validate(value)
                    self.assertFalse(ncf.is_valid(value))
