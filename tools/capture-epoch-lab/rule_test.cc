// SPDX-License-Identifier: MIT
#include "receipt_rule.h"
#include <cstdio>
int main(){
 rh_epoch::Rule r;
 auto need=[](bool pass,const char* why){if(!pass)std::fprintf(stderr,"FAIL_CAPTURE_EPOCH_%s\n",why);return pass;};
 if(!need(!r.before_open().reopening,"FIRST"))return 1;
 r.confirmed(false);for(int i=0;i<60;++i)r.callback();
 if(!need(!r.before_open().reopening,"NEVER_OPENED"))return 2;
 r.confirmed(true);for(int i=0;i<900;++i)r.callback();r.confirmed(false);
 for(int i=0;i<19;++i)r.callback();r.confirmed(false);
 auto short_gap=r.before_open();
 if(!need(short_gap.reopening&&!short_gap.eligible&&short_gap.elapsed==19,"SHORT_CLOSED_INTERVAL"))return 3;
 r.callback();auto gap=r.before_open();
 if(!need(gap.reopening&&gap.eligible&&gap.elapsed==20,"ACTUAL_SILENT_CALLBACK_INTERVAL"))return 4;
 r.confirmed(true);
 if(!need(!r.before_open().reopening,"NO_SECOND_START"))return 5;
 r.confirmed(false);auto paused=r.before_open();
 if(!need(paused.reopening&&!paused.eligible&&!paused.elapsed,"DORMANT_DEVICE"))return 6;
 std::puts("CAPTURE_EPOCH_RULE_NO_DEVICE_PASS");return 0;
}
