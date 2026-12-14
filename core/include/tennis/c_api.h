#ifndef TENNIS_C_API_H
#define TENNIS_C_API_H

// Swift / 鸿蒙可调用的纯 C ABI。C++ 细节（namespace、std::vector）不越过此边界。
// 所有双精度数组均为行主序；R 为世界->相机旋转矩阵的行。

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
  double fx, fy, cx, cy;
  double k1, k2, p1, p2;
  double R[9];
  double C[3];
  int y_flip;       // 1 = 相机工作在世界 Y 取负的坐标系（真实素材机位）
  double focal_px;  // CameraFromHomography 输出，供报告显示
} TNCalibration;

typedef struct {
  double t, u, v;
} TNObservation;

typedef struct {
  int converged;
  double theta[6];
  double raw_rmse_px;
  double inlier_rmse_px;
  int iterations;
  int init_index;
  int n_obs;
  int n_inliers;
  double landing_t;
  double landing_x, landing_y;
  double speed_hit_kmh;
  double speed_pre_land_kmh;
  double speed_avg_kmh;
  double confidence;
} TNFitResult;

// H 为行主序 3x3（世界 XY -> 像素 uv）。成功返回 1，并把 f/外参写入 out。
int TNCalibrateFromHomography(const double H[9], double cx, double cy,
                              int y_flip, TNCalibration* out);

// 传入 obs 数组与标定，拟合一段轨迹。成功（converged）返回 1。
int TNFitSegment(const TNCalibration* calib, const TNObservation* obs,
                 int n_obs, double calibration_quality, TNFitResult* out);

// 供 Swift 直接传 [Double] 缓冲区使用，避免 C 数组成员在 Swift 中的 tuple 转换。
// K 为 4 个数 [fx, fy, cx, cy]（畸变系数按本项目相机模型取 0）。
// obs 为连续数组，每 3 个数一组 (t, u, v)，共 n_obs 组。
int TNFitSegmentRaw(const double* K, const double* R, const double* C,
                    int y_flip, const double* obs, int n_obs,
                    double calibration_quality, TNFitResult* out);

// 最近一次失败原因，供 Swift 层记录日志。
const char* TNLastError(void);

#ifdef __cplusplus
}
#endif

#endif  // TENNIS_C_API_H
