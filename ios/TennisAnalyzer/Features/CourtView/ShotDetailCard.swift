import SwiftUI

/// 选中一拍后的详情卡。球速三个口径并列，避免"裸数字"误导。
struct ShotDetailCard: View {
    let shot: ShotDTO

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("第 \(shot.index_in_rally + 1) 拍 · \(typeName)")
                    .font(.headline)
                Spacer()
                Text("置信度 \(Int((shot.confidence * 100).rounded()))%")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            HStack(spacing: 0) {
                SpeedCell(title: "出拍", value: shot.speed_hit_kmh,
                          caption: "离拍瞬间")
                SpeedCell(title: "落地前", value: shot.speed_pre_land_kmh,
                          caption: "落地前 0.1s")
                SpeedCell(title: "全程均值", value: shot.speed_avg_kmh,
                          caption: "弧长 / 时间")
            }

            HStack {
                Text(String(format: "落点 X %.2f m · Y %.2f m",
                            shot.landX, shot.landY))
                Spacer()
                Text(String(format: "RMSE %.2f px", shot.reproj_rmse_px))
            }
            .font(.caption)
            .foregroundStyle(.secondary)

            Text("参考值：单机位 + 人工标注，绝对球速与落点误差未经雷达枪/第二机位验证。")
                .font(.caption2)
                .foregroundStyle(.secondary)
        }
        .padding(12)
        .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 12))
    }

    private var typeName: String {
        switch shot.type {
        case .serve: return "发球"
        case .forehand: return "正手"
        case .backhand: return "反手"
        case .unknown: return "未知"
        }
    }
}

private struct SpeedCell: View {
    let title: String
    let value: Double
    let caption: String

    var body: some View {
        VStack(spacing: 2) {
            Text(title).font(.caption).foregroundStyle(.secondary)
            Text("\(Int(value.rounded()))")
                .font(.title3.weight(.semibold)).monospacedDigit()
            Text("km/h · \(caption)")
                .font(.caption2).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity)
    }
}
