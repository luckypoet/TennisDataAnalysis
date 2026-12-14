#pragma once

#include <cmath>

namespace tennis {
namespace constants {

// 不依赖 M_PI（C++17 <cmath> 不保证定义），保证跨平台编译。
constexpr double kPi = 3.14159265358979323846;

// 物理常量（SI 单位）。集中定义，禁止在其它文件散落数值。
constexpr double kGravity = 9.80665;          // m/s^2
constexpr double kAirDensity = 1.21;          // kg/m^3, 20 degC
constexpr double kBallMass = 0.0577;          // kg
constexpr double kBallRadius = 0.0335;        // m
constexpr double kBallArea = kPi * kBallRadius * kBallRadius;  // ~3.526e-3 m^2
constexpr double kDragCoefficient = 0.55;     //  tennis ball, 0.50-0.60
// k_d = rho * Cd * A / (2m) ~= 0.0203 1/m
constexpr double kDragK =
    kAirDensity * kDragCoefficient * kBallArea / (2.0 * kBallMass);

// 球场尺寸（ITF）。单位：米。
constexpr double kCourtLength = 23.77;
constexpr double kCourtHalfLength = kCourtLength / 2.0;   // 11.885
constexpr double kSinglesWidth = 8.23;
constexpr double kSinglesHalfWidth = kSinglesWidth / 2.0; // 4.115
constexpr double kDoublesWidth = 10.97;
constexpr double kDoublesHalfWidth = kDoublesWidth / 2.0; // 5.485
constexpr double kServiceLineFromNet = 6.40;
constexpr double kNetHeightCenter = 0.914;
constexpr double kNetHeightPost = 1.07;
constexpr double kPostOutsideDoubles = 0.914;
// 网柱在双打边线外 0.914 m，不在边线上。
constexpr double kNetPostY = kDoublesHalfWidth + kPostOutsideDoubles;  // 6.399

// 判定阈值。
constexpr double kLineCallMarginM = 0.05;       // 距线 5cm 内 -> Uncertain
constexpr double kBaselineMarginM = 0.15;       // 底线方向更保守
constexpr double kLandingBallHeight = kBallRadius;  // 落点求解用球心高度

inline constexpr double kmhFromMs(double ms) { return ms * 3.6; }
inline constexpr double msFromKmh(double kmh) { return kmh / 3.6; }

}  // namespace constants
}  // namespace tennis
