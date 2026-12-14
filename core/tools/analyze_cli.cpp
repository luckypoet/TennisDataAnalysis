#include "tennis/analyzer.h"
#include "tennis/trajectory.h"
#include <cstdio>
#include <cstdlib>

int main(int argc, char** argv) {
  if (argc < 7) {
    std::fprintf(stderr,
                 "usage: analyze_cli px py pz vx vy vz [dt] [duration]\n");
    return 2;
  }
  const double p[3] = {std::atof(argv[1]), std::atof(argv[2]),
                       std::atof(argv[3])};
  const double v[3] = {std::atof(argv[4]), std::atof(argv[5]),
                       std::atof(argv[6])};
  const double dt = argc > 7 ? std::atof(argv[7]) : 0.001;
  const double duration = argc > 8 ? std::atof(argv[8]) : 3.0;

  tennis::trajectory::PhysicsParams params;
  const auto state = tennis::trajectory::MakeState(
      {p[0], p[1], p[2]}, {v[0], v[1], v[2]});
  const auto samples = tennis::trajectory::Integrate(
      state, {}, dt, duration, params);
  const auto landing = tennis::trajectory::FindLanding(samples);
  if (!landing.found) {
    std::fprintf(stderr, "no landing found\n");
    return 1;
  }

  const auto speeds = tennis::analyzer::ComputeSpeeds(samples, landing);
  const auto bounds = tennis::analyzer::ClassifyBounds(
      landing.pos.x, landing.pos.y, true, 0);

  std::printf("landing_t=%.4f\n", landing.t);
  std::printf("landing=%.4f %.4f %.4f\n", landing.pos.x, landing.pos.y,
              landing.pos.z);
  std::printf("speed_hit=%.2f speed_pre_land=%.2f speed_avg=%.2f km/h\n",
              speeds.hit_kmh, speeds.pre_land_kmh, speeds.avg_kmh);
  std::printf("bounds=%d dist_to_line=%.4f\n",
              static_cast<int>(bounds.result), bounds.dist_to_line_m);
  return 0;
}
