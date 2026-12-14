#pragma once

#include <array>
#include <cmath>
#include <vector>

namespace tennis {
namespace linalg {

struct Vec3 {
  double x = 0.0, y = 0.0, z = 0.0;
  constexpr Vec3() = default;
  constexpr Vec3(double x_, double y_, double z_) : x(x_), y(y_), z(z_) {}

  constexpr Vec3 operator+(const Vec3& o) const {
    return {x + o.x, y + o.y, z + o.z};
  }
  constexpr Vec3 operator-(const Vec3& o) const {
    return {x - o.x, y - o.y, z - o.z};
  }
  constexpr Vec3 operator-() const { return {-x, -y, -z}; }
  constexpr Vec3 operator*(double s) const { return {x * s, y * s, z * s}; }
  constexpr Vec3 operator/(double s) const { return {x / s, y / s, z / s}; }
  constexpr double dot(const Vec3& o) const {
    return x * o.x + y * o.y + z * o.z;
  }
  constexpr Vec3 cross(const Vec3& o) const {
    return {y * o.z - z * o.y, z * o.x - x * o.z, x * o.y - y * o.x};
  }
  double norm() const { return std::sqrt(dot(*this)); }
  Vec3 normalized() const {
    const double n = norm();
    return n > 1e-12 ? (*this) / n : Vec3{};
  }
};

inline constexpr Vec3 operator*(double s, const Vec3& v) { return v * s; }

// 行主序 3x3 矩阵。仅提供本项目所需的最小运算集。
struct Mat3 {
  std::array<double, 9> a{};

  constexpr Mat3() = default;
  constexpr Mat3(double m00, double m01, double m02,
                 double m10, double m11, double m12,
                 double m20, double m21, double m22) {
    a = {m00, m01, m02, m10, m11, m12, m20, m21, m22};
  }

  static constexpr Mat3 Identity() {
    return {1, 0, 0, 0, 1, 0, 0, 0, 1};
  }

  constexpr double operator()(int r, int c) const { return a[r * 3 + c]; }
  constexpr double& operator()(int r, int c) { return a[r * 3 + c]; }

  constexpr Mat3 transpose() const {
    return {a[0], a[3], a[6], a[1], a[4], a[7], a[2], a[5], a[8]};
  }

  constexpr Vec3 operator*(const Vec3& v) const {
    return {a[0] * v.x + a[1] * v.y + a[2] * v.z,
            a[3] * v.x + a[4] * v.y + a[5] * v.z,
            a[6] * v.x + a[7] * v.y + a[8] * v.z};
  }

  constexpr Mat3 operator*(const Mat3& o) const {
    Mat3 r;
    for (int i = 0; i < 3; ++i) {
      for (int j = 0; j < 3; ++j) {
        r(i, j) = a[i * 3] * o(0, j) + a[i * 3 + 1] * o(1, j) +
                  a[i * 3 + 2] * o(2, j);
      }
    }
    return r;
  }

  double determinant() const {
    return a[0] * (a[4] * a[8] - a[5] * a[7]) -
           a[1] * (a[3] * a[8] - a[5] * a[6]) +
           a[2] * (a[3] * a[7] - a[4] * a[6]);
  }

  Mat3 inverse() const {
    const double det = determinant();
    if (std::abs(det) < 1e-15) return Identity();
    const double inv = 1.0 / det;
    return Mat3(
        (a[4] * a[8] - a[5] * a[7]) * inv,
        (a[2] * a[7] - a[1] * a[8]) * inv,
        (a[1] * a[5] - a[2] * a[4]) * inv,
        (a[5] * a[6] - a[3] * a[8]) * inv,
        (a[0] * a[8] - a[2] * a[6]) * inv,
        (a[2] * a[3] - a[0] * a[5]) * inv,
        (a[3] * a[7] - a[4] * a[6]) * inv,
        (a[1] * a[6] - a[0] * a[7]) * inv,
        (a[0] * a[4] - a[1] * a[3]) * inv);
  }
};

// 列主元高斯消元求解 A x = b（LM 的 6x6 正规方程）。
// 奇异时返回 false，调用方应增大阻尼后重试。
inline bool SolveLinear(const std::vector<std::vector<double>>& A,
                        const std::vector<double>& b,
                        std::vector<double>* x) {
  if (!x || A.empty() || A.size() != b.size()) return false;
  const std::size_t n = A.size();
  std::vector<std::vector<double>> aug(n, std::vector<double>(n + 1));
  for (std::size_t i = 0; i < n; ++i) {
    for (std::size_t j = 0; j < n; ++j) aug[i][j] = A[i][j];
    aug[i][n] = b[i];
  }
  for (std::size_t col = 0; col < n; ++col) {
    std::size_t pivot = col;
    for (std::size_t r = col + 1; r < n; ++r) {
      if (std::abs(aug[r][col]) > std::abs(aug[pivot][col])) pivot = r;
    }
    if (std::abs(aug[pivot][col]) < 1e-14) return false;
    if (pivot != col) std::swap(aug[pivot], aug[col]);
    const double piv = aug[col][col];
    for (std::size_t r = col + 1; r < n; ++r) {
      const double factor = aug[r][col] / piv;
      if (factor == 0.0) continue;
      for (std::size_t c = col; c <= n; ++c) aug[r][c] -= factor * aug[col][c];
    }
  }
  x->assign(n, 0.0);
  for (std::size_t r = n; r-- > 0;) {
    double s = aug[r][n];
    for (std::size_t c = r + 1; c < n; ++c) s -= aug[r][c] * (*x)[c];
    (*x)[r] = s / aug[r][r];
  }
  return true;
}

}  // namespace linalg
}  // namespace tennis
