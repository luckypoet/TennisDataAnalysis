import SwiftUI

struct ServePanelView: View {
    let shots: [ShotDTO]

    private var serves: [ShotDTO] { shots.filter { $0.type == .serve } }
    private var firstServes: [ShotDTO] { serves.filter { $0.serve?.first == true } }
    private var secondServes: [ShotDTO] { serves.filter { $0.serve?.first == false } }

    private func average(_ list: [ShotDTO]) -> Double {
        guard !list.isEmpty else { return 0 }
        return list.map(\.speed_pre_land_kmh).reduce(0, +) / Double(list.count)
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                Text("发球专项").font(.headline)

                HStack(spacing: 12) {
                    MetricCard(title: "一发平均",
                               value: "\(Int(average(firstServes).rounded()))")
                    MetricCard(title: "二发平均",
                               value: "\(Int(average(secondServes).rounded()))")
                    MetricCard(title: "发球数", value: "\(serves.count)")
                }

                let counts = zoneCounts()
                VStack(alignment: .leading, spacing: 8) {
                    Text("落点分布").font(.subheadline)
                    ForEach(counts, id: \.key) { item in
                        HStack {
                            Text(item.key).frame(width: 48, alignment: .leading)
                            GeometryReader { geo in
                                Capsule()
                                    .frame(width: geo.size.width * item.value, height: 8)
                            }
                            Text("\(Int(item.value * 100))%")
                                .monospacedDigit()
                        }
                    }
                }

                Text("数据为参考值，不可与雷达测速直接对比。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            .padding()
        }
    }

    private func zoneCounts() -> [(key: String, value: Double)] {
        let zones = ["内角", "T点", "中路", "外角", "追身"]
        guard !serves.isEmpty else { return zones.map { ($0, 0) } }
        return zones.map { zone in
            let n = serves.filter { $0.serve?.zone == zone }.count
            return (zone, Double(n) / Double(serves.count))
        }
    }
}

struct MetricCard: View {
    let title: String
    let value: String
    var body: some View {
        VStack(spacing: 4) {
            Text(title).font(.caption).foregroundStyle(.secondary)
            Text(value).font(.title3).monospacedDigit()
        }
        .frame(maxWidth: .infinity)
        .padding(10)
        .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 10))
    }
}
