"""Public preflight failure detail never echoes private child output."""
from types import SimpleNamespace
import unittest
from final_native_candidate import public_stage_error
from prepare_gpui_candidate_sources import refusal_code

class StageErrorDiagnostic(unittest.TestCase):
    def test_exact_known_lock_failure_is_typed(self):
        message='actual application Cargo.lock differs; re-audit exact final feature scope'
        code=refusal_code(ValueError(message),'prepare')
        self.assertEqual(code,'SOURCE_LOCK_REQUIRES_INDEPENDENT_REAUDIT')
        result=SimpleNamespace(returncode=1,stdout=b'private path',stderr=b'GPUI_SOURCE_PREFLIGHT_REFUSED '+code.encode()+b'\r\n')
        self.assertEqual(public_stage_error(result),'FINAL_VERIFIED_GPUI_SOURCE_AND_SEPARATE_WINDOWS_EXPECTATION_REQUIRED_SOURCE_LOCK_REQUIRES_INDEPENDENT_REAUDIT')
    def test_only_exact_whitelisted_line_and_nonzero_child(self):
        valid=b'GPUI_SOURCE_PREFLIGHT_REFUSED SOURCE_LOCK_REQUIRES_INDEPENDENT_REAUDIT'
        base='FINAL_VERIFIED_GPUI_SOURCE_AND_SEPARATE_WINDOWS_EXPECTATION_REQUIRED'
        for status,stderr in [(1,b'private path\n'+valid),(1,valid+b' extra'),(1,valid+b'\n'+valid),(1,b'GPUI_SOURCE_PREFLIGHT_REFUSED PRIVATE_TOKEN'),(0,valid)]:
            self.assertEqual(public_stage_error(SimpleNamespace(returncode=status,stdout=b'token',stderr=stderr)),base)
    def test_unknown_error_maps_to_fixed_phase_without_raw_text(self):
        self.assertEqual(refusal_code(ValueError('private path or token'),'prepare'),'STAGE_PREPARATION_REFUSED')
        self.assertEqual(refusal_code(ValueError('private path or token'),'windows'),'WINDOWS_SOURCE_EXPECTATION_REFUSED')
