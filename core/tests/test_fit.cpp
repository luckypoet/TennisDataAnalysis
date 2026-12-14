#include "tennis/c_api.h"
#include "tennis/fit.h"
#include "tennis/geometry.h"

#include <cmath>
#include <cstdio>
#include <vector>

#include "fit_golden.h"

namespace g = tennis::fit::golden;

namespace {

int g_failures = 0;

void Check(bool ok, const char* name) {
  if (ok) {
    std::printf("PASS: %s\n", name);
  } else {
    ++g_failures;
    std::fprintf(stderr, "FAIL: %s\n", name);
  }
}

bool Near(double a, double b, double eps) { return std::abs(a - b) <= eps; }

std::vector<tennis::fit::Observation> MakeObservations() {
  std::vector<tennis::fit::Observation> obs;
  for (int i = 0; i < g::n_obs; ++i) {
    obs.push_back({g::obs[i][0],
                   g::obs[i][1],
                   g::obs[i][2]});
  }
  return obs;
}

tennis::linalg::Mat3 GoldenH() {
  const double* h = tennis::fit::golden::H;
  return tennis::linalg::Mat3(h[0], h[1], h[2], h[3], h[4], h[5], h[6], h[7],
                              h[8]);
}

}  // namespace

int main() {
  using namespace tennis;

  // 1) 焦距与外参分解必须与 Python 参考一致。
  double f = 0.0;
  Check(fit::SolveFocal(GoldenH(), g::cx, g::cy, &f), "solve focal succeeds");
  Check(Near(f, g::focal, 1e-6), "focal matches reference");

  Calibration calib;
  Check(fit::CameraFromHomography(GoldenH(), f, g::cx, g::cy, true, &calib),
        "camera decomposition succeeds");
  bool r_ok = true;
  for (int i = 0; i < 9; ++i) {
    r_ok = r_ok && Near(calib.E.R.a[i], g::R[i], 1e-6);
  }
  Check(r_ok, "rotation matches reference");
  Check(Near(calib.E.C.x, g::C[0], 1e-4) &&
            Near(calib.E.C.y, g::C[1], 1e-4) &&
            Near(calib.E.C.z, g::C[2], 1e-4),
        "camera center matches reference");

  // 网高锚点：0.914 m 在画面中约 74 px，焦距不是自由参数。
  const auto net_top = geometry::WorldToImage(calib, {0.0, 0.0, 0.914});
  const auto net_base = geometry::WorldToImage(calib, {0.0, 0.0, 0.0});
  const double net_px = std::abs(net_top.y - net_base.y);
  Check(net_px > 60.0 && net_px < 90.0, "net height projects to ~74 px");

  // 2) 端到端拟合：与 Python 参考实现的全部输出逐项比对。
  const auto obs = MakeObservations();
  fit::FitResult result;
  Check(fit::FitTrajectory(calib, true, obs, 1.0, &result),
        "reference segment converges in C++");
  if (result.converged) {
    bool theta_ok = true;
    for (int i = 0; i < 6; ++i) {
      theta_ok = theta_ok && Near(result.theta[i], g::expected_theta[i], 1e-3);
    }
    Check(theta_ok, "fitted state matches reference");
    Check(Near(result.inlier_rmse_px, g::expected_rmse, 0.01),
          "inlier RMSE matches reference");
    Check(Near(result.landing_t, g::expected_landing_t, 1e-3),
          "landing time matches reference");
    Check(Near(result.landing_xy.x, g::expected_landing_x, 0.01) &&
              Near(result.landing_xy.y, g::expected_landing_y, 0.01),
          "landing position matches reference");
    Check(Near(result.speed_hit_kmh, g::expected_speed_hit, 0.05) &&
              Near(result.speed_pre_land_kmh, g::expected_speed_pre, 0.05) &&
              Near(result.speed_avg_kmh, g::expected_speed_avg, 0.05),
          "three speed conventions match reference");
    Check(Near(result.confidence, g::expected_confidence, 0.01),
          "confidence matches reference");
  }

  // 3) C ABI：Swift / 鸿蒙侧真正调用的入口也要跑通。
  TNCalibration c_calib{};
  Check(TNCalibrateFromHomography(g::H, g::cx, g::cy, 1, &c_calib) == 1,
        "C ABI calibration succeeds");
  Check(Near(c_calib.focal_px, g::focal, 1e-6), "C ABI focal matches");

  std::vector<TNObservation> c_obs;
  for (const auto& o : obs) c_obs.push_back({o.t, o.u, o.v});
  TNFitResult c_result{};
  Check(TNFitSegment(&c_calib, c_obs.data(), static_cast<int>(c_obs.size()),
                     1.0, &c_result) == 1,
        "C ABI fit succeeds");
  if (c_result.converged) {
    Check(Near(c_result.speed_hit_kmh, g::expected_speed_hit, 0.05),
          "C ABI speed matches reference");
    Check(Near(c_result.landing_x, g::expected_landing_x, 0.01),
          "C ABI landing matches reference");
  }

  if (g_failures > 0) {
    std::fprintf(stderr, "\n%d test(s) failed\n", g_failures);
    return 1;
  }
  std::printf("\nAll fit tests passed\n");
  return 0;
}
