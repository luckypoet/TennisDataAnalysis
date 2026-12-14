import Foundation

/// 视频叠加数据：像素坐标由拟合出的 3D 轨迹反投影得到，直接画在原视频帧上。
/// 与方格图不同，这里不展示世界坐标平面，而是"所见即所得"地叠加在原画面上。
struct OverlayPointDTO: Codable {
    var frame: Int
    var t: Double
    var u: Double
    var v: Double
    var z: Double
}

struct OverlayShotDTO: Codable, Identifiable {
    var id: Int
    var hit_frame: Int
    var bounce_frame: Int
    var hitter: String
    var type: String
    var speed_out_kmh: Double
    var speed_pre_kmh: Double
    var speed_avg_kmh: Double
    var landing_px: [Double]
    var landing_xy: [Double]
    var rmse_px: Double
    var confidence: Double
    var frame_align_error_px: Double?
    var points: [OverlayPointDTO]

    var sideName: String { hitter == "near" ? "近端" : "远端" }
    var strokeName: String { type == "forehand" ? "正手" : "反手" }
    var landingU: Double { landing_px.count > 0 ? landing_px[0] : 0 }
    var landingV: Double { landing_px.count > 1 ? landing_px[1] : 0 }
}

struct OverlayPayloadDTO: Codable {
    var video: String
    var video_size: [Int]
    var fps_annotation: Double
    var focal_px: Double
    var note: String
    var shots: [OverlayShotDTO]

    static func load(from url: URL) throws -> OverlayPayloadDTO {
        let data = try Data(contentsOf: url)
        return try JSONDecoder().decode(OverlayPayloadDTO.self, from: data)
    }

    /// 由内核渲染的叠加成片 URL。若 bundle 中带成片则直接播放；
    /// 否则由调用方通过 renderedVideoURL 指定生成结果。
    static func renderedVideoURL(in bundle: Bundle = .main) -> URL? {
        bundle.url(forResource: "court_overlay", withExtension: "mp4")
    }
}
