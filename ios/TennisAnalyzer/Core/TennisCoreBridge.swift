import Foundation

/// Swift 侧对 C++ 核心的封装。所有 C ABI 细节都留在本文件内。
/// 已接通：地面单应标定 + 单段轨迹拟合（球速三口径、落点、置信度）。
/// 未接通：视频解码、球场线检测、球检测——这些仍在平台/视觉层，
/// 不应把占位实现误当成完整解析能力。
enum TennisCoreError: LocalizedError {
    case calibrationFailed(String)
    case fitFailed(String)
    case notImplemented(String)

    var errorDescription: String? {
        switch self {
        case .calibrationFailed(let m): return "相机标定失败：\(m)"
        case .fitFailed(let m): return "轨迹拟合失败：\(m)"
        case .notImplemented(let m): return "尚未接通：\(m)"
        }
    }
}

final class TennisCoreBridge: AnalysisEngine {
    // MARK: - AnalysisEngine（视频链路尚未接通，明确抛错而不是返回假数据）

    func calibrate(frames: [CGImage]) async throws -> CalibrationDTO {
        throw TennisCoreError.notImplemented("球场线检测由视觉层完成，拟合内核只接受单应")
    }

    func analyze(frames: [CGImage],
                 calibration: CalibrationDTO,
                 progress: @escaping (Double) -> Void) async throws -> ParseResultDTO {
        throw TennisCoreError.notImplemented("视频解码与球检测尚未接入 C++ 核心")
    }

    // MARK: - 已接通的核心能力

    /// 从视觉层给出的地面单应（世界 XY -> 像素 uv）分解相机。
    func calibrate(fromHomography H: [Double],
                   cx: Double, cy: Double,
                   yFlip: Bool = true) throws -> CalibrationDTO {
        guard H.count == 9 else {
            throw TennisCoreError.calibrationFailed("单应必须是 9 个数字")
        }
        var raw = TNCalibration()
        let ok = H.withUnsafeBufferPointer { hp in
            TNCalibrateFromHomography(hp.baseAddress, cx, cy,
                                      yFlip ? 1 : 0, &raw)
        }
        guard ok == 1 else {
            let message = String(cString: TNLastError())
            throw TennisCoreError.calibrationFailed(message)
        }
        var dto = CalibrationDTO()
        dto.model = "pinhole-zero-distortion"
        dto.K = [raw.fx, 0, raw.cx, 0, raw.fy, raw.cy, 0, 0, 1]
        dto.R = Self.readArray(raw.R)
        dto.C = Self.readArray(raw.C)
        dto.reproj_rmse_px = 0  // 由视觉层回填角点残差
        dto.quality = 1.0
        dto.y_flip = yFlip
        return dto
    }

    /// 单段轨迹拟合。输入为击球到落地之间的球点观测。
    func fitSegment(calibration: CalibrationDTO,
                    observations: [SegmentObservation]) throws -> SegmentFitDTO {
        guard calibration.K.count >= 6,
              calibration.R.count == 9,
              calibration.C.count == 3,
              observations.count >= 3 else {
            throw TennisCoreError.fitFailed("标定或观测数据不完整")
        }
        // K 在 DTO 中是 3x3 行主序：[fx,0,cx, 0,fy,cy, 0,0,1]
        let intrinsics = [calibration.K[0], calibration.K[4],
                          calibration.K[2], calibration.K[5]]
        let R = calibration.R
        let C = calibration.C
        var flat = [Double]()
        flat.reserveCapacity(observations.count * 3)
        for o in observations {
            flat.append(o.t)
            flat.append(o.u)
            flat.append(o.v)
        }
        var raw = TNFitResult()
        let ok = intrinsics.withUnsafeBufferPointer { kp in
            R.withUnsafeBufferPointer { rp in
                C.withUnsafeBufferPointer { cp in
                    flat.withUnsafeBufferPointer { op in
                        TNFitSegmentRaw(kp.baseAddress, rp.baseAddress,
                                        cp.baseAddress,
                                        calibration.y_flip ? 1 : 0,
                                        op.baseAddress,
                                        Int32(observations.count),
                                        calibration.quality, &raw)
                    }
                }
            }
        }
        guard ok == 1 else {
            let message = String(cString: TNLastError())
            throw TennisCoreError.fitFailed(message)
        }
        return SegmentFitDTO(
            converged: raw.converged == 1,
            theta: Self.readArray(raw.theta),
            rmse_px: raw.raw_rmse_px,
            inlier_rmse_px: raw.inlier_rmse_px,
            iterations: Int(raw.iterations),
            n_obs: Int(raw.n_obs),
            n_inliers: Int(raw.n_inliers),
            landing_t: raw.landing_t,
            landing: [raw.landing_x, raw.landing_y],
            speed_hit_kmh: raw.speed_hit_kmh,
            speed_pre_land_kmh: raw.speed_pre_land_kmh,
            speed_avg_kmh: raw.speed_avg_kmh,
            confidence: raw.confidence)
    }

    /// C 数组在 Swift 中导入为元组，用原始内存读出定长 Double 数组。
    private static func readArray<T>(_ tuple: T) -> [Double] {
        var value = tuple
        let count = MemoryLayout<T>.size / MemoryLayout<Double>.size
        return withUnsafeBytes(of: &value) { raw in
            Array(raw.bindMemory(to: Double.self).prefix(count))
        }
    }
}
