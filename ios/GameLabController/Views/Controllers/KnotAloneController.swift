import SwiftUI

/// Knot Alone on the phone: the whole knot, of which you can pull your own
/// ropes. Everything the TV shows is here too, so a room without a TV can play.
struct KnotAloneControllerView: View {
    let privateData: [String: Any]
    let onAction: (String, [String: Any]) -> Void

    @StateObject private var tray = RopeTray()
    /// Why the last touch did nothing, until the next pull.
    @State private var said: String? = nil
    @State private var isBroken = false

    private var phase: String { privateData.str("phase", "look") }
    private var isPlaying: Bool { phase == "free" }
    private var isRace: Bool { privateData.bool("race") }
    private var mine: [Int] { (privateData["mine"] as? [Any] ?? []).compactMap { $0 as? Int } }
    private var rivals: [[String: Any]] { privateData.dicts("rivals") }
    private var side: RopeSide { RopeSide(privateData["side"]) }

    private func subtitle(_ side: RopeSide) -> String {
        if isRace {
            let others: [String] = rivals.map { "\($0.str("team")) \($0.int("wins"))" }
            return (["\(side.team) \(side.wins)"] + others).joined(separator: ", ")
        }
        return "Knot \(privateData.int("round")) of \(privateData.int("totalRounds")). "
            + "Freed \(side.wins), need \(privateData.int("target"))"
    }

    var body: some View {
        let side: RopeSide = self.side
        ControllerShell(title: "Knot Alone", subtitle: subtitle(side),
                        secondsLeft: privateData.int("secondsLeft")) {
            // No scrolling here: it would take the finger off the rope. The
            // board gives way instead.
            VStack(spacing: 14) {
                Spacer(minLength: 0)
                Text(line(side))
                    .font(.scaled(size: 19, weight: .heavy, design: .rounded))
                    .foregroundStyle(privateData.bool("won") && !isPlaying ? RumpusLook.accent : Color.white)
                    .multilineTextAlignment(.center)
                    .minimumScaleFactor(0.7)
                    .frame(maxWidth: .infinity, minHeight: 54)
                RopeTrayView(tray: tray, label: "\(side.out) of \(side.ropes.count) ropes are out of the knot")
                if isRace && isPlaying {
                    ForEach(rivals.indices, id: \.self) { at in
                        Text("\(rivals[at].str("team")): \(side.ropes.count - rivals[at].int("left")) of \(side.ropes.count) out")
                            .font(.scaled(size: 15, weight: .bold, design: .rounded))
                            .foregroundStyle(PhonePlayDesign.text2)
                    }
                }
                if isPlaying {
                    HStack(spacing: 10) {
                        vote("again", "Start again")
                        vote("skip", "Skip this knot")
                    }
                }
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .dynamicTypeSize(...DynamicTypeSize.accessibility1)
        }
        .onAppear {
            GameSocketManager.shared.on(.gameFrame) { [weak ropes = tray] (r: GameFrameResponse) in
                ropes?.frame(r.frame)
            }
            show(side)
        }
        .onDisappear { GameSocketManager.shared.off(.gameFrame) }
        // Every state goes to the tray, which knows what is new in it.
        .onChange(of: RopeTray.text(privateData)) { _, _ in show(side) }
        .onChange(of: phase + side.deal) { _, _ in said = nil }
        .onChange(of: side.pulls) { _, _ in said = nil }
    }

    private func show(_ side: RopeSide) {
        tray.onEvent = { heard($0) }                         // knows whose rope is whose in this knot
        guard !side.ropes.isEmpty else { return }
        tray.room(privateData, inks: RopeInk.room(side.ropes),
                  letters: side.ropes.indices.map { mine.contains($0) ? "" : side.ropes[$0].initial })
    }

    private func heard(_ event: RopeTrayEvent) {
        switch event.name {
        case "pull": PhonePlayHaptics.tap()
        case "gone": PhonePlayHaptics.rigid()
        case "fail": isBroken = true
        case "nope":
            PhonePlayHaptics.warning()
            let ropes = side.ropes
            let rope = event.int("rope")
            if ropes.indices.contains(rope) { said = "That's \(ropes[rope].name)'s rope. Only they can pull it." }
        case "send":
            guard let action = event.data["action"]?.value as? String else { return }
            onAction(action, event.data["data"]?.value as? [String: Any] ?? [:])
        default: break
        }
    }

    // MARK: Words

    private func line(_ side: RopeSide) -> String {
        if isBroken { return "This phone can't draw the ropes." }
        if phase == "done" || phase == "final" { return ending(side) }
        let me: String = privateData.str("me")
        guard let first = mine.first, side.ropes.indices.contains(first) else {
            return side.ropes.contains { $0.owner == me } ? "Yours are out. Help the others see theirs."
                                                          : "You get ropes on the next knot. Help them see it."
        }
        let colour: String = RopeInk.people[side.ropes[first].colour % RopeInk.people.count].name
        if phase == "look" {
            return "Your \(mine.count == 1 ? "rope is" : "ropes are") \(colour). "
                + (isRace ? "Free the knot before the other team." : "Get every rope out of the knot.")
        }
        if let said { return said }
        if let by = side.lastBy { return "\(by) pulled last. \(side.out) of \(side.ropes.count) ropes out." }
        return privateData.int("round") == 1 ? "Hold your rope anywhere and drag it anywhere." : "Talk first, then pull."
    }

    private func ending(_ side: RopeSide) -> String {
        if privateData.bool("skipped") { return "Skipped. The next knot is on its way." }
        guard privateData.bool("won") else { return "\(rivals.first?.str("team") ?? "The other team") freed it first." }
        let best: Int = privateData.int("best")
        return "All free in \(side.pulls) \(side.pulls == 1 ? "pull" : "pulls"). "
            + (side.pulls <= best ? "We don't know a way with fewer." : "It can be done in \(best).")
    }

    // MARK: Asking the room

    private func vote(_ wish: String, _ title: String) -> some View {
        let ask: [String: Any] = (privateData["asks"] as? [String: Any])?[wish] as? [String: Any] ?? [:]
        let asked: Int = ask.int("asked")
        let isOn: Bool = privateData.str("asking") == wish
        return Button {
            PhonePlayHaptics.tap()
            onAction("ask", ["for": wish])
        } label: {
            VStack(spacing: 2) {
                Text(title)
                    .font(.scaled(size: 16, weight: .black, design: .rounded))
                Text(asked > 0 ? "\(asked) of \(ask.int("need")) want to" : "\(ask.int("need")) must agree")
                    .font(.scaled(size: 13, weight: .bold, design: .rounded))
                    .opacity(0.8)
            }
            .foregroundStyle(Color.white)
            .lineLimit(1)
            .minimumScaleFactor(0.7)
            .frame(maxWidth: .infinity, minHeight: 56)
            .background { RumpusPanel(radius: PhonePlayDesign.buttonRadius, lit: isOn) }
        }
        .buttonStyle(PhonePlayPressStyle())
        .accessibilityAddTraits(isOn ? .isSelected : [])
    }
}
