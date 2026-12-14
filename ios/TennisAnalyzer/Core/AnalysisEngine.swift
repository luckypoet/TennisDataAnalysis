import Foundation

/// C++ 核心通过 XCFramework 暴露的接口。
/// Swift 业务层只依赖该协议，便于真机接入与单元测试 mock。
protocol AnalysisEngine: AnyObject {
    func calibrate(frames: [CGImage]) async throws -> CalibrationDTO
    func analyze(frames: [CGImage],
                 calibration: CalibrationDTO,
                 progress: @escaping (Double) -> Void) async throws -> ParseResultDTO
    /// 直接调用 C++ 拟合内核。视觉层给出观测后走这条路径。
    func fitSegment(calibration: CalibrationDTO,
                    observations: [SegmentObservation]) throws -> SegmentFitDTO
}

extension AnalysisEngine {
    func fitSegment(calibration: CalibrationDTO,
                    observations: [SegmentObservation]) throws -> SegmentFitDTO {
        throw TennisCoreError.notImplemented("当前引擎不支持单段拟合")
    }
}

/// 占位实现：在 XCFramework 接入前，让 UI 层可独立开发与预览。
/// 真机接入时替换为 TennisCoreBridge。
final class PlaceholderAnalysisEngine: AnalysisEngine {
    func calibrate(frames: [CGImage]) async throws -> CalibrationDTO {
        var c = CalibrationDTO()
        c.quality = 0.85
        c.reproj_rmse_px = 1.2
        return c
    }

    func analyze(frames: [CGImage],
                 calibration: CalibrationDTO,
                 progress: @escaping (Double) -> Void) async throws -> ParseResultDTO {
        progress(1.0)
        let video = VideoInfoDTO(
            asset_id: "preview", duration_s: 0, fps: 60, width: 1920, height: 1080)
        return ParseResultDTO(
            video: video, calibration: calibration, rallies: [], shots: [], summary: nil)
    }
}
