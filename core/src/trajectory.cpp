#include "tennis/trajectory.h"
#include <cmath>

namespace tennis {
namespace trajectory {

linalg::Vec3 Position(const State& s) { return {s[0], s[1], s[2]}; }
linalg::Vec3 Velocity(const State& s) { return {s[3], s[4], s[5]}; }

State MakeState(const linalg::Vec3& p, const linalg::Vec3& v) {
  return {p.x, p.y, p.z, v.x, v.y, v.z};
}

State Derivative(const State& s, const linalg::Vec3& omega,
                 const PhysicsParams& params) {
  const linalg::Vec3 v = Velocity(s);
  const double speed = v.norm();
  linalg::Vec3 acc = params.gravity - params.drag_k * speed * v;
  if (params.use_magnus) {
    acc = acc + params.magnus_k * omega.cross(v);
  }
  return {s[3], s[4], s[5], acc.x, acc.y, acc.z};
}

State Rk4Step(const State& s, double dt, const linalg::Vec3& omega,
              const PhysicsParams& params) {
  const State k1 = Derivative(s, omega, params);

  State s2;
  for (std::size_t i = 0; i < 6; ++i) s2[i] = s[i] + 0.5 * dt * k1[i];
  const State k2 = Derivative(s2, omega, params);

  State s3;
  for (std::size_t i = 0; i < 6; ++i) s3[i] = s[i] + 0.5 * dt * k2[i];
  const State k3 = Derivative(s3, omega, params);

  State s4;
  for (std::size_t i = 0; i < 6; ++i) s4[i] = s[i] + dt * k3[i];
  const State k4 = Derivative(s4, omega, params);

  State out;
  for (std::size_t i = 0; i < 6; ++i) {
    out[i] = s[i] + (dt / 6.0) * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i]);
  }
  return out;
}

std::vector<Sample> Integrate(const State& initial,
                              const linalg::Vec3& omega, double dt,
                              double duration, const PhysicsParams& params) {
  std::vector<Sample> out;
  if (dt <= 0.0 || duration <= 0.0) return out;
  const std::size_t n = static_cast<std::size_t>(std::ceil(duration / dt));
  out.reserve(n + 1);
  State s = initial;
  out.push_back({0.0, s});
  for (std::size_t i = 1; i <= n; ++i) {
    s = Rk4Step(s, dt, omega, params);
    out.push_back({static_cast<double>(i) * dt, s});
  }
  return out;
}

Landing FindLanding(const std::vector<Sample>& samples) {
  Landing result;
  const double z_land = constants::kLandingBallHeight;
  for (std::size_t i = 1; i < samples.size(); ++i) {
    const double z0 = samples[i - 1].s[2];
    const double z1 = samples[i].s[2];
    if (z0 > z_land && z1 <= z_land) {
      const double denom = z0 - z1;
      const double alpha = denom > 1e-12 ? (z0 - z_land) / denom : 0.0;
      const double t = samples[i - 1].t +
                       alpha * (samples[i].t - samples[i - 1].t);
      const State lo = samples[i - 1].s;
      const State hi = samples[i].s;
      State at;
      for (std::size_t k = 0; k < 6; ++k) {
        at[k] = lo[k] + alpha * (hi[k] - lo[k]);
      }
      result.found = true;
      result.t = t;
      result.pos = Position(at);
      result.velocity = Velocity(at);
      return result;
    }
  }
  return result;
}

}  // namespace trajectory
}  // namespace tennis
