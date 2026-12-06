// M2 덧붙임 — 화면에 박힌 글자(계정 이름·워터마크·자막) 찾기: macOS 내장 Vision 의 글자 인식(VNRecognizeTextRequest).
// 왜: 얼굴을 가려도 화면에 올린 사람의 계정 이름이 박혀 있으면 그것이 곧 식별 단서다. 얼굴 가림(M2)이 다루지 않는 길이라 따로 센다.
// 원칙: 읽은 글자 자체는 어디에도 쓰지 않는다 — 자리·크기·신뢰도와 «꼴»(글자 종류별 수 · @ 여부 · 플랫폼 낱말 번호)만 낸다.
//       같은 글자인지 맞춰 보려고 소금 친 해시를 함께 내지만, 소금은 실행 때마다 새로 받고 저장하지 않는다(되돌릴 수 없다).
// 입력: 표준입력으로 RGB24 프레임을 차례로(윗줄 먼저). vision_faces 와 같은 약속.
// 출력: 프레임마다 한 줄 JSON {"i":번호,"e":0|1,"t":[[x,y,w,h,conf,길이,라틴,숫자,한글,한자,가나,그밖,골뱅이,플랫폼번호,해시],…]}  (화소 좌표 · 왼쪽 위 원점)
// 빌드: swiftc -O -o vision_text vision_text.swift
// 실행: vision_text W H out.jsonl SALT < frames.rgb    (종료 0 = 끝 · 1 = 사용법 · 3 = 입력이 프레임 중간에서 끊김 · 4 = 인식 오류)
import CoreGraphics
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count == 5, let W = Int(args[1]), let H = Int(args[2]), W > 0, H > 0 else {
    FileHandle.standardError.write("usage: vision_text W H out.jsonl SALT < rgb24\n".data(using: .utf8)!)
    exit(1)
}
let outPath = args[3]
let salt = args[4]
FileManager.default.createFile(atPath: outPath, contents: nil)
guard let out = FileHandle(forWritingAtPath: outPath) else {
    FileHandle.standardError.write("cannot open output\n".data(using: .utf8)!)
    exit(1)
}
// 플랫폼 낱말(개인정보가 아니다) — 번호만 낸다. 0 = 없음.
let platforms: [String] = ["tiktok", "douyin", "抖音", "kuaishou", "快手", "youtube", "instagram", "bilibili", "哔哩", "xiaohongshu", "小红书",
                           "wechat", "weixin", "微信", "facebook", "capcut", "剪映", "weibo", "微博", "kwai", "likee", "snapchat", "twitter", "视频号", "火山", "西瓜"]

func fnv(_ s: String) -> UInt64 {                     // FNV-1a 64 — 소금을 앞에 붙인다
    var h: UInt64 = 0xcbf29ce484222325
    for b in (salt + "\u{1f}" + s).utf8 {
        h ^= UInt64(b)
        h = h &* 0x100000001b3
    }
    return h
}

func shape(_ s: String) -> (Int, Int, Int, Int, Int, Int, Int, Int) {
    var latin = 0, digit = 0, hangul = 0, han = 0, kana = 0, other = 0
    for u in s.unicodeScalars {
        let v = u.value
        if (v >= 0x41 && v <= 0x5A) || (v >= 0x61 && v <= 0x7A) { latin += 1 }
        else if v >= 0x30 && v <= 0x39 { digit += 1 }
        else if (v >= 0xAC00 && v <= 0xD7A3) || (v >= 0x1100 && v <= 0x11FF) || (v >= 0x3130 && v <= 0x318F) { hangul += 1 }
        else if (v >= 0x4E00 && v <= 0x9FFF) || (v >= 0x3400 && v <= 0x4DBF) { han += 1 }
        else if v >= 0x3040 && v <= 0x30FF { kana += 1 }
        else if v == 0x20 { continue }
        else { other += 1 }
    }
    let at = s.contains("@") ? 1 : 0
    let low = s.lowercased()
    var plat = 0
    for (k, w) in platforms.enumerated() where low.contains(w) { plat = k + 1; break }
    return (latin, digit, hangul, han, kana, other, at, plat)
}

let frameBytes = W * H * 3
let input = FileHandle.standardInput
let cs = CGColorSpaceCreateDeviceRGB()
let bitmap = CGBitmapInfo(rawValue: CGImageAlphaInfo.none.rawValue)
var idx = 0
var nText = 0
var nErr = 0
var revision = -1
var truncated = false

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
        var items: [String] = []
        var failed = false
        if let provider = CGDataProvider(data: buf as CFData),
           let img = CGImage(width: W, height: H, bitsPerComponent: 8, bitsPerPixel: 24, bytesPerRow: W * 3,
                             space: cs, bitmapInfo: bitmap, provider: provider, decode: nil,
                             shouldInterpolate: false, intent: .defaultIntent) {
            let req = VNRecognizeTextRequest()
            req.recognitionLevel = .accurate
            req.usesLanguageCorrection = false
            req.recognitionLanguages = ["en-US", "ko-KR", "zh-Hans", "zh-Hant", "ja-JP"]
            req.minimumTextHeight = 0.012
            let handler = VNImageRequestHandler(cgImage: img, options: [:])
            do {
                try handler.perform([req])
                revision = req.revision
                for o in (req.results ?? []) {
                    guard let c = o.topCandidates(1).first else { continue }
                    let bb = o.boundingBox
                    let x = Double(bb.minX) * Double(W)
                    let y = (1.0 - Double(bb.maxY)) * Double(H)
                    let w = Double(bb.width) * Double(W)
                    let h = Double(bb.height) * Double(H)
                    let s = c.string
                    let (la, di, ha, hn, ka, ot, at, pl) = shape(s)
                    items.append(String(format: "[%.1f,%.1f,%.1f,%.1f,%.3f,%d,%d,%d,%d,%d,%d,%d,%d,%d,\"%016llx\"]",
                                        x, y, w, h, Double(c.confidence), s.count, la, di, ha, hn, ka, ot, at, pl, fnv(s.lowercased())))
                }
            } catch {
                failed = true
            }
        } else {
            failed = true
        }
        if failed { nErr += 1 }
        nText += items.count
        let line = "{\"i\":\(idx),\"e\":\(failed ? 1 : 0),\"t\":[" + items.joined(separator: ",") + "]}\n"
        out.write(line.data(using: .utf8)!)
    }
    idx += 1
}
out.closeFile()
print("frames=\(idx) texts=\(nText) errors=\(nErr) revision=\(revision) truncated=\(truncated ? 1 : 0)")
if truncated { exit(3) }
if nErr > 0 { exit(4) }
exit(0)
