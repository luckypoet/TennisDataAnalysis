import Foundation
import Photos
import SwiftUI

enum ParseState: String {
    case idle, calibrating, analyzing, completed, failed
}

@MainActor
final class ParseTask: ObservableObject {
    @Published var state: ParseState = .idle
    @Published var progress: Double = 0
    @Published var result: ParseResultDTO?
    @Published var errorMessage: String?

    private let engine: AnalysisEngine
    private var cancelled = false

    init(engine: AnalysisEngine = PlaceholderAnalysisEngine()) {
        self.engine = engine
    }

    func cancel() { cancelled = true }

    func start(asset: PHAsset) async {
        state = .calibrating
        progress = 0
        errorMessage = nil
        cancelled = false

        do {
            let frames = try await loadFrames(from: asset)
            guard !cancelled else { return }

            let calibration = try await engine.calibrate(frames: frames)
            guard !cancelled else { return }

            state = .analyzing
            let parsed = try await engine.analyze(
                frames: frames, calibration: calibration) { [weak self] p in
                    Task { @MainActor in self?.progress = p }
                }
            guard !cancelled else { return }

            result = parsed
            state = .completed
            try ResultStore.shared.save(parsed, assetID: asset.localIdentifier)
        } catch {
            errorMessage = error.localizedDescription
            state = .failed
        }
    }

    private func loadFrames(from asset: PHAsset) async throws -> [CGImage] {
        let options = PHImageRequestOptions()
        options.isSynchronous = false
        options.deliveryMode = .highQualityFormat

        // MVP：取首帧用于标定；逐帧解码由 C++ 侧 VideoSource 完成。
        // 此处仅取出缩略图作为占位，接入 XCFramework 后替换为视频 URL 传递。
        return await withCheckedContinuation { continuation in
            PHImageManager.default().requestImage(
                for: asset, targetSize: CGSize(width: 1920, height: 1080),
                contentMode: .aspectFit, options: options) { image, _ in
                    if let cg = image?.cgImage {
                        continuation.resume(returning: [cg])
                    } else {
                        continuation.resume(returning: [])
                    }
                }
        }
    }
}

final class ResultStore {
    static let shared = ResultStore()
    private let root: URL = {
        let paths = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)
        return paths[0].appendingPathComponent("results", isDirectory: true)
    }()

    func save(_ result: ParseResultDTO, assetID: String) throws {
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted]
        let data = try encoder.encode(result)
        let name = assetID.replacingOccurrences(of: "/", with: "_") + ".json"
        try data.write(to: root.appendingPathComponent(name))
    }
}
