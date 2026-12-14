#include "tennis/analyzer.h"
#include "tennis/constants.h"
#include <algorithm>
#include <cmath>

namespace tennis {
namespace analyzer {

Speeds ComputeSpeeds(const std::vector<trajectory::Sample>& samples,
                     const trajectory::Landing& landing) {
  Speeds out;
  if (samples.empty() || !landing.found) return out;

  out.hit_kmh = constants::kmhFromMs(
      trajectory::Velocity(samples.front().s).norm());

  // 落地前速度：窗口 [t_land - 0.1s, t_land] 内的时间加权平均速率。
  const double window = 0.10;
  const double t0 = std::max(0.0, landing.t - window);
  double integral = 0.0;
  double span = 0.0;
  for (std::size_t i = 1; i < samples.size(); ++i) {
    const double a = samples[i - 1].t;
    const double b = samples[i].t;
    if (b < t0 || a > landing.t) continue;
    const double lo = std::max(a, t0);
    const double hi = std::min(b, landing.t);
    if (hi <= lo) continue;
    const double va = trajectory::Velocity(samples[i - 1].s).norm();
    const double vb = trajectory::Velocity(samples[i].s).norm();
    integral += 0.5 * (va + vb) * (hi - lo);
    span += hi - lo;
  }
  if (span > 1e-9) {
    out.pre_land_kmh = constants::kmhFromMs(integral / span);
  }

  // 全程平均速度：击球点到落点的轨迹弧长 / 时间。
  double arc = 0.0;
  for (std::size_t i = 1; i < samples.size(); ++i) {
    if (samples[i].t > landing.t) break;
    arc += (trajectory::Position(samples[i].s) -
            trajectory::Position(samples[i - 1].s)).norm();
  }
  if (landing.t > 1e-9) {
    out.avg_kmh = constants::kmhFromMs(arc / landing.t);
  }
  return out;
}

BoundsDecision ClassifyBounds(double world_x, double world_y,
                              bool singles, int target_sign) {
  using namespace constants;
  BoundsDecision d;

  const double y_limit = singles ? kSinglesHalfWidth : kDoublesHalfWidth;
  const double ax = std::abs(world_x);
  const double ay = std::abs(world_y);

  double dist_x = 0.0;
  double dist_y = 0.0;
  bool inside = false;

  // 每一维的"越界量"：未越界时为 0。判定时只考虑真正越界的维度，
  // 否则"未越界维度"的 0 会把远处出界球误判为压线。
  double violation_x = 0.0;
  double violation_y = 0.0;

  if (target_sign != 0) {
    // 发球：目标发球区 x 属于 [0, 6.40]（按目标半场符号），y 属于单打边线内。
    const double signed_x = world_x * target_sign;
    inside = signed_x >= 0.0 && signed_x <= kServiceLineFromNet &&
             ay <= y_limit;
    if (inside) {
      dist_x = std::min(signed_x, kServiceLineFromNet - signed_x);
      dist_y = y_limit - ay;
    } else {
      violation_x = signed_x < 0.0 ? -signed_x
                                   : std::max(0.0, signed_x - kServiceLineFromNet);
      violation_y = std::max(0.0, ay - y_limit);
      // 距最近界线的距离只统计被越界的维度。
      const double inf = 1e18;
      d.dist_to_line_m = std::min(
          violation_x > 0.0 ? violation_x : inf,
          violation_y > 0.0 ? violation_y : inf);
    }
  } else {
    inside = ax <= kCourtHalfLength && ay <= y_limit;
    if (inside) {
      dist_x = kCourtHalfLength - ax;
      dist_y = y_limit - ay;
    } else {
      violation_x = std::max(0.0, ax - kCourtHalfLength);
      violation_y = std::max(0.0, ay - y_limit);
      const double inf = 1e18;
      d.dist_to_line_m = std::min(
          violation_x > 0.0 ? violation_x : inf,
          violation_y > 0.0 ? violation_y : inf);
    }
  }

  if (inside) d.dist_to_line_m = std::min(dist_x, dist_y);

  // 纵向（沿 X，即视线方向）误差大于横向，底线方向判定更保守。
  const bool near_baseline = inside && dist_x <= kBaselineMarginM;
  const bool near_any_line = d.dist_to_line_m <= kLineCallMarginM;

  if (inside && !near_any_line && !near_baseline) {
    d.result = BoundsResult::In;
  } else if (!inside && d.dist_to_line_m <= kLineCallMarginM) {
    d.result = BoundsResult::Uncertain;
  } else if (!inside) {
    d.result = BoundsResult::Out;
  } else {
    // 界内但贴近线：保守标记为不确定。
    d.result = BoundsResult::Uncertain;
  }
  return d;
}

}  // namespace analyzer
}  // namespace tennis
