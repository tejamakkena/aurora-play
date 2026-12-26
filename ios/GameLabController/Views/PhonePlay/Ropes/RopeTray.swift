import SwiftUI
import WebKit

// MARK: - The tray under your fingers
//
// Ropes you can hold anywhere, in 3D. The page is in the app
// (static/play/js/ropes, copied in by project.yml) and needs no signal. It is
// the same one the browser phone plays on, so a rope bends the same way on
// every phone round a knot.

/// What happened on the tray.
struct RopeTrayEvent: Decodable {
    let name: String
    let data: [String: AnyCodable]

    func int(_ key: String) -> Int { data[key]?.value as? Int ?? 0 }
    func bool(_ key: String) -> Bool { data[key]?.value as? Bool ?? false }
}

@MainActor
final class RopeTray: NSObject, ObservableObject {
    var onEvent: ((RopeTrayEvent) -> Void)? = nil

    /// Where the page is inside the app.
    nonisolated static let folder: URL? = Bundle.main.url(forResource: "ropes", withExtension: nil)

    private(set) lazy var web: WKWebView = makeWeb()
    private var isReady = false
    /// What to do once the page is up.
    private var waiting: [String] = []
    /// What the page shows now, to show again if the system throws it away.
    private var latest: String? = nil

    private func makeWeb() -> WKWebView {
        let setup = WKWebViewConfiguration()
        setup.userContentController.add(RopeTrayEar(tray: self), name: "rope")
        let web = WKWebView(frame: .zero, configuration: setup)
        web.isOpaque = false
        web.backgroundColor = .clear
        web.scrollView.backgroundColor = .clear
        web.scrollView.isScrollEnabled = false
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.navigationDelegate = self
        web.isAccessibilityElement = true
        load(web)
        return web
    }

    private func load(_ web: WKWebView) {
        isReady = false
        guard let folder = RopeTray.folder else { return }
        web.loadFileURL(folder.appendingPathComponent("native.html"), allowingReadAccessTo: folder)
    }

    private func run(_ script: String) {
        _ = web                                              // the first call opens the page
        if isReady { web.evaluateJavaScript(script, completionHandler: nil) } else { waiting.append(script) }
    }

    fileprivate func heard(_ text: String) {
        #if DEBUG
        print("[ropes] \(text)")                             // CI reads this: did the tray draw, and can it be won
        #endif
        guard let event = try? JSONDecoder().decode(RopeTrayEvent.self, from: Data(text.utf8)) else { return }
        if event.name == "ready" {
            isReady = true
            let scripts = waiting
            waiting = []
            scripts.forEach { run($0) }
        } else {
            onEvent?(event)
        }
    }

    private static func json(_ value: some Encodable) -> String {
        (try? JSONEncoder().encode(value)).map { String(decoding: $0, as: UTF8.self) } ?? "null"
    }

    /// A state as JSON, always in the same order, so that two can be compared.
    static func text(_ state: [String: Any]) -> String {
        guard JSONSerialization.isValidJSONObject(state),
              let data = try? JSONSerialization.data(withJSONObject: state, options: [.sortedKeys]) else { return "null" }
        return String(decoding: data, as: UTF8.self)
    }

    // MARK: One person's level

    func solo(_ board: RopeBoard, inks: [RopeInk]) {
        let script = "rope.solo(\(RopeTray.json(board)), \(RopeTray.json(inks.map(\.css))))"
        latest = script
        run(script)
    }
    func undo() { run("rope.undo()") }
    func again() { run("rope.again()") }
    /// Plays the known way out.
    func show() { run("rope.show()") }

    // MARK: A room's knot

    func room(_ state: [String: Any], inks: [RopeInk], letters: [String]) {
        let text = RopeTray.text(state)
        let look = "{colours: \(RopeTray.json(inks.map(\.css))), letters: \(RopeTray.json(letters))}"
        let script = "rope.room(\(text), \(look))"
        guard script != latest else { return }               // SwiftUI asks more often than anything changes
        latest = script
        run(script)
    }
    func frame(_ frame: [String: AnyCodable]) {
        if isReady { run("rope.frame(\(RopeTray.json(frame)))") }
    }

    #if DEBUG
    /// Straight to the end of a level, for CI's pictures.
    func finish(_ board: RopeBoard) {
        run("(function () { var h = new RopeSim.Hand(rope.sim, \(RopeTray.json(board.m))); while (h.step()) { rope.sim.wind(); } rope.wake(); }())")
    }
    #endif
}

extension RopeTray: WKNavigationDelegate {
    /// The system took the page's memory back while the app was away.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        waiting = latest.map { [$0] } ?? []
        load(webView)
    }
}

/// The page holds on to whoever listens to it, so this one lets the tray go.
@MainActor
private final class RopeTrayEar: NSObject, WKScriptMessageHandler {
    weak var tray: RopeTray?

    init(tray: RopeTray) { self.tray = tray }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let text = message.body as? String else { return }
        tray?.heard(text)
    }
}

/// The tray on a screen, in its own shape.
struct RopeTrayView: View {
    let tray: RopeTray
    let label: String

    var body: some View {
        GeometryReader { geo in
            RopeTrayWeb(tray: tray)
                .clipShape(RoundedRectangle(cornerRadius: geo.size.width * 0.065, style: .continuous))
                .background {
                    RoundedRectangle(cornerRadius: geo.size.width * 0.065, style: .continuous)
                        .fill(RopeInk(0x1d0c42).color)
                }
        }
        .aspectRatio(100 / 124, contentMode: .fit)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(label)
    }
}

private struct RopeTrayWeb: UIViewRepresentable {
    let tray: RopeTray

    func makeUIView(context: Context) -> UIView {
        let holder = UIView()
        put(in: holder)
        return holder
    }

    /// The one page moves along to whichever screen shows it.
    func updateUIView(_ holder: UIView, context: Context) {
        if tray.web.superview !== holder { put(in: holder) }
    }

    private func put(in holder: UIView) {
        let web = tray.web
        web.frame = holder.bounds
        web.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        holder.addSubview(web)
    }
}
