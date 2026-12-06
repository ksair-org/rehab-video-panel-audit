// M2 둘째 검출기 — macOS 내장 Vision 의 얼굴 사각형 검출(VNDetectFaceRectanglesRequest).
// 왜: YuNet 하나로는 얼굴이 보이는 프레임의 절반 넘게 놓친다(M1 양성 대조 15편 ≥0.6 47.6%).
//     계열이 다른 검출기를 하나 더 둔다. 내려받는 것이 없고(운영체제에 들어 있다) 전부 이 맥 안에서 돈다.
//     «검출»만 한다 — 얼굴 인식·임베딩·랜드마크 지문을 만들지 않는다(M10).
// 입력: 표준입력으로 RGB24 프레임을 차례로(윗줄 먼저, 한 프레임 = W*H*3 바이트). 프레임은 파이썬(cv2)이 풀어서 보낸다
//       — 다른 도구와 같은 디코더라 프레임 번호가 그대로 맞는다.
// 출력: 프레임마다 한 줄 JSON  {"i":번호,"f":[[x,y,w,h,conf,roll,yaw,pitch],…]}  (화소 좌표 · 왼쪽 위 원점 · 각도는 라디안, 없으면 null)
//       그림·얼굴 조각은 어디에도 쓰지 않는다.
// 빌드: swiftc -O -o vision_faces vision_faces.swift
// 실행: vision_faces W H out.jsonl < frames.rgb     (종료 0 = 끝 · 1 = 사용법 · 3 = 프레임 중간에서 입력이 끊김 · 4 = 검출 오류가 있었다)
import CoreGraphics
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count == 4, let W = Int(args[1]), let H = Int(args[2]), W > 0, H > 0 else {
    FileHandle.standardError.write("usage: vision_faces W H out.jsonl < rgb24\n".data(using: .utf8)!)
    exit(1)
}
let outPath = args[3]
FileManager.default.createFile(atPath: outPath, contents: nil)
guard let out = FileHandle(forWritingAtPath: outPath) else {
    FileHandle.standardError.write("cannot open output\n".data(using: .utf8)!)
    exit(1)
}
let frameBytes = W * H * 3
let input = FileHandle.standardInput
let cs = CGColorSpaceCreateDeviceRGB()
let bitmap = CGBitmapInfo(rawValue: CGImageAlphaInfo.none.rawValue)
var idx = 0
var nFaces = 0
var nErr = 0
var revision = -1
var truncated = false

func num(_ v: NSNumber?) -> String {
    guard let v = v else { return "null" }
    let d = v.doubleValue
    return d.isFinite ? String(format: "%.4f", d) : "null"
}

while true {
    var buf = Data(capacity: frameBytes)
    while buf.count < frameBytes {
        let chunk = input.readData(ofLength: frameBytes - buf.count)
        if chunk.isEmpty { break }
        buf.append(chunk)
    }
    if buf.isEmpty { break }
    if buf.count != frameBytes { truncated = true; break }
    autoreleasepool {
        var faces: [String] = []
        var failed = false
        if let provider = CGDataProvider(data: buf as CFData),
           let img = CGImage(width: W, height: H, bitsPerComponent: 8, bitsPerPixel: 24, bytesPerRow: W * 3,
                             space: cs, bitmapInfo: bitmap, provider: provider, decode: nil,
                             shouldInterpolate: false, intent: .defaultIntent) {
            let req = VNDetectFaceRectanglesRequest()
            let handler = VNImageRequestHandler(cgImage: img, options: [:])
            do {
                try handler.perform([req])
                revision = req.revision
                for f in (req.results ?? []) {
                    let bb = f.boundingBox
                    let x = Double(bb.minX) * Double(W)
                    let y = (1.0 - Double(bb.maxY)) * Double(H)
                    let w = Double(bb.width) * Double(W)
                    let h = Double(bb.height) * Double(H)
                    faces.append(String(format: "[%.2f,%.2f,%.2f,%.2f,%.4f,", x, y, w, h, Double(f.confidence))
                                 + num(f.roll) + "," + num(f.yaw) + "," + num(f.pitch) + "]")
                }
            } catch {
                failed = true
            }
        } else {
            failed = true
        }
        if failed { nErr += 1 }
        nFaces += faces.count
        let line = "{\"i\":\(idx),\"e\":\(failed ? 1 : 0),\"f\":[" + faces.joined(separator: ",") + "]}\n"
        out.write(line.data(using: .utf8)!)
    }
    idx += 1
}
out.closeFile()
print("frames=\(idx) faces=\(nFaces) errors=\(nErr) revision=\(revision) truncated=\(truncated ? 1 : 0)")
if truncated { exit(3) }
if nErr > 0 { exit(4) }
exit(0)
