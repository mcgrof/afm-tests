// SPDX-License-Identifier: copyleft-next-0.3.1
//
// Send one prompt to the on-device system language model and print
// one JSON object with the time marks of the request.
import CryptoKit
import Foundation
import FoundationModels

@main
struct Ask {
    static func main() async {
        var prompt = "Say hello."
        var greedy = false
        var stream = false
        var text = false
        var maxTokens: Int? = nil
        var args = Array(CommandLine.arguments.dropFirst())
        while !args.isEmpty {
            let a = args.removeFirst()
            switch a {
            case "--greedy": greedy = true
            case "--stream": stream = true
            case "--text": text = true
            case "--max-tokens": maxTokens = Int(args.removeFirst())
            default: prompt = a
            }
        }
        var out: [String: Any] = [
            "availability": "\(SystemLanguageModel.default.availability)",
            "greedy": greedy,
        ]
        let options = GenerationOptions(
            samplingMode: greedy ? .greedy : nil,
            temperature: nil,
            maximumResponseTokens: maxTokens)
        let session = LanguageModelSession()
        let t0 = Date()
        out["start"] = t0.timeIntervalSince1970
        var content = ""
        do {
            if stream {
                var chunks: [[Double]] = []
                for try await part in session.streamResponse(
                    to: prompt, options: options)
                {
                    content = part.content
                    chunks.append([
                        Date().timeIntervalSince1970,
                        Double(content.count),
                    ])
                }
                out["chunks"] = chunks
            } else {
                content = try await session.respond(
                    to: prompt, options: options
                ).content
            }
        } catch {
            out["error"] = "\(error)"
        }
        let t1 = Date()
        out["end"] = t1.timeIntervalSince1970
        out["seconds"] = t1.timeIntervalSince(t0)
        out["chars"] = content.count
        out["sha256"] = SHA256.hash(data: Data(content.utf8))
            .map { String(format: "%02x", $0) }.joined()
        if text { out["text"] = content }
        let data = try! JSONSerialization.data(
            withJSONObject: out, options: [.sortedKeys])
        print(String(data: data, encoding: .utf8)!)
    }
}
