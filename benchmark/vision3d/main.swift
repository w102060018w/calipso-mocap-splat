// Apple Vision monocular 3D human pose (VNDetectHumanBodyPose3DRequest, macOS 14+).
// Benchmark counterpart of the Pose2Sim multi-view pipeline.
//
// Build:  swiftc -O -module-cache-path ../../tools/cache/swift main.swift -o vision3d
// Usage:  vision3d <frames_dir (jpg/png, sorted by name)> <out.json>
//
// Output JSON: { "n_frames", "seconds", "fps", "frames": [ { "frame", "joints": {name: [x,y,z]},
//               "joints2d": {name: [u,v]}, "bodyHeight", "heightEstimation", "cameraOrigin": [16] } ] }
// 3D positions are model-space (metres, origin at the root/hip joint, Vision's Y-up convention).
import Foundation
import ImageIO
import Vision

var args = CommandLine.arguments
// --cpu: force every Vision stage on the CPU (the Neural Engine is not reachable from a sandbox)
let forceCPU = args.contains("--cpu")
args.removeAll { $0 == "--cpu" }
guard args.count >= 3 else {
    FileHandle.standardError.write("usage: vision3d [--cpu] <frames_dir> <out.json>\n".data(using: .utf8)!)
    exit(2)
}

func configure(_ req: VNRequest) {
    guard forceCPU else { return }
    if let stages = try? req.supportedComputeStageDevices {
        for (stage, devices) in stages {
            if let cpu = devices.first(where: { if case .cpu = $0 { return true } else { return false } }) {
                req.setComputeDevice(cpu, for: stage)
            }
        }
    }
}
let dir = URL(fileURLWithPath: args[1])
let out = URL(fileURLWithPath: args[2])
let exts: Set<String> = ["jpg", "jpeg", "png"]
let files = try FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)
    .filter { exts.contains($0.pathExtension.lowercased()) }
    .sorted { $0.lastPathComponent < $1.lastPathComponent }

var frames: [[String: Any]] = []
var nDetected = 0
let t0 = Date()
for (i, f) in files.enumerated() {
    var rec: [String: Any] = ["frame": i, "file": f.lastPathComponent]
    guard let src = CGImageSourceCreateWithURL(f as CFURL, nil),
          let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
        rec["error"] = "cannot read image"; frames.append(rec); continue
    }
    let req = VNDetectHumanBodyPose3DRequest()
    configure(req)
    let handler = VNImageRequestHandler(cgImage: img, options: [:])
    do {
        try handler.perform([req])
        if let obs = req.results?.first {
            var j3: [String: [Float]] = [:]
            var j2: [String: [Double]] = [:]
            for name in obs.availableJointNames {
                if let p = try? obs.recognizedPoint(name) {
                    let m = p.position
                    j3[name.rawValue.rawValue] = [m.columns.3.x, m.columns.3.y, m.columns.3.z]
                }
                if let q = try? obs.pointInImage(name) {
                    j2[name.rawValue.rawValue] = [Double(q.x), Double(q.y)]
                }
            }
            let c = obs.cameraOriginMatrix
            rec["joints"] = j3
            rec["joints2d"] = j2
            rec["bodyHeight"] = obs.bodyHeight
            rec["heightEstimation"] = obs.heightEstimation == .measured ? "measured" : "reference"
            rec["cameraOrigin"] = [c.columns.0, c.columns.1, c.columns.2, c.columns.3].flatMap { [$0.x, $0.y, $0.z, $0.w] }
            nDetected += 1
        }
    } catch {
        rec["error"] = "\(error)"
    }
    frames.append(rec)
    if i % 50 == 0 { print("frame \(i)/\(files.count)") }
}
let dt = Date().timeIntervalSince(t0)
let result: [String: Any] = [
    "n_frames": files.count, "n_detected": nDetected, "seconds": dt, "device": forceCPU ? "cpu" : "auto (ANE/GPU)",
    "fps": Double(files.count) / max(dt, 1e-6), "frames": frames,
]
let data = try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
try data.write(to: out)
print(String(format: "done: %d frames, %d detected, %.1f s (%.1f fps) -> %@", files.count, nDetected, dt,
             Double(files.count) / max(dt, 1e-6), out.path))
