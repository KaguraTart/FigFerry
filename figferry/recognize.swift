// Local OCR. Coordinates returned to the caller are normalized and top-left based.
import Foundation
import Vision

let url = URL(fileURLWithPath: CommandLine.arguments[1])
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = false
request.recognitionLanguages = Array(CommandLine.arguments.dropFirst(2))
request.minimumTextHeight = 0.002
try VNImageRequestHandler(url: url, options: [:]).perform([request])
var items: [[String: Any]] = []
for observation in request.results ?? [] {
    guard let candidate = observation.topCandidates(1).first else { continue }
    let b = observation.boundingBox
    items.append(["text": candidate.string, "confidence": candidate.confidence,
                  "box": [b.minX, 1 - b.maxY, b.width, b.height]])
}
print(String(decoding: try JSONSerialization.data(withJSONObject: items), as: UTF8.self))
