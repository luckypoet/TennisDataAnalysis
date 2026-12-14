#include "tennis/geometry.h"
#include "tennis/constants.h"

#include <cmath>

namespace tennis {
namespace geometry {

std::vector<NamedPoint> CourtKeyPoints() {
  using constants::kCourtHalfLength;
  using constants::kDoublesHalfWidth;
  using constants::kNetHeightCenter;
  using constants::kNetHeightPost;
  using constants::kNetPostY;
  using constants::kServiceLineFromNet;
  using constants::kSinglesHalfWidth;

  std::vector<NamedPoint> pts;
  const double L = kCourtHalfLength;
  const double S = kSinglesHalfWidth;
  const double D = kDoublesHalfWidth;
  const double Y = kNetPostY;
  const double Q = kServiceLineFromNet;

  int id = 0;
  auto add = [&](const char* name, double x, double y, double z) {
    pts.push_back({id++, name, {x, y, z}});
  };

  // 双打角点 K0-K3。
  add("doubles_corner_LL", -L, -D, 0);
  add("doubles_corner_LR", -L, D, 0);
  add("doubles_corner_FR", L, D, 0);
  add("doubles_corner_FL", L, -D, 0);

  // 单打角点 K4-K7。
  add("singles_corner_LL", -L, -S, 0);
  add("singles_corner_LR", -L, S, 0);
  add("singles_corner_FR", L, S, 0);
  add("singles_corner_FL", L, -S, 0);

  // 发球线与单打边线交点 K8-K11。
  add("service_s_LL", -Q, -S, 0);
  add("service_s_LR", -Q, S, 0);
  add("service_s_FR", Q, S, 0);
  add("service_s_FL", Q, -S, 0);

  // 发球线与双打边线交点 K12-K15。
  add("service_d_LL", -Q, -D, 0);
  add("service_d_LR", -Q, D, 0);
  add("service_d_FR", Q, D, 0);
  add("service_d_FL", Q, -D, 0);

  // 中线与发球线交点 K16, K17。
  add("center_service_L", -Q, 0, 0);
  add("center_service_F", Q, 0, 0);

  // 网柱顶端 K18, K19。注意在双打边线外 0.914m。
  add("net_post_L", 0, -Y, kNetHeightPost);
  add("net_post_R", 0, Y, kNetHeightPost);

  // 网中心顶端 K20。
  add("net_center", 0, 0, kNetHeightCenter);

  return pts;
}

linalg::Vec3 WorldToCamera(const CameraExtrinsics& E,
                           const linalg::Vec3& p_world) {
  return E.R * (p_world - E.C);
}

Vec2 Project(const CameraIntrinsics& K, const linalg::Vec3& p_cam) {
  if (p_cam.z <= 1e-9) return {0.0, 0.0};
  const double xn = p_cam.x / p_cam.z;
  const double yn = p_cam.y / p_cam.z;
  const double r2 = xn * xn + yn * yn;
  const double radial = 1.0 + K.k1 * r2 + K.k2 * r2 * r2;
  const double dx = 2.0 * K.p1 * xn * yn + K.p2 * (r2 + 2.0 * xn * xn);
  const double dy = K.p1 * (r2 + 2.0 * yn * yn) + 2.0 * K.p2 * xn * yn;
  const double xd = xn * radial + dx;
  const double yd = yn * radial + dy;
  return {K.fx * xd + K.cx, K.fy * yd + K.cy};
}

Vec2 WorldToImage(const Calibration& calib, const linalg::Vec3& p_world) {
  return Project(calib.K, WorldToCamera(calib.E, p_world));
}

bool ImageToRay(const Calibration& calib, double u, double v,
                linalg::Vec3* origin, linalg::Vec3* direction) {
  if (!origin || !direction) return false;
  const CameraIntrinsics& K = calib.K;
  if (K.fx <= 0.0 || K.fy <= 0.0) return false;

  double xd = (u - K.cx) / K.fx;
  double yd = (v - K.cy) / K.fy;

  // 固定点迭代反解畸变（Brown-Conrady）。畸变较小时收敛良好。
  double xn = xd, yn = yd;
  for (int i = 0; i < 16; ++i) {
    const double r2 = xn * xn + yn * yn;
    const double radial = 1.0 + K.k1 * r2 + K.k2 * r2 * r2;
    if (std::abs(radial) < 1e-9) return false;
    const double dx = 2.0 * K.p1 * xn * yn + K.p2 * (r2 + 2.0 * xn * xn);
    const double dy = K.p1 * (r2 + 2.0 * yn * yn) + 2.0 * K.p2 * xn * yn;
    xn = (xd - dx) / radial;
    yn = (yd - dy) / radial;
  }

  const linalg::Vec3 dir_cam = linalg::Vec3{xn, yn, 1.0}.normalized();
  *origin = calib.E.C;
  *direction = (calib.E.R.transpose() * dir_cam).normalized();
  return true;
}

bool IntersectPlane(const linalg::Vec3& origin, const linalg::Vec3& direction,
                    double plane_z, linalg::Vec3* hit) {
  if (!hit) return false;
  if (std::abs(direction.z) < 1e-9) return false;
  const double t = (plane_z - origin.z) / direction.z;
  if (t <= 0.0) return false;
  *hit = origin + direction * t;
  return true;
}

}  // namespace geometry
}  // namespace tennis
