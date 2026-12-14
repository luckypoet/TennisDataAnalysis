#include "tennis/fit.h"
#include "tennis/c_api.h"
#include "tennis/constants.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <map>
#include <string>
#include <utility>

namespace tennis {
namespace fit {
namespace {

constexpr double kFailPixel = 1e4;
constexpr double kBallR = constants::kBallRadius;
constexpr double kStep = 0.001;
constexpr double kGravity = constants::kGravity;
constexpr double kDragK = constants::kDragK;

using State = trajectory::State;
using Residual = std::array<double, 2>;

linalg::Vec3 Position(const State& s) { return {s[0], s[1], s[2]}; }
linalg::Vec3 Velocity(const State& s) { return {s[3], s[4], s[5]}; }
State LerpState(const State& a, const State& b, double alpha) {
  State out{};
  for (std::size_t i = 0; i < 6; ++i) out[i] = a[i] + alpha * (b[i] - a[i]);
  return out;
}

// 与 ref_fitter.py 完全一致的相机包装：真实素材机位下世界 Y 需翻转。
struct FitCamera {
  const Calibration& calib;
  bool flip_y;

  linalg::Vec3 ToCameraFrame(const linalg::Vec3& p) const {
    return flip_y ? linalg::Vec3{p.x, -p.y, p.z} : p;
  }

  Vec2 Project(const linalg::Vec3& p) const {
    const linalg::Vec3 pc = calib.E.R * (ToCameraFrame(p) - calib.E.C);
    if (pc.z <= 1e-6) return {kFailPixel, kFailPixel};
    const double xn = pc.x / pc.z;
    const double yn = pc.y / pc.z;
    const double r2 = xn * xn + yn * yn;
    const double radial = 1.0 + calib.K.k1 * r2 + calib.K.k2 * r2 * r2;
    const double dx = 2.0 * calib.K.p1 * xn * yn +
                      calib.K.p2 * (r2 + 2.0 * xn * xn);
    const double dy = calib.K.p1 * (r2 + 2.0 * yn * yn) +
                      2.0 * calib.K.p2 * xn * yn;
    return {calib.K.fx * (xn * radial + dx) + calib.K.cx,
            calib.K.fy * (yn * radial + dy) + calib.K.cy};
  }

  bool BackprojectRay(double u, double v, linalg::Vec3* origin,
                      linalg::Vec3* direction) const {
    if (!origin || !direction || calib.K.fx <= 0.0 || calib.K.fy <= 0.0) {
      return false;
    }
    double xn = (u - calib.K.cx) / calib.K.fx;
    double yn = (v - calib.K.cy) / calib.K.fy;
    for (int i = 0; i < 12; ++i) {
      const double r2 = xn * xn + yn * yn;
      const double radial = 1.0 + calib.K.k1 * r2 + calib.K.k2 * r2 * r2;
      if (std::abs(radial) < 1e-9) return false;
      const double dx = 2.0 * calib.K.p1 * xn * yn +
                        calib.K.p2 * (r2 + 2.0 * xn * xn);
      const double dy = calib.K.p1 * (r2 + 2.0 * yn * yn) +
                        2.0 * calib.K.p2 * xn * yn;
      const double nx = (xn - dx) / radial;
      const double yn2 = (yn - dy) / radial;
      if (std::abs(nx - xn) < 1e-12 && std::abs(yn2 - yn) < 1e-12) {
        xn = nx;
        yn = yn2;
        break;
      }
      xn = nx;
      yn = yn2;
    }
    const linalg::Vec3 dcam{xn, yn, 1.0};
    linalg::Vec3 dworld = calib.E.R.transpose() * dcam;
    linalg::Vec3 o = calib.E.C;
    if (flip_y) {
      o.y = -o.y;
      dworld.y = -dworld.y;
    }
    *origin = o;
    *direction = dworld.normalized();
    return true;
  }
};

State Derivative(const State& s) {
  const linalg::Vec3 v = Velocity(s);
  const double speed = v.norm();
  const double k = kDragK * speed;
  return {s[3], s[4], s[5], -k * v.x, -k * v.y, -k * v.z - kGravity};
}

State Rk4Step(const State& s, double dt) {
  const State k1 = Derivative(s);
  State s2{};
  for (std::size_t i = 0; i < 6; ++i) s2[i] = s[i] + 0.5 * dt * k1[i];
  const State k2 = Derivative(s2);
  State s3{};
  for (std::size_t i = 0; i < 6; ++i) s3[i] = s[i] + 0.5 * dt * k2[i];
  const State k3 = Derivative(s3);
  State s4{};
  for (std::size_t i = 0; i < 6; ++i) s4[i] = s[i] + dt * k3[i];
  const State k4 = Derivative(s4);
  State out{};
  for (std::size_t i = 0; i < 6; ++i) {
    out[i] = s[i] + (dt / 6.0) * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i]);
  }
  return out;
}

// 精确积分到每个观测时刻（子步长均分），避免固定 1ms 网格让预测像素
// 变成参数的阶梯函数、破坏数值雅可比。
std::vector<Vec2> PredictPixels(const FitCamera& cam, const State& theta,
                                const std::vector<double>& times) {
  State s = theta;
  std::vector<Vec2> out;
  out.reserve(times.size());
  double prev_t = 0.0;
  for (const double t : times) {
    const double dt = t - prev_t;
    if (dt > 0.0) {
      const int n = std::max(1, static_cast<int>(std::ceil(dt / kStep)));
      const double sub = dt / n;
      for (int i = 0; i < n; ++i) s = Rk4Step(s, sub);
    }
    prev_t = t;
    out.push_back(cam.Project(Position(s)));
  }
  return out;
}

std::vector<Residual> Reprojection(const FitCamera& cam, const State& theta,
                                   const std::vector<Observation>& obs) {
  std::vector<double> times;
  times.reserve(obs.size());
  for (const auto& o : obs) times.push_back(o.t);
  const auto preds = PredictPixels(cam, theta, times);
  std::vector<Residual> res;
  res.reserve(obs.size());
  for (std::size_t i = 0; i < obs.size(); ++i) {
    res.push_back({preds[i].x - obs[i].u, preds[i].y - obs[i].v});
  }
  return res;
}

double Rmse(const std::vector<Residual>& res) {
  if (res.empty()) return std::numeric_limits<double>::infinity();
  double sum = 0.0;
  for (const auto& r : res) sum += r[0] * r[0] + r[1] * r[1];
  return std::sqrt(sum / res.size());
}

double RobustCost(const std::vector<Residual>& res, double delta) {
  double total = 0.0;
  for (const auto& r : res) {
    const double n = std::hypot(r[0], r[1]);
    total += (n <= delta) ? n * n : delta * (2.0 * n - delta);
  }
  return total;
}

bool IntersectPlane(const linalg::Vec3& o, const linalg::Vec3& d, double z,
                    linalg::Vec3* hit) {
  if (!hit || std::abs(d.z) < 1e-9) return false;
  const double t = (z - o.z) / d.z;
  if (t <= 0.0) return false;
  *hit = o + d * t;
  return true;
}

State FromParams(const linalg::Vec3& p, const linalg::Vec3& v) {
  return {p.x, p.y, p.z, v.x, v.y, v.z};
}

// 多起点：首末射线 × {1.0,2.8,1.5}m 击球高度 × {r,0.35,0.8}m 末点高度。
std::vector<State> Initialize(const FitCamera& cam,
                              const std::vector<Observation>& obs,
                              int max_starts) {
  std::vector<State> candidates;
  if (obs.size() < 3) return candidates;
  const auto& first = obs.front();
  const auto& last = obs.back();
  linalg::Vec3 o0, d0, o1, d1;
  if (!cam.BackprojectRay(first.u, first.v, &o0, &d0) ||
      !cam.BackprojectRay(last.u, last.v, &o1, &d1)) {
    return candidates;
  }
  const double dt = std::max(last.t - first.t, 1e-3);
  const double heights_start[] = {1.0, 2.8, 1.5};
  const double heights_end[] = {kBallR, 0.35, 0.8};
  for (const double hs : heights_start) {
    for (const double he : heights_end) {
      linalg::Vec3 p0, p1;
      if (!IntersectPlane(o0, d0, hs, &p0) ||
          !IntersectPlane(o1, d1, he, &p1)) {
        continue;
      }
      const linalg::Vec3 vel = (p1 - p0) / dt;
      const double speed = vel.norm();
      if (speed < 5.0 || speed > 70.0) continue;
      candidates.push_back(FromParams(p0, vel));
    }
  }
  std::map<std::string, State> unique;
  for (const State& c : candidates) {
    char key[128];
    std::snprintf(key, sizeof(key), "%.3f_%.3f_%.3f_%.3f_%.3f_%.3f",
                  c[0], c[1], c[2], c[3], c[4], c[5]);
    unique.emplace(key, c);
  }
  std::vector<std::pair<double, State>> ranked;
  for (const auto& kv : unique) {
    ranked.emplace_back(Rmse(Reprojection(cam, kv.second, obs)), kv.second);
  }
  std::sort(ranked.begin(), ranked.end(),
            [](const auto& a, const auto& b) { return a.first < b.first; });
  std::vector<State> out;
  for (int i = 0; i < max_starts && i < static_cast<int>(ranked.size()); ++i) {
    out.push_back(ranked[i].second);
  }
  return out;
}

struct LmOutcome {
  State theta{};
  double rmse = std::numeric_limits<double>::infinity();
  int iterations = 0;
};

LmOutcome FitLm(const FitCamera& cam, const std::vector<Observation>& obs,
                const State& theta0, const FitOptions& opts) {
  std::vector<double> times;
  times.reserve(obs.size());
  for (const auto& o : obs) times.push_back(o.t);

  LmOutcome out;
  out.theta = theta0;
  State theta = theta0;
  double current = RobustCost(Reprojection(cam, theta, obs), opts.huber_delta_px);
  out.rmse = Rmse(Reprojection(cam, theta, obs));
  double lambda = 1e-3;
  const double eps = 1e-4;

  for (int it = 0; it < opts.max_iterations; ++it) {
    const auto res = Reprojection(cam, theta, obs);
    std::vector<double> weights(res.size());
    for (std::size_t i = 0; i < res.size(); ++i) {
      const double n = std::hypot(res[i][0], res[i][1]);
      weights[i] = (n <= opts.huber_delta_px) ? 1.0
                                              : opts.huber_delta_px / n;
    }

    // 每个参数一次扰动积分，得到全部观测的预测（不是每个观测重新积分）。
    std::vector<std::vector<Vec2>> perturbed(12);
    for (int k = 0; k < 6; ++k) {
      State tp = theta;
      tp[k] += eps;
      perturbed[2 * k] = PredictPixels(cam, tp, times);
      State tm = theta;
      tm[k] -= eps;
      perturbed[2 * k + 1] = PredictPixels(cam, tm, times);
    }

    std::vector<std::vector<double>> H(6, std::vector<double>(6, 0.0));
    std::vector<double> g(6, 0.0);
    for (std::size_t i = 0; i < obs.size(); ++i) {
      double j[2][6]{};
      for (int k = 0; k < 6; ++k) {
        const auto& up = perturbed[2 * k][i];
        const auto& um = perturbed[2 * k + 1][i];
        j[0][k] = (up.x - um.x) / (2.0 * eps);
        j[1][k] = (up.y - um.y) / (2.0 * eps);
      }
      const double w = weights[i];
      for (int r = 0; r < 6; ++r) {
        for (int c = 0; c < 6; ++c) {
          H[r][c] += w * (j[0][r] * j[0][c] + j[1][r] * j[1][c]);
        }
        g[r] += w * (j[0][r] * res[i][0] + j[1][r] * res[i][1]);
      }
    }

    bool improved = false;
    for (int inner = 0; inner < 10; ++inner) {
      std::vector<std::vector<double>> A(6, std::vector<double>(6));
      for (int r = 0; r < 6; ++r) {
        for (int c = 0; c < 6; ++c) {
          A[r][c] = H[r][c] +
                    ((r == c) ? lambda * std::max(H[r][r], 1.0) : 0.0);
        }
      }
      std::vector<double> step;
      std::vector<double> neg_g(6);
      for (int r = 0; r < 6; ++r) neg_g[r] = -g[r];
      if (!linalg::SolveLinear(A, neg_g, &step)) {
        lambda *= 10.0;
        continue;
      }
      State trial = theta;
      for (int k = 0; k < 6; ++k) trial[k] += step[k];
      const double trial_cost =
          RobustCost(Reprojection(cam, trial, obs), opts.huber_delta_px);
      if (trial_cost < current) {
        theta = trial;
        current = trial_cost;
        lambda = std::max(lambda / 3.0, 1e-10);
        improved = true;
        out.iterations = it + 1;
        break;
      }
      lambda *= 10.0;
    }
    if (!improved) break;
  }
  out.theta = theta;
  out.rmse = Rmse(Reprojection(cam, theta, obs));
  return out;
}

struct StateMetrics {
  double landing_t = 0.0;
  State landing_state{};
  double speed_hit = 0.0;
  double speed_pre = 0.0;
  double speed_avg = 0.0;
};

bool AnalyzeState(const State& theta, double frame_dt, StateMetrics* out) {
  State s = theta;
  State prev = theta;
  bool found = false;
  double arc = 0.0;
  double landing_t = 0.0;
  State landing_state{};
  for (int i = 1; i <= 5000; ++i) {
    s = Rk4Step(prev, kStep);
    arc += (Position(s) - Position(prev)).norm();
    if (!found && prev[2] > kBallR && kBallR >= s[2]) {
      const double denom = std::max(1e-12, prev[2] - s[2]);
      const double alpha = (prev[2] - kBallR) / denom;
      landing_t = (i - 1) * kStep + alpha * kStep;
      landing_state = LerpState(prev, s, alpha);
      found = true;
    }
    prev = s;
    if (found) break;
  }
  if (!found || !out) return false;

  out->landing_t = landing_t;
  out->landing_state = landing_state;
  out->speed_hit = Velocity(theta).norm() * 3.6;
  const double window = std::max(0.1, 3.0 * frame_dt);
  const int n = static_cast<int>(std::ceil(landing_t / kStep));
  State st = theta;
  std::vector<double> speeds;
  for (int i = 0; i <= n; ++i) {
    if ((n - i) * kStep <= window) speeds.push_back(Velocity(st).norm());
    st = Rk4Step(st, kStep);
  }
  double mean_speed = out->speed_hit / 3.6;
  if (!speeds.empty()) {
    double sum = 0.0;
    for (const double v : speeds) sum += v;
    mean_speed = sum / speeds.size();
  }
  out->speed_pre = mean_speed * 3.6;
  out->speed_avg = (arc / landing_t) * 3.6;
  return true;
}

}  // namespace

bool SolveFocal(const linalg::Mat3& H, double cx, double cy, double* f) {
  if (!f) return false;
  const double p = H(0, 0) - cx * H(2, 0);
  const double q = H(1, 0) - cy * H(2, 0);
  const double r = H(2, 0);
  const double s = H(0, 1) - cx * H(2, 1);
  const double t = H(1, 1) - cy * H(2, 1);
  const double u = H(2, 1);
  const double den = u * u - r * r;
  if (std::abs(den) < 1e-12) return false;
  const double f2 = (p * p + q * q - s * s - t * t) / den;
  if (f2 <= 0.0) return false;
  *f = std::sqrt(f2);
  return true;
}

bool CameraFromHomography(const linalg::Mat3& H, double f, double cx, double cy,
                          bool flip_y, Calibration* out) {
  if (!out || f <= 0.0) return false;
  linalg::Mat3 H2 = H;
  for (int r = 0; r < 3; ++r) H2(r, 1) = -H2(r, 1);
  const linalg::Mat3 Kinv(1.0 / f, 0.0, -cx / f, 0.0, 1.0 / f, -cy / f,
                          0.0, 0.0, 1.0);
  const linalg::Vec3 h1 = Kinv * linalg::Vec3{H2(0, 0), H2(1, 0), H2(2, 0)};
  const linalg::Vec3 h2 = Kinv * linalg::Vec3{H2(0, 1), H2(1, 1), H2(2, 1)};
  const linalg::Vec3 h3 = Kinv * linalg::Vec3{H2(0, 2), H2(1, 2), H2(2, 2)};
  const double norm1 = h1.norm();
  if (norm1 < 1e-12) return false;
  const linalg::Vec3 r1 = h1 / norm1;
  const linalg::Vec3 r2 = h2 - r1 * r1.dot(h2);
  if (r2.norm() < 1e-12) return false;
  const linalg::Vec3 r2n = r2.normalized();
  const linalg::Vec3 r3 = r1.cross(r2n);
  const linalg::Mat3 R(r1.x, r2n.x, r3.x, r1.y, r2n.y, r3.y, r1.z, r2n.z,
                       r3.z);
  const linalg::Vec3 C = -(R.transpose() * (h3 / norm1));
  if (C.z <= 0.0 || C.z > 50.0) return false;

  out->K.fx = out->K.fy = f;
  out->K.cx = cx;
  out->K.cy = cy;
  out->K.k1 = out->K.k2 = out->K.p1 = out->K.p2 = 0.0;
  out->E.R = R;
  out->E.C = C;
  out->manual_adjusted = false;
  return true;
}

bool FitTrajectory(const Calibration& calib, bool flip_y,
                   const std::vector<Observation>& obs,
                   double calibration_quality, const FitOptions& options,
                   FitResult* out) {
  if (!out || obs.size() < 3) return false;
  const FitCamera cam{calib, flip_y};
  const auto inits = Initialize(cam, obs, options.max_starts);
  if (inits.empty()) return false;

  LmOutcome best;
  int best_index = -1;
  for (int i = 0; i < static_cast<int>(inits.size()); ++i) {
    const LmOutcome cur = FitLm(cam, obs, inits[i], options);
    if (cur.rmse < best.rmse) {
      best = cur;
      best_index = i;
    }
    if (cur.rmse < 0.8) break;  // 已达噪声地板，剩余起点不再耗时
  }

  const auto res = Reprojection(cam, best.theta, obs);
  std::vector<double> inliers;
  for (const auto& r : res) {
    const double n = std::hypot(r[0], r[1]);
    if (n <= options.inlier_gate_px) inliers.push_back(n);
  }
  double inlier_rmse = std::numeric_limits<double>::infinity();
  if (!inliers.empty()) {
    double sum = 0.0;
    for (const double n : inliers) sum += n * n;
    inlier_rmse = std::sqrt(sum / inliers.size());
  }
  const int min_inliers = std::max(4, static_cast<int>(0.6 * obs.size()));
  const bool converged = (static_cast<int>(inliers.size()) >= min_inliers &&
                          inlier_rmse <= 2.0);
  if (!converged) return false;

  const double frame_dt = (obs.back().t - obs.front().t) /
                          std::max(1, static_cast<int>(obs.size()) - 1);
  StateMetrics metrics;
  if (!AnalyzeState(best.theta, frame_dt, &metrics)) return false;

  out->converged = true;
  out->theta = best.theta;
  out->raw_rmse_px = best.rmse;
  out->inlier_rmse_px = inlier_rmse;
  out->iterations = best.iterations;
  out->init_index = best_index;
  out->n_obs = static_cast<int>(obs.size());
  out->n_inliers = static_cast<int>(inliers.size());
  out->landing_t = metrics.landing_t;
  out->landing_xy = {metrics.landing_state[0], metrics.landing_state[1]};
  out->speed_hit_kmh = metrics.speed_hit;
  out->speed_pre_land_kmh = metrics.speed_pre;
  out->speed_avg_kmh = metrics.speed_avg;
  const double q = std::max(0.0, std::min(1.0, calibration_quality));
  out->confidence = std::max(0.0, std::min(1.0,
      0.45 * std::max(0.0, 1.0 - inlier_rmse / 2.0) +
      0.25 * std::min(1.0, obs.size() / 12.0) +
      0.30 * q));
  return true;
}

}  // namespace fit
}  // namespace tennis

// ---------------------------------------------------------------------------
// C ABI
// ---------------------------------------------------------------------------
namespace {
std::string g_last_error;
void SetError(const char* msg) { g_last_error = msg ? msg : ""; }
}  // namespace

extern "C" {

int TNCalibrateFromHomography(const double H[9], double cx, double cy,
                              int y_flip, TNCalibration* out) {
  if (!H || !out) {
    SetError("null argument");
    return 0;
  }
  tennis::linalg::Mat3 m(H[0], H[1], H[2], H[3], H[4], H[5], H[6], H[7], H[8]);
  double f = 0.0;
  if (!tennis::fit::SolveFocal(m, cx, cy, &f)) {
    SetError("focal solve failed");
    return 0;
  }
  tennis::Calibration calib;
  if (!tennis::fit::CameraFromHomography(m, f, cx, cy, y_flip != 0, &calib)) {
    SetError("homography decomposition failed");
    return 0;
  }
  out->fx = calib.K.fx;
  out->fy = calib.K.fy;
  out->cx = calib.K.cx;
  out->cy = calib.K.cy;
  out->k1 = calib.K.k1;
  out->k2 = calib.K.k2;
  out->p1 = calib.K.p1;
  out->p2 = calib.K.p2;
  for (int i = 0; i < 9; ++i) out->R[i] = calib.E.R.a[i];
  out->C[0] = calib.E.C.x;
  out->C[1] = calib.E.C.y;
  out->C[2] = calib.E.C.z;
  out->y_flip = y_flip;
  out->focal_px = f;
  SetError("");
  return 1;
}

int TNFitSegment(const TNCalibration* calib, const TNObservation* obs,
                 int n_obs, double calibration_quality, TNFitResult* out) {
  if (!calib || !obs || !out || n_obs < 3) {
    SetError("null argument or too few observations");
    return 0;
  }
  tennis::Calibration c;
  c.K.fx = calib->fx;
  c.K.fy = calib->fy;
  c.K.cx = calib->cx;
  c.K.cy = calib->cy;
  c.K.k1 = calib->k1;
  c.K.k2 = calib->k2;
  c.K.p1 = calib->p1;
  c.K.p2 = calib->p2;
  c.E.R = tennis::linalg::Mat3(calib->R[0], calib->R[1], calib->R[2],
                               calib->R[3], calib->R[4], calib->R[5],
                               calib->R[6], calib->R[7], calib->R[8]);
  c.E.C = {calib->C[0], calib->C[1], calib->C[2]};

  std::vector<tennis::fit::Observation> observations;
  observations.reserve(n_obs);
  for (int i = 0; i < n_obs; ++i) {
    observations.push_back({obs[i].t, obs[i].u, obs[i].v});
  }
  tennis::fit::FitResult result;
  if (!tennis::fit::FitTrajectory(c, calib->y_flip != 0, observations,
                                  calibration_quality, &result)) {
    SetError("trajectory fitting did not converge");
    return 0;
  }
  out->converged = result.converged ? 1 : 0;
  for (int i = 0; i < 6; ++i) out->theta[i] = result.theta[i];
  out->raw_rmse_px = result.raw_rmse_px;
  out->inlier_rmse_px = result.inlier_rmse_px;
  out->iterations = result.iterations;
  out->init_index = result.init_index;
  out->n_obs = result.n_obs;
  out->n_inliers = result.n_inliers;
  out->landing_t = result.landing_t;
  out->landing_x = result.landing_xy.x;
  out->landing_y = result.landing_xy.y;
  out->speed_hit_kmh = result.speed_hit_kmh;
  out->speed_pre_land_kmh = result.speed_pre_land_kmh;
  out->speed_avg_kmh = result.speed_avg_kmh;
  out->confidence = result.confidence;
  SetError("");
  return 1;
}

int TNFitSegmentRaw(const double* K, const double* R, const double* C,
                    int y_flip, const double* obs, int n_obs,
                    double calibration_quality, TNFitResult* out) {
  if (!K || !R || !C || !obs || n_obs < 3) {
    SetError("null argument or too few observations");
    return 0;
  }
  TNCalibration calib{};
  calib.fx = K[0];
  calib.fy = K[1];
  calib.cx = K[2];
  calib.cy = K[3];
  calib.y_flip = y_flip;
  calib.focal_px = K[0];
  for (int i = 0; i < 9; ++i) calib.R[i] = R[i];
  for (int i = 0; i < 3; ++i) calib.C[i] = C[i];

  std::vector<TNObservation> observations;
  observations.reserve(n_obs);
  for (int i = 0; i < n_obs; ++i) {
    observations.push_back(
        {obs[3 * i], obs[3 * i + 1], obs[3 * i + 2]});
  }
  return TNFitSegment(&calib, observations.data(), n_obs, calibration_quality,
                      out);
}

const char* TNLastError(void) { return g_last_error.c_str(); }

}  // extern "C"
