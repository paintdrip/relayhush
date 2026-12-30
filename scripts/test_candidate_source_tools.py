"""Private final source routing can be verified without a native SDK, frozen ref or release."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
class SourceRoutes(unittest.TestCase):
    def test_patch_and_shader_helper_are_frozen_repo_tools_not_inputs_from_the_cargo_stage(self):
        from check_gpui_candidate_tools import canonical_tools
        from build_noffmpeg_windows import G722_PATCH_SHA,verified_g722_patch_bytes
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            base=Path(d).resolve();project=base/'canonical';stage=base/'stage'/'source'
            project.mkdir();stage.mkdir(parents=True)
            for name in ('Cargo.toml','Cargo.lock'):
                (stage/name).write_text('private model',encoding='utf-8')
            (stage/'crates').mkdir()
            for rel in ('scripts/gpui_embedded_shaders.py','tools/native-sdk/patches/no-g722-builtins.patch'):
                out=project/rel;out.parent.mkdir(parents=True);shutil.copyfile(ROOT/rel,out)
            def git(*args):return subprocess.check_output(['git','-C',str(project),*args],stderr=subprocess.DEVNULL).decode().strip()
            git('init','-q');git('-c','core.autocrlf=false','add','.')
            git('-c','user.name=Relayhush fixture','-c','user.email=fixture@example.invalid','commit','-qm','fixed tools')
            revision=git('rev-parse','HEAD');patch,helper=canonical_tools(project,stage,revision)
            self.assertEqual(hashlib.sha256(verified_g722_patch_bytes(patch)).hexdigest(),G722_PATCH_SHA)
            self.assertEqual(helper,project/'scripts/gpui_embedded_shaders.py')
            for invalid in ('0'*40,'HEAD'):
                with self.assertRaises(ValueError):canonical_tools(project,stage,invalid)
            (stage/'scripts').mkdir()
            with self.assertRaises(ValueError):canonical_tools(project,stage,revision)
            (stage/'scripts').rmdir();helper.write_bytes(helper.read_bytes()+b'\n')
            with self.assertRaises(ValueError):canonical_tools(project,stage,revision)
