#include "tennis/analyzer.h"
#include "tennis/constants.h"
#include "tennis/geometry.h"
#include "tennis/trajectory.h"

#include <cmath>
#include <cstdio>
#include <string>

namespace {

int g_failures = 0;

void Check(bool ok, const std::string& name) {
  if (!ok) {
    ++g_failures;
    std::fprintf(stderr, "FAIL: %s\n", name.c_str());
  } else {
    std::printf("PASS: %s\n", name.c_str());
  }
}

bool Near(double a, double b, double eps) { return std::abs(a - b) <= eps; }

void TestConstants() {
  using namespace tennis::constants;
  Check(Near(kDragK, 0.0203, 0.0002), "drag coefficient magnitude");
  Check(Near(kCourtHalfLength, 11.885, 1e-9), "court half length");
  Check(Near(kSinglesHalfWidth, 4.115, 1e-9), "singles half width");
  Check(Near(kDoublesHalfWidth, 5.485, 1e-9), "doubles half width");
  Check(Near(kNetPostY, 6.399, 1e-3), "net post is outside doubles line");
  Check(Near(kmhFromMs(50.0), 180.0, 1e-9), "km/h conversion");
}

void TestKeyPoints() {
  const auto pts = tennis::geometry::CourtKeyPoints();
  Check(pts.size() == 21, "21 court key points");
  Check(pts[18].name == "net_post_L", "K18 is left net post");
  Check(Near(pts[18].world.z, 1.07, 1e-9), "net post height");
  Check(Near(pts[20].world.z, 0.914, 1e-9), "net center height");
}

void TestProjectionRoundTrip() {
  tennis::Calibration calib;
  calib.K.fx = 1000.0;
  calib.K.fy = 1000.0;
  calib.K.cx = 960.0;
  calib.K.cy = 540.0;
  calib.E.C = {0.0, 0.0, -5.0};
  calib.E.R = tennis::linalg::Mat3::Identity();

  const tennis::linalg::Vec3 world{1.0, 2.0, 0.0};
  const auto px = tennis::geometry::WorldToImage(calib, world);
  Check(Near(px.x, 1160.0, 1e-6), "projection u");
  Check(Near(px.y, 940.0, 1e-6), "projection v");

  tennis::linalg::Vec3 origin, dir, hit;
  const bool ok = tennis::geometry::ImageToRay(calib, px.x, px.y, &origin, &dir);
  Check(ok, "unproject ray valid");
  if (ok) {
    const bool hit_ok = tennis::geometry::IntersectPlane(origin, dir, 0.0, &hit);
    Check(hit_ok, "ray intersects plane");
    if (hit_ok) {
      Check(Near(hit.x, 1.0, 1e-6) && Near(hit.y, 2.0, 1e-6),
            "world -> image -> world round trip");
    }
  }
}

void TestWithDistortion() {
  tennis::Calibration calib;
  calib.K.fx = 1200.0;
  calib.K.fy = 1200.0;
  calib.K.cx = 960.0;
  calib.K.cy = 540.0;
  calib.K.k1 = -0.15;
  calib.K.k2 = 0.02;
  calib.E.C = {0.0, 0.0, -5.0};
  calib.E.R = tennis::linalg::Mat3::Identity();

  const tennis::linalg::Vec3 world{1.5, 1.0, 0.0};
  const auto px = tennis::geometry::WorldToImage(calib, world);
  tennis::linalg::Vec3 origin, dir, hit;
  if (tennis::geometry::ImageToRay(calib, px.x, px.y, &origin, &dir) &&
      tennis::geometry::IntersectPlane(origin, dir, 0.0, &hit)) {
    Check(Near(hit.x, 1.5, 1e-4) && Near(hit.y, 1.0, 1e-4),
          "distorted projection round trip");
  } else {
    Check(false, "distorted projection round trip");
  }
}

void TestPhysicsDerivative() {
  tennis::trajectory::PhysicsParams p;
  const auto s = tennis::trajectory::MakeState(
      {0, 0, 1.0}, {0, 0, 50.0});
  const auto d = tennis::trajectory::Derivative(s, {}, p);
  const double expected = -tennis::constants::kGravity -
                          tennis::constants::kDragK * 50.0 * 50.0;
  Check(Near(d[5], expected, 1e-6), "drag magnitude at 180 km/h");
  Check(expected < -55.0 && expected > -65.0,
        "total deceleration ~6g incl. gravity");
}

void TestRk4Analytic() {
  tennis::trajectory::PhysicsParams p;
  p.drag_k = 0.0;  // 关闭阻力，与解析解对照
  const double h0 = 1.5;
  const auto s = tennis::trajectory::MakeState({0, 0, h0}, {0, 0, 0});
  const auto samples = tennis::trajectory::Integrate(
      s, {}, 0.001, 0.6, p);
  const auto landing = tennis::trajectory::FindLanding(samples);
  const double expected_t = std::sqrt(
      2.0 * (h0 - tennis::constants::kBallRadius) /
      tennis::constants::kGravity);
  Check(landing.found, "landing found");
  if (landing.found) {
    Check(Near(landing.t, expected_t, 0.002), "RK4 vs analytic landing time");
    Check(Near(landing.pos.z, tennis::constants::kBallRadius, 1e-4),
          "landing at ball center height");
  }
}

void TestSpeeds() {
  tennis::trajectory::PhysicsParams p;
  p.drag_k = 0.0;
  // 向下 30 m/s，确保 0.2 s 内确实落地；向上抛的旧测试永远找不到落点。
  const auto s = tennis::trajectory::MakeState(
      {0, 0, 1.0}, {0, 0, -30.0});
  const auto samples = tennis::trajectory::Integrate(s, {}, 0.001, 0.2, p);
  const auto landing = tennis::trajectory::FindLanding(samples);
  const auto speeds = tennis::analyzer::ComputeSpeeds(samples, landing);
  Check(Near(speeds.hit_kmh, 108.0, 0.1), "hit speed 30 m/s -> 108 km/h");
  Check(speeds.pre_land_kmh > speeds.hit_kmh,
        "drag-free downward shot accelerates under gravity");
  Check(speeds.avg_kmh > 0.0, "average speed is populated");
}

void TestBounds() {
  using tennis::BoundsResult;
  Check(tennis::analyzer::ClassifyBounds(3.0, 0.0, true, +1).result ==
            BoundsResult::In,
        "serve inside service box");
  Check(tennis::analyzer::ClassifyBounds(7.0, 0.0, true, +1).result ==
            BoundsResult::Out,
        "serve long is out");
  Check(tennis::analyzer::ClassifyBounds(10.0, 3.0, true, 0).result ==
            BoundsResult::In,
        "singles groundstroke inside");
  Check(tennis::analyzer::ClassifyBounds(11.85, 3.0, true, 0).result ==
            BoundsResult::Uncertain,
        "near baseline is uncertain");
  Check(tennis::analyzer::ClassifyBounds(10.0, 5.0, true, 0).result ==
            BoundsResult::Out,
        "outside singles sideline is out");
}

}  // namespace

int main() {
  TestConstants();
  TestKeyPoints();
  TestProjectionRoundTrip();
  TestWithDistortion();
  TestPhysicsDerivative();
  TestRk4Analytic();
  TestSpeeds();
  TestBounds();
  if (g_failures > 0) {
    std::fprintf(stderr, "\n%d test(s) failed\n", g_failures);
    return 1;
  }
  std::printf("\nAll tests passed\n");
  return 0;
}
