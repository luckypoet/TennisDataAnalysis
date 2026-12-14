import SwiftUI
import PhotosUI

struct ContentView: View {
    @StateObject private var task = ParseTask()
    @State private var selectedShotID: Int?
    @State private var showImporter = false
    @State private var tab = 0

    var body: some View {
        TabView(selection: $tab) {
            analysisView.tabItem { Label("分析", systemImage: "sportsball") }.tag(0)
            guideView.tabItem { Label("机位", systemImage: "camera") }.tag(1)
        }
    }

    private var analysisView: some View {
        NavigationStack {
            Group {
                switch task.state {
                case .idle:
                    VStack(spacing: 16) {
                        Image(systemName: "figure.tennis").font(.system(size: 56))
                        Text("拍一段网球视频，把球速和轨迹直接叠加在画面上")
                            .multilineTextAlignment(.center)
                        Button("导入视频") { showImporter = true }
                            .buttonStyle(.borderedProminent)
                    }
                    .padding()
                case .calibrating, .analyzing:
                    VStack(spacing: 12) {
                        ProgressView(value: task.progress)
                        Text(task.state == .calibrating ? "正在识别球场..." : "正在解析每一拍...")
                        Button("取消") { task.cancel() }
                    }
                    .padding()
                case .failed:
                    VStack(spacing: 12) {
                        Text(task.errorMessage ?? "解析失败")
                        Button("重试") { showImporter = true }
                    }
                    .padding()
                case .completed:
                    if let result = task.result {
                        ResultView(result: result,
                                   selectedShotID: $selectedShotID)
                    }
                }
            }
            .navigationTitle("网球数据板")
            .sheet(isPresented: $showImporter) {
                VideoPicker { asset in
                    Task { await task.start(asset: asset) }
                }
            }
        }
    }

    private var guideView: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                Text("标准机位").font(.headline)
                GuideRow(title: "位置", detail: "底线后方居中，离底线 2–4 米")
                GuideRow(title: "高度", detail: "1.5–2.0 米，固定在栏杆或三脚架上")
                GuideRow(title: "帧率", detail: "至少 60fps；发球建议 120fps 以上")
                GuideRow(title: "稳定", detail: "必须固定，手持不保证精度")
                Text("机位质量直接影响落点与球速误差。数据为参考值。")
                    .font(.caption).foregroundStyle(.secondary)
            }
            .padding()
        }
    }
}

struct GuideRow: View {
    let title: String
    let detail: String
    var body: some View {
        HStack(alignment: .top) {
            Text(title).frame(width: 44, alignment: .leading)
            Text(detail).foregroundStyle(.secondary)
            Spacer()
        }
    }
}

struct ResultView: View {
    let result: ParseResultDTO
    @Binding var selectedShotID: Int?
    @State private var showTrajectory = true
    @State private var showHeatmap = false
    @State private var panel = 0
    @State private var overlay: OverlayPayloadDTO?

    var body: some View {
        VStack(spacing: 0) {
            Picker("", selection: $panel) {
                Text("视频叠加").tag(0)
                Text("逐拍").tag(1)
                Text("发球").tag(2)
                Text("方格图").tag(3)
            }
            .pickerStyle(.segmented)
            .padding(.horizontal)

            if panel == 0 {
                if let overlay = overlay {
                    VideoOverlayScreen(
                        payload: overlay,
                        videoURL: OverlayPayloadDTO.renderedVideoURL(),
                        fallbackResult: result)
                } else {
                    VStack(spacing: 10) {
                        Image(systemName: "film.stack").font(.system(size: 44))
                        Text("视频叠加数据尚未生成")
                        Text("ball overlay JSON 需随解析结果一并产出")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    .padding()
                }
            } else if panel == 1 {
                ShotListView(shots: result.shots, selectedShotID: $selectedShotID)
            } else if panel == 2 {
                ServePanelView(shots: result.shots)
            } else {
                VStack {
                    CourtGridView(
                        shots: result.shots,
                        selectedShotID: $selectedShotID,
                        showTrajectory: showTrajectory,
                        showHeatmap: showHeatmap)
                    Toggle("轨迹", isOn: $showTrajectory)
                    Toggle("热力图", isOn: $showHeatmap)
                    if let id = selectedShotID,
                       let shot = result.shots.first(where: { $0.id == id }) {
                        ShotDetailCard(shot: shot)
                    }
                }
                .padding()
            }

            HStack {
                Text("标定质量 \(Int(result.calibration.quality * 100))%")
                Text("•")
                Text("\(result.shots.count) 拍")
            }
            .font(.caption)
            .foregroundStyle(.secondary)
            .padding(.bottom, 8)
        }
        .task {
            if let url = Bundle.main.url(forResource: "video_overlay_data", withExtension: "json"),
               let loaded = try? OverlayPayloadDTO.load(from: url) {
                overlay = loaded
            }
        }
    }
}

struct VideoPicker: UIViewControllerRepresentable {
    let onPick: (PHAsset) -> Void

    func makeUIViewController(context: Context) -> PHPickerViewController {
        var config = PHPickerConfiguration(photoLibrary: .shared())
        config.filter = .videos
        config.selectionLimit = 1
        let picker = PHPickerViewController(configuration: config)
        picker.delegate = context.coordinator
        return picker
    }

    func updateUIViewController(_ uiViewController: PHPickerViewController,
                                context: Context) {}

    func makeCoordinator() -> Coordinator { Coordinator(onPick: onPick) }

    final class Coordinator: NSObject, PHPickerViewControllerDelegate {
        let onPick: (PHAsset) -> Void
        init(onPick: @escaping (PHAsset) -> Void) { self.onPick = onPick }

        func picker(_ picker: PHPickerViewController,
                    didFinishPicking results: [PHPickerResult]) {
            picker.dismiss(animated: true)
            guard let identifier = results.first?.assetIdentifier else { return }
            let assets = PHAsset.fetchAssets(withLocalIdentifiers: [identifier], options: nil)
            if let asset = assets.firstObject { onPick(asset) }
        }
    }
}
