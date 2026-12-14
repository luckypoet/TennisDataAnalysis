#pragma once

#include "trajectory.h"
#include "types.h"

namespace tennis {
namespace analyzer {

struct Speeds {
  double hit_kmh = 0.0;
  double pre_land_kmh = 0.0;
  double avg_kmh = 0.0;
};

Speeds ComputeSpeeds(const std::vector<trajectory::Sample>& samples,
                     const trajectory::Landing& landing);

struct BoundsDecision {
  BoundsResult result = BoundsResult::Uncertain;
  double dist_to_line_m = 0.0;
};

// world_x/world_y 为落点。target_sign 为发球目标半场符号（+1 或 -1），
// 传 0 表示非发球。singles=true 使用单打边线。
BoundsDecision ClassifyBounds(double world_x, double world_y,
                              bool singles, int target_sign);

}  // namespace analyzer
}  // namespace tennis
