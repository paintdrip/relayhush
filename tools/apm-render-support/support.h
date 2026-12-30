// SPDX-License-Identifier: MIT
// Fixed, synthetic-only frequency support classification. Unknown always uses stock.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>

namespace rh_support {
using Band = std::array<float, 65>;
struct Result {
  std::array<bool, 65> support{};
  bool eligible = false;
};
inline Result classify(const Band& far, const Band& near) {
  Result result;
  for (size_t i = 0; i < far.size(); ++i)
    if (!std::isfinite(far[i]) || !std::isfinite(near[i]) || far[i] < 0.f || near[i] < 0.f)
      return result;
  const float fmax = *std::max_element(far.begin()+1,far.end()-1);
  const float nmax = *std::max_element(near.begin()+1,near.end()-1);
  if (!(fmax > 0.f && nmax > 0.f)) return result;
  for (int i = 1; i < 64; ++i) {
    if (far[i] < .001f * fmax) continue;
    result.support[i-1] = result.support[i] = result.support[i+1] = true;
  }
  if (std::count(result.support.begin()+1,result.support.end()-1,true) > 20) return result;
  int distinct = 0, last = -3;
  for (int i = 1; i < 64; ++i) {
    if (!result.support[i] && i-last >= 3 && near[i] > .002f*nmax && near[i] > 16.f*far[i]) {
      ++distinct;
      last = i;
    }
  }
  result.eligible = distinct >= 3;
  return result;
}
}  // namespace rh_support
