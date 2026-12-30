// SPDX-License-Identifier: MIT
#include "support.h"
#include <limits>
#include <cstdio>
int main() {
 using namespace rh_support;
 Band far{},near{};
 if(classify(far,near).eligible)return 1;
 far[8]=1000.f;far[12]=700.f;far[16]=500.f;near=far;
 if(classify(far,near).eligible)return 2;
 near[23]=200.f;near[29]=120.f;near[40]=150.f;
 auto r=classify(far,near);
 if(!r.eligible||r.support[23]||!r.support[7]||!r.support[8]||!r.support[9])return 3;
 // Adjacent FFT bins at one position are not three independent witnesses.
 near=far;near[30]=near[31]=near[32]=240.f;if(classify(far,near).eligible)return 4;
 far.fill(1000.f);near.fill(1e6f);if(classify(far,near).eligible)return 5;
 far.fill(0.f);far[8]=1000.f;near[20]=std::numeric_limits<float>::quiet_NaN();
 if(classify(far,near).eligible)return 6;
 far[10]=-0.1f;near.fill(200.f);if(classify(far,near).eligible)return 7;
 std::puts("SYNTHETIC_OFFLINE_RENDER_SUPPORT broad_reference_and_uncertain_spectra_retain_stock");
}
