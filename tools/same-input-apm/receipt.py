"""Do not promote shadow conclusions unless the stock model agrees with actual samples in each window."""
import re,sys
def qualified(line):
 tokens=line.split()
 if len(tokens)!=3+16 or tokens[:3]!=['GPUI_NATIVE_SAME_INPUT','BASELINE','a']:return False
 keys=('n','valid_mirror','input','actual','stock','linear','zero_decay','no_aec','err_rms','actual_rms','stock_rms','changed_ppm','analog_min','analog_max','delay_min','delay_max')
 try:
  if any(not re.fullmatch(k+'=[0-9]{1,8}',x) for k,x in zip(keys,tokens[3:])):return False
  v={k:int(x.split('=')[1]) for k,x in zip(keys,tokens[3:])}
  return 6<=v['n']<=16 and v['valid_mirror']==1 and v['input']>=40 and v['changed_ppm']==0 and v['err_rms']==0 and v['actual']==v['stock']
 except ValueError:return False
if __name__=='__main__':
 ok=False
 for line in sys.stdin:
  print(line,end='',flush=True);ok|=qualified(line)
 print('GPUI_SAME_INPUT_REAL_BASELINE '+('MATCHED' if ok else 'UNKNOWN'),flush=True);sys.exit(0 if ok else 3)
