#pragma once

#include "linalg.h"
#include "trajectory.h"
#include "types.h"

#include <limits>
#include <vector>

namespace tennis {
namespace fit {

// 一帧球的观测：相对击球帧的时间（秒）+ 去畸变后的像素坐标。
struct Observation {
  double t = 0.0;
  double u = 0.0;
  double v = 0.0;
};

struct FitOptions {
  int max_iterations = 40;      // LM 外循环上限
  int max_starts = 5;           // 多起点数量上限
  double huber_delta_px = 2.0;  // Huber 核阈值
  double init_step_s = 0.001;   // RK4 积分步长（1 ms）
  double inlier_gate_px = 3.0;  // 内点判定阈值
};

struct FitResult {
  bool converged = false;
  trajectory::State theta{};    // 击球瞬间状态 [px,py,pz,vx,vy,vz]
  double raw_rmse_px = std::numeric_limits<double>::infinity();
  double inlier_rmse_px = std::numeric_limits<double>::infinity();
  int iterations = 0;
  int init_index = -1;
  int n_obs = 0;
  int n_inliers = 0;
  double landing_t = 0.0;
  Vec2 landing_xy;
  double speed_hit_kmh = 0.0;
  double speed_pre_land_kmh = 0.0;
  double speed_avg_kmh = 0.0;
  double confidence = 0.0;
};

// 从地面单应 H（世界 XY -> 像素 uv）解焦距。
// 方形像素、主点已知、零畸假设；使用数值稳定的等范数约束。
// 返回 false 表示 H 病态或解出的 f² <= 0。
bool SolveFocal(const linalg::Mat3& H, double cx, double cy, double* f);

// 从单应分解相机外参。flip_y=true 对应真实素材机位：
// 相机存在于世界 Y 取负的坐标系中，投影/反投影时需透明翻转回来。
bool CameraFromHomography(const linalg::Mat3& H, double f, double cx, double cy,
                          bool flip_y, Calibration* out);

// 单段轨迹拟合：多起点初始化 -> RK4 + Huber LM -> 落点与三口径球速。
bool FitTrajectory(const Calibration& calib, bool flip_y,
                   const std::vector<Observation>& obs,
                   double calibration_quality, const FitOptions& options,
                   FitResult* out);

inline bool FitTrajectory(const Calibration& calib, bool flip_y,
                          const std::vector<Observation>& obs,
                          double calibration_quality, FitResult* out) {
  return FitTrajectory(calib, flip_y, obs, calibration_quality, FitOptions{},
                       out);
}

}  // namespace fit
}  // namespace tennis
