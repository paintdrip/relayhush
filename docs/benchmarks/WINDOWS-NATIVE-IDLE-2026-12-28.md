# Actual private Windows voice Build: idle, not a game benchmark

[Full runner job and exact source](https://github.com/paintdrip/relayhush/actions/runs/52273037901/job/161654470186)
on Windows Server 2022, GitHub-hosted session 2, four logical processors.
The input EXE was explicitly staged and hashed after the source helper built
it and before any tests capable of rebuilding it. Exact feature self-check,
PID-owned rendered 1000×673 window, explicit D3D12 software WARP feature
level 11, 20 s warmup, then 30 × approximately one-second samples. Those are
successful stages. A **later interaction assertion failed** to observe
changed pixels; closing/relaunch actions were not reached. This is not a
full Windows acceptance run or an approved redistributable build.

| Measurement | Relayhush Windows lab | Discord on same host |
|---|---:|---:|
| Desktop EXE | 45,652,992 B (43.54 MiB) | not tested |
| Server EXE (separate process) | 3,792,384 B (3.62 MiB) | not applicable |
| Desktop working set p95 (resident, includes shared pages) | 59,543,552 B (56.79 MiB) | not tested |
| Desktop private bytes p95 (commit, **not** resident RAM) | 421,302,272 B (401.79 MiB) | not tested |
| Mean CPU (100% = all four logical processors) | 0% as sampled | not tested |

No participant joined a call, no hardware endpoint was used, no game was
running, no video was encoded and no private personally used computer was
touched. This diagnostic used the upstream media SDK and software graphics;
it does not report signed/installed/MSI/portable size, physical-Windows
working set on a GPU, RAM/call, or total cost across Windows system services.
A displayed zero over 30 s is not a claim that the program never uses CPU.

For context only, [historical Linux text/idle numbers](2026-12-25-alpha2-linux/REPORT.md)
used another build and OS. The independent [native confirmed-duplex lab](../NATIVE-GUI-CENTRAL-CALL-LAB.md)
measures its own two processes; do not compare one-core CPU from that probe
to total normalized Windows CPU without converting the denominator. The
[physical procedure](../ACCEPTANCE.md) specifies like-for-like comparisons
and disallows claiming less RAM/CPU than Discord without the same workload.
