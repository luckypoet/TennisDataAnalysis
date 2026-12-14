# 端到端合成数据评测报告

> **性质**：合成数据验证，不是真实视频 PoC。只验证公式、求解器收敛性与噪声敏感性；
> 真实视频中的球检测误差、遮挡、光照变化未纳入。精度目标是否达标仍需真实素材复核。

生成时间：2026-12-14 09:54:04

样本数：48，总耗时：109.0s

## 汇总（按机位 / 噪声）

| 场景 | 收敛率 | 出拍球速 MAE | 落点纵向 MAE | 落点横向 MAE | 落点欧氏 MAE | 标定 RMSE | 拟合 RMSE | 置信度均值 |
|---|---|---|---|---|---|---|---|---|
| standard/clean | 100% (4|4) | 0.57 km/h | 0.04 m | 0.00 m | 0.04 m | 0.63 px | 0.40 px | 0.84 |
| standard/typical | 100% (4|4) | 1.25 km/h | 0.13 m | 0.02 m | 0.13 m | 1.10 px | 0.79 px | 0.74 |
| standard/noisy | 75% (3|4) | 4.57 km/h | 0.28 m | 0.04 m | 0.28 m | 1.26 px | 1.43 px | 0.56 |
| lateral/clean | 100% (4|4) | 0.83 km/h | 0.08 m | 0.02 m | 0.08 m | 0.65 px | 0.45 px | 0.83 |
| lateral/typical | 100% (4|4) | 1.89 km/h | 0.13 m | 0.02 m | 0.13 m | 1.06 px | 0.80 px | 0.74 |
| lateral/noisy | 100% (4|4) | 3.20 km/h | 0.18 m | 0.07 m | 0.20 m | 1.39 px | 1.35 px | 0.59 |
| high/clean | 100% (4|4) | 0.23 km/h | 0.01 m | 0.00 m | 0.01 m | 0.64 px | 0.42 px | 0.84 |
| high/typical | 100% (4|4) | 2.21 km/h | 0.11 m | 0.02 m | 0.11 m | 1.17 px | 0.83 px | 0.72 |
| high/noisy | 100% (4|4) | 4.97 km/h | 0.37 m | 0.03 m | 0.37 m | 1.42 px | 1.15 px | 0.63 |
| low/clean | 100% (4|4) | 1.60 km/h | 0.09 m | 0.03 m | 0.09 m | 0.61 px | 0.39 px | 0.85 |
| low/typical | 100% (4|4) | 1.35 km/h | 0.09 m | 0.01 m | 0.09 m | 1.26 px | 0.78 px | 0.73 |
| low/noisy | 50% (2|4) | 0.67 km/h | 0.04 m | 0.02 m | 0.04 m | 1.57 px | 1.46 px | 0.53 |

## 分球种

| 场景 | 球种 | 样本 | 出拍球速 MAE | 落点纵向 MAE | 落点横向 MAE |
|---|---|---|---|---|---|
| standard/clean | serve | 2 | 1.13 km/h | 0.078 m | 0.005 m |
| standard/clean | groundstroke | 2 | 0.01 km/h | 0.007 m | 0.001 m |
| standard/typical | serve | 2 | 2.31 km/h | 0.186 m | 0.028 m |
| standard/typical | groundstroke | 2 | 0.2 km/h | 0.069 m | 0.007 m |
| standard/noisy | serve | 2 | 6.74 km/h | 0.361 m | 0.045 m |
| standard/noisy | groundstroke | 1 | 0.22 km/h | 0.12 m | 0.029 m |
| lateral/clean | serve | 2 | 1.52 km/h | 0.122 m | 0.03 m |
| lateral/clean | groundstroke | 2 | 0.15 km/h | 0.033 m | 0.01 m |
| lateral/typical | serve | 2 | 3.64 km/h | 0.224 m | 0.034 m |
| lateral/typical | groundstroke | 2 | 0.14 km/h | 0.034 m | 0.008 m |
| lateral/noisy | serve | 2 | 5.95 km/h | 0.274 m | 0.122 m |
| lateral/noisy | groundstroke | 2 | 0.45 km/h | 0.089 m | 0.026 m |
| high/clean | serve | 2 | 0.43 km/h | 0.018 m | 0.004 m |
| high/clean | groundstroke | 2 | 0.04 km/h | 0.009 m | 0.002 m |
| high/typical | serve | 2 | 4.24 km/h | 0.206 m | 0.039 m |
| high/typical | groundstroke | 2 | 0.17 km/h | 0.01 m | 0.005 m |
| high/noisy | serve | 2 | 8.65 km/h | 0.485 m | 0.041 m |
| high/noisy | groundstroke | 2 | 1.29 km/h | 0.246 m | 0.025 m |
| low/clean | serve | 2 | 3.11 km/h | 0.152 m | 0.045 m |
| low/clean | groundstroke | 2 | 0.09 km/h | 0.021 m | 0.005 m |
| low/typical | serve | 2 | 2.29 km/h | 0.13 m | 0.008 m |
| low/typical | groundstroke | 2 | 0.41 km/h | 0.042 m | 0.007 m |
| low/noisy | serve | 1 | 1.14 km/h | 0.015 m | 0.013 m |
| low/noisy | groundstroke | 1 | 0.2 km/h | 0.061 m | 0.023 m |

## 与 PRD 精度目标的对照

PRD v0.2 / 开发文档目标：出拍球速误差 ≤ 10 km/h；落点横向 ≤ 8 cm、纵向 ≤ 15 cm。
上表中 `p90` 列在 `e2e_report.json` 中给出；若均值达标而 p90 超标，
说明存在长尾失败样本，需要在产品侧用置信度过滤（低置信度不显示精确数值）。

## 解读要点

1. 纵向（X，沿视线方向）误差应大于横向（Y）——单目深度靠物理约束推断，符合开发文档 §5.7.5。
2. 发球球速更高、飞行时间更短，观测帧数更少，误差通常大于底线球。
3. `calib_rmse_px` 反映关键点噪声下的标定稳定性；`fit_rmse_px` 为剔除离群点后的内点 RMSE，
   大于 2 px 或内点占比不足 60% 的样本判为未收敛。
4. 置信度与真实误差的单调性需要在真实素材上复核（风险 R4）。
