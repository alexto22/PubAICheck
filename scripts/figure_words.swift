import Foundation
import Vision
import ImageIO

// Local printed labels are untrusted strings. Return bounding boxes only.
struct Token: Encodable {
    let text: String
    let rect: [Int]
    let confidence: Float
}
struct Result: Encodable {
    let items: [Token]
    let error: String?
}
func perform(_ name: String) -> Result {
    let url = URL(fileURLWithPath: name)
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil),
          image.width <= 50000000 / max(1, image.height) else {
        return Result(items: [], error: "Image unavailable")
    }
    let task = VNRecognizeTextRequest()
    task.recognitionLevel = .accurate
    task.usesLanguageCorrection = false
    task.recognitionLanguages = ["en-US"]
    task.minimumTextHeight = 0.004
    task.preferBackgroundProcessing = true
    do {
        try VNImageRequestHandler(cgImage: image, options: [:]).perform([task])
        let w = CGFloat(image.width), h = CGFloat(image.height)
        let items = (task.results ?? []).prefix(1800).compactMap { row -> Token? in
            guard let token = row.topCandidates(1).first, token.confidence >= 0.2 else { return nil }
            let r = row.boundingBox
            let rect = [Int((w*r.minX).rounded()), Int((h*(1-r.maxY)).rounded()),
                        Int((w*r.maxX).rounded()), Int((h*(1-r.minY)).rounded())]
            return Token(text: String(token.string.prefix(120)), rect: rect, confidence: token.confidence)
        }
        return Result(items: items, error: nil)
    } catch {
        return Result(items: [], error: "Text recognition failed")
    }
}
let encoder = JSONEncoder()
for path in CommandLine.arguments.dropFirst() {
    autoreleasepool {
        let outcome = perform(path)
        if let bytes = try? encoder.encode(outcome) {
            FileHandle.standardOutput.write(bytes)
            FileHandle.standardOutput.write(Data([10]))
        }
    }
}
