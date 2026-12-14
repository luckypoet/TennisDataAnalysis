import SwiftUI

/// 平面球场方格图。世界坐标 -> 屏幕：+X 向上，+Y 向左。
/// 与开发文档 §3.4 一致；渲染层不修改世界坐标定义。
struct CourtGridView: View {
    let shots: [ShotDTO]
    @Binding var selectedShotID: Int?
    var gridSize: Double = 1.0
    var showTrajectory: Bool = true
    var showHeatmap: Bool = false
    var singlesOnly: Bool = true

    private let halfLength = 11.885
    private let singlesHalf = 4.115
    private let doublesHalf = 5.485
    private let serviceLine = 6.40

    var body: some View {
        Canvas { context, size in
            let scale = min(
                (size.width - 40) / (2 * doublesHalf + 2),
                (size.height - 40) / (2 * halfLength + 2))
            let cx = size.width / 2
            let cy = size.height / 2
            let project: (Double, Double) -> CGPoint = { x, y in
                CGPoint(x: cx - y * scale, y: cy - x * scale)
            }

            // 网格
            var grid = Path()
            let yLimit = singlesOnly ? singlesHalf : doublesHalf
            var y = -yLimit
            while y <= yLimit + 0.001 {
                let a = project(-halfLength, y)
                let b = project(halfLength, y)
                grid.move(to: a); grid.addLine(to: b)
                y += gridSize
            }
            var x = -halfLength
            while x <= halfLength + 0.001 {
                let a = project(x, -yLimit)
                let b = project(x, yLimit)
                grid.move(to: a); grid.addLine(to: b)
                x += gridSize
            }
            context.stroke(grid, with: .color(.gray.opacity(0.22)), lineWidth: 0.5)

            // 球场线
            var lines = Path()
            let outer = CGRect(
                x: project(0, yLimit).x,
                y: project(halfLength, 0).y,
                width: 2 * yLimit * scale,
                height: 2 * halfLength * scale)
            lines.addRect(outer)

            if singlesOnly {
                let sx = singlesHalf * scale
                lines.move(to: CGPoint(x: cx - sx, y: outer.minY))
                lines.addLine(to: CGPoint(x: cx - sx, y: outer.maxY))
                lines.move(to: CGPoint(x: cx + sx, y: outer.minY))
                lines.addLine(to: CGPoint(x: cx + sx, y: outer.maxY))
            }

            for s in [-1.0, 1.0] {
                let p1 = project(s * serviceLine, -yLimit)
                let p2 = project(s * serviceLine, yLimit)
                lines.move(to: p1); lines.addLine(to: p2)
            }
            let c1 = project(-serviceLine, 0)
            let c2 = project(serviceLine, 0)
            lines.move(to: c1); lines.addLine(to: c2)

            context.stroke(lines, with: .color(.primary), lineWidth: 1.2)

            // 球网
            var net = Path()
            let n1 = project(0, -yLimit)
            let n2 = project(0, yLimit)
            net.move(to: n1); net.addLine(to: n2)
            context.stroke(net, with: .color(.primary), lineWidth: 3)

            // 热力图（简化为落点半透明圆）
            if showHeatmap {
                for shot in shots where shot.confidence_level != .low {
                    let p = project(shot.landX, shot.landY)
                    let r = CGFloat(scale * 0.6)
                    context.fill(
                        Path(ellipseIn: CGRect(x: p.x - r, y: p.y - r,
                                               width: 2 * r, height: 2 * r)),
                        with: .color(.orange.opacity(0.12)))
                }
            }

            // 轨迹
            if showTrajectory {
                for shot in shots {
                    guard let traj = shot.traj_3d, traj.count > 1 else { continue }
                    if let sel = selectedShotID, shot.id != sel { continue }
                    var path = Path()
                    for (i, point) in traj.enumerated() where point.count >= 2 {
                        let p = project(point[0], point[1])
                        if i == 0 { path.move(to: p) } else { path.addLine(to: p) }
                    }
                    context.stroke(
                        path,
                        with: .color(speedColor(shot.displaySpeed)),
                        lineWidth: selectedShotID == shot.id ? 2.5 : 1.0)
                }
            }

            // 落点
            for shot in shots {
                let p = project(shot.landX, shot.landY)
                let radius: CGFloat = selectedShotID == shot.id ? 6 : 4
                let rect = CGRect(x: p.x - radius, y: p.y - radius,
                                  width: radius * 2, height: radius * 2)
                let path = Path(ellipseIn: rect)
                let dim = shot.confidence_level == .low
                let color = shotColor(shot).opacity(dim ? 0.45 : 1.0)

                if shot.in_bounds == .out {
                    context.stroke(path, with: .color(color), lineWidth: 1.5)
                } else {
                    context.fill(path, with: .color(color))
                }
            }
        }
        .aspectRatio(0.75, contentMode: .fit)
    }

    private func shotColor(_ shot: ShotDTO) -> Color {
        switch shot.type {
        case .serve: return .purple
        case .forehand: return .blue
        case .backhand: return .teal
        case .unknown: return .gray
        }
    }

    private func speedColor(_ kmh: Double) -> Color {
        switch kmh {
        case 110...: return .red
        case 80..<110: return .orange
        case ..<80: return .blue
        default: return .gray
        }
    }
}
