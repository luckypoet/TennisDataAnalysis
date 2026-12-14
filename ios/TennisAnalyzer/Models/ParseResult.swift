import Foundation

struct CameraIntrinsicsDTO: Codable {
    var fx: Double = 0; var fy: Double = 0
    var cx: Double = 0; var cy: Double = 0
    var k1: Double = 0; var k2: Double = 0
    var p1: Double = 0; var p2: Double = 0
    var width: Int = 0; var height: Int = 0
}

struct CalibrationDTO: Codable {
    var model: String = ""
    var K: [Double] = []          // 3x3 行主序内参
    var dist: [Double] = []
    var R: [Double] = []          // 3x3 行主序，世界 -> 相机
    var C: [Double] = []          // 相机光心（世界坐标）
    var reproj_rmse_px: Double = 0
    var quality: Double = 0
    var manual_adjusted: Bool = false
    // 真实素材机位：相机工作在世界 Y 取负的坐标系中。
    // 拟合内核必须知道这一点，否则空中球投影方向会反。
    var y_flip: Bool = true
}

/// 单段轨迹的一帧观测：相对击球帧的时间（秒）+ 去畸变像素坐标。
struct SegmentObservation: Codable {
    var t: Double
    var u: Double
    var v: Double
}

/// C++ 拟合内核的直接输出。三口径速度必须同时呈现，禁止裸数字。
struct SegmentFitDTO: Codable {
    var converged: Bool
    var theta: [Double]
    var rmse_px: Double
    var inlier_rmse_px: Double
    var iterations: Int
    var n_obs: Int
    var n_inliers: Int
    var landing_t: Double
    var landing: [Double]
    var speed_hit_kmh: Double
    var speed_pre_land_kmh: Double
    var speed_avg_kmh: Double
    var confidence: Double

    var landingX: Double { landing.count > 0 ? landing[0] : 0 }
    var landingY: Double { landing.count > 1 ? landing[1] : 0 }
}

enum BoundsResultDTO: String, Codable {
    case inbound = "in"
    case out
    case uncertain
}

enum ConfidenceLevelDTO: String, Codable {
    case high, medium, low
}

enum ShotTypeDTO: String, Codable {
    case serve, forehand, backhand, unknown
}

struct ServeDetailDTO: Codable {
    var first: Bool
    var zone: String
    var fault: Bool
}

struct ShotDTO: Codable {
    var id: Int
    var rally_id: Int
    var index_in_rally: Int
    var type: ShotTypeDTO
    var serve: ServeDetailDTO?
    var t_hit_s: Double
    var t_land_s: Double
    var hit_pos: [Double]
    var land_pos: [Double]
    var speed_hit_kmh: Double
    var speed_pre_land_kmh: Double
    var speed_avg_kmh: Double
    var in_bounds: BoundsResultDTO
    var dist_to_line_m: Double
    var confidence: Double
    var confidence_level: ConfidenceLevelDTO
    var reproj_rmse_px: Double
    var n_obs: Int
    var track_2d: [[Double]]?
    var traj_3d: [[Double]]?

    var landX: Double { land_pos.count > 0 ? land_pos[0] : 0 }
    var landY: Double { land_pos.count > 1 ? land_pos[1] : 0 }
    var displaySpeed: Double { speed_pre_land_kmh }
}

extension ShotDTO: Identifiable {}

struct RallyDTO: Codable {
    var id: Int
    var start_s: Double
    var end_s: Double
    var shots: [Int]
}

struct ParseResultDTO: Codable {
    var schema_version: Int = 1
    var video: VideoInfoDTO
    var calibration: CalibrationDTO
    var rallies: [RallyDTO]
    var shots: [ShotDTO]
    var summary: SummaryDTO?
}

struct VideoInfoDTO: Codable {
    var asset_id: String
    var duration_s: Double
    var fps: Double
    var width: Int
    var height: Int
}

struct SummaryDTO: Codable {
    var n_rallies: Int
    var n_shots: Int
    var serve: ServeSummaryDTO?
}

struct ServeSummaryDTO: Codable {
    var first_in_rate: Double
    var avg_first_kmh: Double
    var avg_second_kmh: Double
}
