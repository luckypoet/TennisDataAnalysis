#pragma once

#include "linalg.h"
#include "constants.h"
#include <array>
#include <vector>

namespace tennis {
namespace trajectory {

// 状态向量 [px, py, pz, vx, vy, vz]。
using State = std::array<double, 6>;

struct PhysicsParams {
  double drag_k = constants::kDragK;   // m^-1
  double magnus_k = 0.0;               // m^-1，由 C_l 计算后传入
  linalg::Vec3 gravity{0.0, 0.0, -constants::kGravity};
  bool use_magnus = false;
};

linalg::Vec3 Position(const State& s);
linalg::Vec3 Velocity(const State& s);
State MakeState(const linalg::Vec3& p, const linalg::Vec3& v);

// ds/dt = f(s)。
State Derivative(const State& s, const linalg::Vec3& omega,
                 const PhysicsParams& params);

// RK4 单步积分。
State Rk4Step(const State& s, double dt, const linalg::Vec3& omega,
              const PhysicsParams& params);

struct Sample {
  double t;
  State s;
};

// 从 initial 开始，以固定步长 dt 积分 duration 秒。
std::vector<Sample> Integrate(const State& initial,
                              const linalg::Vec3& omega, double dt,
                              double duration, const PhysicsParams& params);

struct Landing {
  bool found = false;
  double t = 0.0;
  linalg::Vec3 pos;
  linalg::Vec3 velocity;
};

// 在采样序列中找第一次 z 向下穿过球心落地高度的时刻（线性插值）。
Landing FindLanding(const std::vector<Sample>& samples);

}  // namespace trajectory
}  // namespace tennis
