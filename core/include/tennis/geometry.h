#pragma once

#include "types.h"
#include <string>
#include <vector>

namespace tennis {
namespace geometry {

struct NamedPoint {
  int id;
  std::string name;
  linalg::Vec3 world;
};

// 球场关键点世界坐标表（开发文档 §3.2）。
// 原点为球网中点在地面的投影；X 沿球场长度，Y 沿宽度，Z 向上。
std::vector<NamedPoint> CourtKeyPoints();

// 世界 -> 相机坐标系。
linalg::Vec3 WorldToCamera(const CameraExtrinsics& E, const linalg::Vec3& p_world);

// 相机坐标系 -> 像素（含径向/切向畸变）。p_cam.z 必须 > 0。
Vec2 Project(const CameraIntrinsics& K, const linalg::Vec3& p_cam);

// 世界 -> 像素，便捷函数。
Vec2 WorldToImage(const Calibration& calib, const linalg::Vec3& p_world);

// 像素 -> 世界方向射线（单位向量）。返回 false 表示射线无效。
bool ImageToRay(const Calibration& calib, double u, double v,
                linalg::Vec3* origin, linalg::Vec3* direction);

// 射线与指定高度水平面求交。返回 false 表示平行或交点在相机背后。
bool IntersectPlane(const linalg::Vec3& origin, const linalg::Vec3& direction,
                    double plane_z, linalg::Vec3* hit);

}  // namespace geometry
}  // namespace tennis
