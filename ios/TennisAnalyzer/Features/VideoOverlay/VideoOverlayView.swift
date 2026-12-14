import SwiftUI
import AVFoundation

/// 在原视频画面上叠加球路、球位置与球速。
/// 主路径：播放内核渲染好的叠加成片（所见即所得，跨平台一致）。
/// 兜底路径：若没有成片，按 OverlayPayloadDTO 的像素轨迹实时叠加。
struct VideoOverlayScreen: View {
    let payload: OverlayPayloadDTO
    let videoURL: URL?
    let fallbackResult: ParseResultDTO?

    @State private var player: AVPlayer?
    @State private var currentFrame: Int = 0
    @State private var selectedShotID: Int?
    @State private var showTrail = true
    @State private var showSpeed = true

    private let timer = Timer.publish(every: 1.0 / 30.0, on: .main, in: .common).autoconnect()

    var body: some View {
        VStack(spacing: 0) {
            ZStack(alignment: .topLeading) {
                if let url = videoURL {
                    OverlayVideoPlayer(player: $player, url: url)
                        .aspectRatio(16.0 / 9.0, contentMode: .fit)
                } else {
                    Rectangle()
                        .fill(Color.black.opacity(0.85))
                        .aspectRatio(16.0 / 9.0, contentMode: .fit)
                    VStack(spacing: 8) {
                        Image(systemName: "film.stack").font(.largeTitle)
                        Text("未找到视频成片，展示轨迹预览")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }

                GeometryReader { geo in
                    TrajectoryOverlay(
                        payload: payload,
                        currentFrame: currentFrame,
                        showTrail: showTrail,
                        showSpeed: showSpeed)
                        .frame(width: geo.size.width, height: geo.size.height)
                }
                .aspectRatio(16.0 / 9.0, contentMode: .fit)
                .allowsHitTesting(false)
            }
            .clipped()
            .onAppear {
                if let url = videoURL, player == nil {
                    let p = AVPlayer(url: url)
                    p.isMuted = true
                    p.play()
                    player = p
                }
            }
            .onDisappear { player?.pause() }
            .onReceive(timer) { _ in
                guard let p = player else { return }
                let sec = p.currentTime().seconds
                if sec.isFinite {
                    currentFrame = Int((sec * payload.fps_annotation).rounded())
                }
            }

            HStack(spacing: 16) {
                Toggle("轨迹", isOn: $showTrail)
                Toggle("球速", isOn: $showSpeed)
                Spacer()
                Text("第 \(currentFrame) 帧")
                    .font(.caption).monospacedDigit().foregroundStyle(.secondary)
            }
            .padding(.horizontal)

            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 10) {
                    ForEach(payload.shots) { shot in
                        Button {
                            selectedShotID = shot.id
                            seek(to: shot.hit_frame)
                        } label: {
                            VStack(alignment: .leading, spacing: 2) {
                                Text("第 \(shot.id) 拍 \(shot.sideName)\(shot.strokeName)")
                                    .font(.caption)
                                Text("出拍 \(Int(shot.speed_out_kmh)) km/h")
                                    .font(.caption2).monospacedDigit()
                            }
                            .padding(8)
                            .background(selectedShotID == shot.id ? Color.accentColor.opacity(0.2) : Color.secondary.opacity(0.1))
                            .cornerRadius(8)
                        }
                        .buttonStyle(.plain)
                    }
                }
                .padding()
            }

            if let shot = payload.shots.first(where: { $0.id == selectedShotID }) {
                HStack(spacing: 14) {
                    SpeedCell(title: "出拍", value: shot.speed_out_kmh)
                    SpeedCell(title: "落地前", value: shot.speed_pre_kmh)
                    SpeedCell(title: "全程平均", value: shot.speed_avg_kmh)
                }
                .padding(.horizontal)
            }

            Text(payload.note)
                .font(.caption2).foregroundStyle(.secondary)
                .padding([.horizontal, .bottom])
        }
    }

    private func seek(to frame: Int) {
        guard let p = player else { return }
        let t = CMTime(value: Int64(frame), timescale: Int64(payload.fps_annotation.rounded()))
        p.seek(to: t, toleranceBefore: .zero, toleranceAfter: .zero)
        currentFrame = frame
    }
}

private struct SpeedCell: View {
    let title: String
    let value: Double
    var body: some View {
        VStack(spacing: 2) {
            Text(title).font(.caption2).foregroundStyle(.secondary)
            Text("\(Int(value))").font(.headline).monospacedDigit()
            Text("km/h").font(.caption2).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity)
        .padding(8)
        .background(Color.secondary.opacity(0.1))
        .cornerRadius(8)
    }
}

/// AVPlayerLayer 桥接。用 SwiftUI 的 VideoPlayer 无法把自定义绘制叠在画面上，
/// 这里用 UIViewRepresentable 直接拿到底层 layer。
struct OverlayVideoPlayer: UIViewRepresentable {
    @Binding var player: AVPlayer?
    let url: URL

    func makeUIView(context: Context) -> UIView {
        let view = UIView()
        view.backgroundColor = .black
        return view
    }

    func updateUIView(_ uiView: UIView, context: Context) {
        uiView.layer.sublayers?.filter { $0 is AVPlayerLayer }.forEach { $0.removeFromSuperlayer() }
        let p: AVPlayer
        if let existing = player {
            p = existing
        } else {
            p = AVPlayer(url: url)
            p.isMuted = true
            p.play()
            DispatchQueue.main.async { player = p }
        }
        let layer = AVPlayerLayer(player: p)
        layer.videoGravity = .resizeAspect
        layer.frame = uiView.bounds
        uiView.layer.addSublayer(layer)
    }
}

/// 把像素坐标的轨迹画到视频画面对应位置。
struct TrajectoryOverlay: View {
    let payload: OverlayPayloadDTO
    let currentFrame: Int
    let showTrail: Bool
    let showSpeed: Bool

    private let cyan = Color(red: 0, green: 0.9, blue: 0.9)
    private let yellow = Color(red: 1, green: 0.86, blue: 0.24)
    private let orange = Color(red: 1, green: 0.59, blue: 0.16)
    private let green = Color(red: 0.31, green: 0.9, blue: 0.55)

    var body: some View {
        Canvas { context, size in
            let sx = size.width / 1920.0
            let sy = size.height / 1080.0
            func pt(_ u: Double, _ v: Double) -> CGPoint {
                CGPoint(x: u * sx, y: v * sy)
            }
            guard let shot = payload.shots.first(where: {
                currentFrame >= $0.hit_frame && currentFrame <= $0.bounce_frame
            }) else { return }

            let all = shot.points.map { pt($0.u, $0.v) }
            if showTrail && all.count >= 2 {
                var future = Path()
                for i in stride(from: 0, to: all.count - 1, by: 2) {
                    let j = min(i + 2, all.count - 1)
                    future.move(to: all[i]); future.addLine(to: all[j])
                }
                context.stroke(future, with: .color(cyan.opacity(0.55)),
                               style: StrokeStyle(lineWidth: 2 * sx, dash: [8 * sx, 6 * sx]))

                let done = shot.points.filter { $0.frame <= currentFrame }.map { pt($0.u, $0.v) }
                if done.count >= 2 {
                    var past = Path()
                    past.move(to: done[0])
                    for p in done.dropFirst() { past.addLine(to: p) }
                    context.stroke(past, with: .color(yellow),
                                   style: StrokeStyle(lineWidth: 3 * sx, lineCap: .round))
                }
            }

            if let ball = shot.points.first(where: { $0.frame == currentFrame }) {
                let c = pt(ball.u, ball.v)
                let r: CGFloat = 8 * sx
                context.fill(Path(ellipseIn: CGRect(x: c.x - r, y: c.y - r,
                                                    width: 2 * r, height: 2 * r)),
                            with: .color(orange))
                context.stroke(Path(ellipseIn: CGRect(x: c.x - 2.5 * r, y: c.y - 2.5 * r,
                                                      width: 5 * r, height: 5 * r)),
                               with: .color(.white.opacity(0.8)), lineWidth: 2 * sx)
            }

            if currentFrame >= shot.bounce_frame {
                let g = pt(shot.landingU, shot.landingV)
                let r: CGFloat = 14 * sx
                context.stroke(Path(ellipseIn: CGRect(x: g.x - r, y: g.y - r,
                                                      width: 2 * r, height: 2 * r)),
                               with: .color(green), lineWidth: 3 * sx)
            }

            if showSpeed {
                let text = Text("出拍 \(Int(shot.speed_out_kmh)) km/h")
                    .font(.system(size: max(14, 26 * sx), weight: .semibold))
                context.draw(text, at: CGPoint(x: 40 * sx, y: 40 * sy), anchor: .topLeading)
            }
        }
    }
}
