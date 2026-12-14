#pragma once

#include "linalg.h"
#include <string>
#include <vector>

namespace tennis {

struct Vec2 {
  double x = 0.0, y = 0.0;
};

struct CameraIntrinsics {
  double fx = 0.0, fy = 0.0, cx = 0.0, cy = 0.0;
  double k1 = 0.0, k2 = 0.0, p1 = 0.0, p2 = 0.0;
  int width = 0, height = 0;
};

struct CameraExtrinsics {
  linalg::Mat3 R;   // 世界 -> 相机
  linalg::Vec3 C;   // 相机光心（世界坐标）
};

struct Calibration {
  CameraIntrinsics K;
  CameraExtrinsics E;
  double reproj_rmse_px = 0.0;
  double quality = 0.0;
  bool manual_adjusted = false;
};

struct Detection {
  double u = 0.0;      // 去畸变后的像素坐标
  double v = 0.0;
  double t = 0.0;      // 视频 PTS（秒）
  double score = 0.0;
};

struct Trajectory3D {
  std::vector<linalg::Vec3> pos;
  std::vector<double> t;
  linalg::Vec3 v0;
  linalg::Vec3 omega;
};

enum class ShotType { Serve, Forehand, Backhand, Unknown };
enum class BoundsResult { In, Out, Uncertain };
enum class ConfidenceLevel { High, Medium, Low };

struct Shot {
  int id = 0;
  int rally_id = 0;
  int index_in_rally = 0;
  ShotType type = ShotType::Unknown;
  double t_hit = 0.0;
  double t_land = 0.0;
  linalg::Vec3 hit_pos;
  Vec2 land_pos;
  double speed_hit_kmh = 0.0;
  double speed_pre_land_kmh = 0.0;
  double speed_avg_kmh = 0.0;
  BoundsResult bounds = BoundsResult::Uncertain;
  double dist_to_line_m = 0.0;
  double confidence = 0.0;
  ConfidenceLevel confidence_level = ConfidenceLevel::Low;
  double reproj_rmse_px = 0.0;
  int n_obs = 0;
};

struct Rally {
  int id = 0;
  double start_s = 0.0;
  double end_s = 0.0;
  std::vector<int> shots;
};

struct ParseResult {
  int schema_version = 1;
  std::string video_asset_id;
  double duration_s = 0.0;
  double fps = 0.0;
  Calibration calibration;
  std::vector<Rally> rallies;
  std::vector<Shot> shots;
};

}  // namespace tennis
