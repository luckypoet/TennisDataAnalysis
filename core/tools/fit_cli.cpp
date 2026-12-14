// 拟合管线命令行入口：读取地面单应与逐帧球观测，输出三口径球速/落点。
// 用法: fit_cli observations.txt homography.txt [focal] [cx] [cy] [yflip]
//   observations.txt: 每行 "t_seconds u_px v_px"
//   homography.txt  : 9 个行主序数字（世界 XY -> 像素 uv）
#include "tennis/c_api.h"
#include "tennis/fit.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>

namespace {

bool LoadHomography(const std::string& path, double* h) {
  std::ifstream in(path);
  if (!in) return false;
  for (int i = 0; i < 9; ++i) {
    if (!(in >> h[i])) return false;
  }
  return true;
}

bool LoadObservations(const std::string& path,
                      std::vector<TNObservation>* obs) {
  std::ifstream in(path);
  if (!in) return false;
  TNObservation o{};
  while (in >> o.t >> o.u >> o.v) obs->push_back(o);
  return !obs->empty();
}

}  // namespace

int main(int argc, char** argv) {
  if (argc < 3) {
    std::fprintf(stderr,
                 "usage: fit_cli observations.txt homography.txt "
                 "[focal] [cx] [cy] [yflip]\n");
    return 2;
  }
  double H[9]{};
  if (!LoadHomography(argv[2], H)) {
    std::fprintf(stderr, "failed to read homography: %s\n", argv[2]);
    return 2;
  }
  const double focal_override = argc > 3 ? std::atof(argv[3]) : 0.0;
  const double cx = argc > 4 ? std::atof(argv[4]) : 960.0;
  const double cy = argc > 5 ? std::atof(argv[5]) : 540.0;
  const int yflip = argc > 6 ? std::atoi(argv[6]) : 1;

  TNCalibration calib{};
  if (TNCalibrateFromHomography(H, cx, cy, yflip, &calib) != 1) {
    std::fprintf(stderr, "calibration failed: %s\n", TNLastError());
    return 1;
  }
  if (focal_override > 0.0) {
    // 允许用网高锚点确认过的焦距覆盖自动解（例如 f=1572）。
    calib.focal_px = focal_override;
    calib.fx = calib.fy = calib.focal_px;
    tennis::linalg::Mat3 m(H[0], H[1], H[2], H[3], H[4], H[5], H[6], H[7],
                           H[8]);
    tennis::Calibration c;
    if (!tennis::fit::CameraFromHomography(m, calib.focal_px, cx, cy,
                                           yflip != 0, &c)) {
      std::fprintf(stderr, "camera rebuild with given focal failed\n");
      return 1;
    }
    for (int i = 0; i < 9; ++i) calib.R[i] = c.E.R.a[i];
    calib.C[0] = c.E.C.x;
    calib.C[1] = c.E.C.y;
    calib.C[2] = c.E.C.z;
  }

  std::vector<TNObservation> obs;
  if (!LoadObservations(argv[1], &obs)) {
    std::fprintf(stderr, "failed to read observations: %s\n", argv[1]);
    return 2;
  }

  TNFitResult result{};
  if (TNFitSegment(&calib, obs.data(), static_cast<int>(obs.size()), 1.0,
                   &result) != 1) {
    std::fprintf(stderr, "fit failed: %s\n", TNLastError());
    return 1;
  }
  std::printf("focal_px=%.3f\n", calib.focal_px);
  std::printf("converged=%d rmse_px=%.3f inliers=%d/%d iterations=%d\n",
              result.converged, result.inlier_rmse_px, result.n_inliers,
              result.n_obs, result.iterations);
  std::printf("speed_hit_kmh=%.2f\n", result.speed_hit_kmh);
  std::printf("speed_pre_land_kmh=%.2f\n", result.speed_pre_land_kmh);
  std::printf("speed_avg_kmh=%.2f\n", result.speed_avg_kmh);
  std::printf("landing=%.4f %.4f t=%.4f\n", result.landing_x, result.landing_y,
              result.landing_t);
  std::printf("confidence=%.3f\n", result.confidence);
  return 0;
}
