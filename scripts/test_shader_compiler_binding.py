import unittest
from pathlib import Path
from shader_compiler_binding import shader_command, compare_output_rows, ShaderBindingError, windows_env_value
from gpui_embedded_shaders import NAMES


class ShaderBindingTests(unittest.TestCase):

    def test_sanitized_windows_env_dictionary_case_is_not_os_environ(self):
        self.assertEqual(windows_env_value({'PROGRAMFILES(X86)':'C:/Program Files (x86)'},'ProgramFiles(x86)'),'C:/Program Files (x86)')
        with self.assertRaises(ShaderBindingError):windows_env_value({},'ProgramFiles(x86)')
        with self.assertRaises(ShaderBindingError):windows_env_value({'PROGRAMFILES(X86)':'a','ProgramFiles(x86)':'b'},'ProgramFiles(x86)')

    def test_exact_pinned_entry_profiles_and_release_flags(self):
        for name in NAMES:
            shader=Path('source.hlsl')
            args=shader_command(Path('fxc.exe'),shader,Path(name),release=True)
            stem,suffix=name.removesuffix('.cso').rsplit('_',1)
            self.assertEqual(args[args.index('/E')+1],stem+('_vertex' if suffix=='vs' else '_fragment'))
            self.assertEqual(args[args.index('/T')+1],suffix+'_4_1')
            self.assertIn('/O3',args)
            self.assertNotIn('/Zi',args)
        debug=shader_command(Path('fxc.exe'),Path('source.hlsl'),Path('quad_vs.cso'),release=False)
        self.assertIn('/Od',debug)
        self.assertIn('/Zi',debug)
        with self.assertRaises(ShaderBindingError):
            shader_command(Path('fxc.exe'),Path('source.hlsl'),Path('unexpected.cso'),release=True)

    def test_shader_reproduction_must_match_every_actual_held_object(self):
        rows=[{'source_object':name,'sha256':format(i+1,'064x'),'size':100+i} for i,name in enumerate(sorted(NAMES))]
        compare_output_rows(rows,list(reversed(rows)))
        for bad in [rows[:-1],rows+[rows[0]],[dict(rows[0],sha256='f'*64),*rows[1:]], [dict(rows[0],size=8),*rows[1:]]]:
            with self.assertRaises(ShaderBindingError):compare_output_rows(rows,bad)

if __name__=='__main__':unittest.main()
