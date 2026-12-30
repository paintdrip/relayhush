# Optional native Windows DX12 renderer candidate

> Historical egui/DX12 entry only. The normal Windows source wizard now requests GPUI/D3D11. Its explicit DX12 diagnostic flag selects `target/voice-assisted-legacy-dx12` and cannot satisfy normal member verification. The statements below describe the older renderer revision.


The existing stock Windows voice binary was actually built and launched without arguments on GitHub's isolated hosted runner (run [52265532740](https://github.com/paintdrip/relayhush/actions/runs/52265532740)). It exited code 1: `egui_glow requires opengl 2.0+`; no visible HWND existed. Separate WGL context probe failed and D3D11 WARP succeeded, which alone is **not** D3D12 proof. No app/device capture or personal machine was used.

This isolated candidate adds explicit opt-in `relayhush-desktop/windows-native-renderer` with WGPU 24.0.5's native DX12 backend only, selects hardware first then surface-compatible software adapters, and uses the built-in Microsoft FXC compiler. No external Mesa/ANGLE/DXC DLL is downloaded or bundled. Unmodified default and Linux entry keep Glow explicitly (egui defaults to WGPU when both features compile). The Windows source helper supports `-Action Build -DownloadSdk -AllowNetwork -WindowsNativeRenderer` for private builds. The existing default helper/wizard/release path remains unchanged. This branch's ordinary GUI entry, local HWND/readback, settings interaction, closing and actual graphics adapter class are independently gated by hosted Windows CI; its isolated D3D12 WARP probe directly invokes the official DXGI EnumWarpAdapter and D3D12CreateDevice, not D3D11. No physical Windows/call/game acceptance inferred.

## Notice plan and exact dependency delta

The `cargo tree --locked -p relayhush-desktop --target x86_64-pc-windows-msvc --edges normal,build` default registry package/license graph was verified byte-for-byte unchanged relative to the stock branch (only the three first-party checkout paths differ). `Cargo.lock` adds four registry packages (gpu-allocator, pollster, presser, range-alloc), plus feature dependency edges. Renderer opt-in activates the following additional packages versus the same desktop default graph. The list is metadata/lockfile provenance, **not** legal clearance or a complete native voice closure. Before distribution compare the actual `voice-vp8-only,windows-native-renderer` normal/build closure against its separately reviewed media candidate, verify archive SHA and inherited notices for every added crate, audit generated DXGI/Khronos/Windows bindings and upstream license files, then update the explicit native notice inventory. Keep text-only reviewed closure unchanged. Do not waive current static FFmpeg blocker, publish linked binaries, or silently change `voice-vp8-only`. Source-only integration can review this opt-in separately.

| Package | Locked version | Declared license (unreviewed) | Cargo.lock registry SHA256 |
| --- | --- | --- | --- |
| `arrayvec` | `0.7.9` | MIT OR Apache-2.0 | `47a64a0fd06e123e9e3cf3ad01432af17dcab8185e8023edcf184fe696f9675d` |
| `ash` | `0.38.0+1.3.281` | MIT OR Apache-2.0 | `0bb44936d800fea8f016d7f2311c6a4f97aebd5dc86f09906139ec848cf3a46f` |
| `bit-set` | `0.8.0` | Apache-2.0 OR MIT | `08807e080ed7f9d5433fa9b275196cfc35414f66a0c79d864dc51a0d825231a3` |
| `bit-vec` | `0.8.0` | Apache-2.0 OR MIT | `5e764a1d40d510daf35e07be9eb06e75770908c27d411ee6c92109c9840eaaf7` |
| `codespan-reporting` | `0.11.1` | Apache-2.0 | `3538270d33cc669650c4b093848450d380def10c331d38c768e34cac80576e6e` |
| `egui-wgpu` | `0.31.1` | MIT OR Apache-2.0 | `d319dfef570f699b6e9114e235e862a2ddcf75f0d1a061de9e1328d92146d820` |
| `foldhash` | `0.1.5` | Zlib | `d9c4f5dac5e15c24eb999c26181a6ca40b39fe946cbe4c263c7209467bc83af2` |
| `gpu-alloc` | `0.6.2` | MIT OR Apache-2.0 | `45cf04b2726f02df5508c6de726acdc90cdf97ac771a9a0ffd8ba10a6e696bf9` |
| `gpu-alloc-types` | `0.3.1` | MIT OR Apache-2.0 | `b2bbed164dd10ed526c2e4fe3e721ca4a71c61730e5aafac6844b417b3227058` |
| `gpu-allocator` | `0.27.0` | MIT OR Apache-2.0 | `c151a2a5ef800297b4e79efa4f4bec035c5f51d5ae587287c9b952bdf734cacd` |
| `gpu-descriptor` | `0.3.2` | MIT OR Apache-2.0 | `b89c83349105e3732062a895becfc71a8f921bb71ecbbdd8ff99263e3b53a0ca` |
| `gpu-descriptor-types` | `0.2.0` | MIT OR Apache-2.0 | `fdf242682df893b86f33a73828fb09ca4b2d3bb6cc95249707fc684d27484b91` |
| `hashbrown` | `0.15.5` | MIT OR Apache-2.0 | `9229cfe53dfd69f0609a49f65461bd93001ea1ef889cd5529dd176593f5338a1` |
| `heck` | `0.5.0` | MIT OR Apache-2.0 | `2304e00983f87ffb38b55b444b5e3b60a884b5d30c0fca7d82fe33449bbe55ea` |
| `hexf-parse` | `0.2.1` | CC0-1.0 | `dfa686283ad6dd069f105e5ab091b04c62850d3e4cf5d67debad1933f55023df` |
| `khronos-egl` | `6.0.0` | MIT/Apache-2.0 | `6aae1df220ece3c0ada96b8153459b67eebe9ae9212258bb0134ae60416fdf76` |
| `naga` | `24.0.0` | MIT OR Apache-2.0 | `e380993072e52eef724eddfcde0ed013b0c023c3f0417336ed041aa9f076994e` |
| `ordered-float` | `4.6.0` | MIT | `7bb71e1b3fa6ca1c61f383464aaf2bb0e2f8e772a1f01d486832464de363b951` |
| `pollster` | `0.4.0` | Apache-2.0/MIT | `2f3a9f18d041e6d0e102a0a46750538147e5e8992d3b4873aaafee2520b00ce3` |
| `presser` | `0.3.1` | MIT OR Apache-2.0 | `e8cf8e6a8aa66ce33f63993ffc4ea4271eb5b0530a9002db8455ea6050c77bfa` |
| `range-alloc` | `0.1.5` | MIT OR Apache-2.0 | `ca45419789ae5a7899559e9512e58ca889e41f04f1f2445e9f4b290ceccd1d08` |
| `renderdoc-sys` | `1.1.0` | MIT OR Apache-2.0 | `19b30a45b0cd0bcca8037f3d0dc3421eaf95327a17cad11964fb8179b4fc4832` |
| `rustc-hash` | `1.1.0` | Apache-2.0/MIT | `08d43f7aa6b08d49f382cde6a7982047c3426db949b1424bc4b7ec9ae12c6ce2` |
| `rustc-hash` | `2.1.5` | Apache-2.0 OR MIT | `2af34bff64b5830c0d8e220b4e63492bc310b6abc7a97cd7dd4e28899b98ffbf` |
| `spirv` | `0.3.0+sdk-1.3.268.0` | Apache-2.0 | `eda41003dc44290527a59b13432d4a0379379fa074b70174882adfbdfd917844` |
| `strum` | `0.26.3` | MIT | `8fec0f0aef304996cf250b31b5a10dee7980c85da9d759361292b8bca5a18f06` |
| `strum_macros` | `0.26.4` | MIT | `4c6bee85a5a24955dc440386795aa378cd9cf82acd5f764469152d2270e581be` |
| `termcolor` | `1.4.1` | Unlicense OR MIT | `06794f8f6c5c898b3275aebefa6b8a1cb24cd2c6c79397ab15774837a0bc5755` |
| `thiserror` | `1.0.69` | MIT OR Apache-2.0 | `b6aaf5339b578ea85b50e080feb250a3e8ae8cfcdff9a461c9ec2904bc923f52` |
| `thiserror-impl` | `1.0.69` | MIT OR Apache-2.0 | `4fee6c4efc90059e10f81e6d42c60a18f76588c3d74cb83a0b242a2b6c7504c1` |
| `type-map` | `0.5.1` | MIT/Apache-2.0 | `cb30dbbd9036155e74adad6812e9898d03ec374946234fbcebd5dfc7b9187b90` |
| `unicode-width` | `0.1.14` | MIT OR Apache-2.0 | `7dd6e30e90baa6f72411720665d41d89b9a3d039dc45b8faea1ddd07f617f6af` |
| `unicode-xid` | `0.2.6` | MIT OR Apache-2.0 | `ebc1c04c71510c7f702b52b7c350734c9ff1295c464a03335b00bb84fc54f853` |
| `wgpu` | `24.0.5` | MIT OR Apache-2.0 | `6b0b3436f0729f6cdf2e6e9201f3d39dc95813fad61d826c1ed07918b4539353` |
| `wgpu-core` | `24.0.5` | MIT OR Apache-2.0 | `7f0aa306497a238d169b9dc70659105b4a096859a34894544ca81719242e1499` |
| `wgpu-hal` | `24.0.4` | MIT OR Apache-2.0 | `f112f464674ca69f3533248508ee30cb84c67cf06c25ff6800685f5e0294e259` |
| `wgpu-types` | `24.0.0` | MIT OR Apache-2.0 | `50ac044c0e76c03a0378e7786ac505d010a873665e2d51383dcff8dd227dc69c` |
| `winapi-util` | `0.1.11` | Unlicense OR MIT | `c2a7b1c03c876122aa43f3020e6c3c3ee5c05081c9a00739faf7503aeba10d22` |
| `windows` | `0.58.0` | MIT OR Apache-2.0 | `dd04d41d93c4992d421894c18c8b43496aa748dd4c081bac0dc93eb0489272b6` |
| `windows-core` | `0.58.0` | MIT OR Apache-2.0 | `6ba6d44ec8c2591c134257ce647b7ea6b20335bf6379a27dac5f1641fcf59f99` |
| `windows-implement` | `0.58.0` | MIT OR Apache-2.0 | `2bbd5b46c938e506ecbce286b6628a02171d56153ba733b6c741fc627ec9579b` |
| `windows-interface` | `0.58.0` | MIT OR Apache-2.0 | `053c4c462dc91d3b1504c6fe5a726dd15e216ba718e84a0e46a88fbe5ded3515` |
| `windows-result` | `0.2.0` | MIT OR Apache-2.0 | `1d1043d8214f791817bab27572aaa8af63732e11bf84aa21a45a78d6c317ae0e` |
| `windows-strings` | `0.1.0` | MIT OR Apache-2.0 | `4cd9b125c486025df0eabcb585e62173c6c9eddcec5d117d3b6e8c30e2ee4d10` |

Official references: [DXGI EnumWarpAdapter](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_4/nf-dxgi1_4-idxgifactory4-enumwarpadapter), [D3D12CreateDevice](https://learn.microsoft.com/en-us/windows/win32/api/d3d12/nf-d3d12-d3d12createdevice), [eframe 0.31.1 NativeOptions](https://docs.rs/eframe/0.31.1/eframe/struct.NativeOptions.html), [egui-wgpu 0.31.1 WgpuSetupCreateNew](https://docs.rs/egui-wgpu/0.31.1/egui_wgpu/struct.WgpuSetupCreateNew.html), [WGPU 24 Dx12Compiler](https://docs.rs/wgpu-types/24.0.0/wgpu_types/enum.Dx12Compiler.html).

The stable candidate requests `stable-client`, which includes this renderer for
Windows, VP8 screen policy and sealed member-flavor update handling. Unmodified
legacy text preview remains on its original renderer. In the [stock-SDK
diagnostic](https://github.com/paintdrip/relayhush/actions/runs/52273037901)
the exact voice desktop opened a normal owned HWND and supplied [idle resource
samples](benchmarks/WINDOWS-NATIVE-IDLE-2026-12-28.md). The subsequent
interaction-pixel check did not pass; this is neither signed media packaging
nor a physical Windows/graphics certification.
