// Print candidate text boxes in original scan pixels. Review them against the
// scan before adding them to a calibration; OCR is not the card data source.
import Foundation
import ImageIO
import Vision

for path in CommandLine.arguments.dropFirst() {
    let url = URL(fileURLWithPath: path)
    let source = CGImageSourceCreateWithURL(url as CFURL, nil)!
    let image = CGImageSourceCreateImageAtIndex(source, 0, nil)!
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["en-US"]
    request.usesLanguageCorrection = false
    try VNImageRequestHandler(cgImage: image).perform([request])
    var lines: [[String: Any]] = []
    let w = CGFloat(image.width)
    let h = CGFloat(image.height)
    for observation in request.results ?? [] {
        guard let text = observation.topCandidates(1).first?.string else { continue }
        let box = observation.boundingBox
        let bounds = [
            Int((box.minX * w).rounded()), Int(((1 - box.maxY) * h).rounded()),
            Int((box.maxX * w).rounded()), Int(((1 - box.minY) * h).rounded())
        ]
        lines.append(["text": text, "box": bounds])
    }
    let result: [String: Any] = ["card": url.deletingPathExtension().lastPathComponent,
                                 "size": [image.width, image.height], "lines": lines]
    let json = try JSONSerialization.data(withJSONObject: result, options: [.sortedKeys])
    print(String(decoding: json, as: UTF8.self))
}
