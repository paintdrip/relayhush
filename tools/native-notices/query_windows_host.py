#!/usr/bin/env python3
import os,subprocess,sys
args=sys.argv[1:]
rustc=os.environ['REAL_RUSTC']
if args in (['-vV'],['--version','--verbose']):
 print(subprocess.check_output([rustc,*args],text=True).replace('host: x86_64-unknown-linux-gnu','host: x86_64-pc-windows-msvc'),end='')
elif any(arg=='--print' or arg.startswith('--print=') for arg in args):
 if '--target' not in args and not any(arg.startswith('--target=') for arg in args):args.extend(['--target','x86_64-pc-windows-msvc'])
 raise SystemExit(subprocess.run([rustc,*args]).returncode)
else:raise SystemExit('query-only wrapper; compilation forbidden')
