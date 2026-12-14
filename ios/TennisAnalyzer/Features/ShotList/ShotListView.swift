import SwiftUI

struct ShotListView: View {
    let shots: [ShotDTO]
    @Binding var selectedShotID: Int?

    var body: some View {
        List(shots) { shot in
            Button {
                selectedShotID = shot.id
            } label: {
                HStack {
                    Text("#\(shot.index_in_rally + 1)")
                        .foregroundStyle(.secondary)
                    Text(typeName(shot.type))
                        .frame(width: 44, alignment: .leading)
                    Spacer()
                    // 禁止裸数字：三个口径同时给出，避免把落地前速度误当出拍球速。
                    VStack(alignment: .trailing, spacing: 2) {
                        Text("出拍 \(Int(shot.speed_hit_kmh.rounded())) · 落地前 \(Int(shot.speed_pre_land_kmh.rounded())) km/h")
                            .monospacedDigit()
                        Text("全程均值 \(Int(shot.speed_avg_kmh.rounded())) km/h")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                            .monospacedDigit()
                    }
                    Text(boundsText(shot.in_bounds))
                        .font(.caption)
                        .foregroundStyle(shot.in_bounds == .out ? .red : .secondary)
                }
            }
            .buttonStyle(.plain)
        }
        .listStyle(.plain)
    }

    private func typeName(_ t: ShotTypeDTO) -> String {
        switch t {
        case .serve: return "发球"
        case .forehand: return "正手"
        case .backhand: return "反手"
        case .unknown: return "未知"
        }
    }

    private func boundsText(_ b: BoundsResultDTO) -> String {
        switch b {
        case .inbound: return "界内"
        case .out: return "出界"
        case .uncertain: return "待定"
        }
    }
}
