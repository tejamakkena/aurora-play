import SwiftUI

/// Knot Alone on the phone: the whole knot, of which you can drag your own
/// ropes. Everything the TV shows is here too, so a room without a TV can play.
struct KnotAloneControllerView: View {
    let privateData: [String: Any]
    let onAction: (String, [String: Any]) -> Void

    /// This phone's own last move, shown until the server has answered.
    @State private var sent: RopeMove? = nil
    /// Why the last touch did nothing, until the next move.
    @State private var said: String? = nil

    private var phase: String { privateData.str("phase", "look") }
    private var isPlaying: Bool { phase == "free" }
    private var isRace: Bool { privateData.bool("race") }
    private var mine: [Int] { (privateData["mine"] as? [Any] ?? []).compactMap { $0 as? Int } }
    private var rivals: [[String: Any]] { privateData.dicts("rivals") }
    private var side: RopeSide {
        RopeSide(privateData["side"], holes: RopeSide.holes(from: privateData["holes"]))
    }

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
        let knot: RopeKnot = shown(side)
        ControllerShell(title: "Knot Alone", subtitle: subtitle(side),
                        secondsLeft: privateData.int("secondsLeft")) {
            // No scrolling here: it would take the finger off the rope. The
            // board gives way instead.
            VStack(spacing: 14) {
                Spacer(minLength: 0)
                Text(line(side, knot))
                    .font(.scaled(size: 19, weight: .heavy, design: .rounded))
                    .foregroundStyle(knot.isFree && !isPlaying ? RumpusLook.accent : Color.white)
                    .multilineTextAlignment(.center)
                    .minimumScaleFactor(0.7)
                    .frame(maxWidth: .infinity, minHeight: 54)
                RopeView(knot: knot, inks: RopeInk.room(side.held),
                         letters: side.held.indices.map { mine.contains($0) ? "" : side.held[$0].initial },
                         mine: Set(mine),
                         names: side.held.indices.map { mine.contains($0) ? "Your rope" : side.held[$0].name + "'s rope" },
                         onMove: isPlaying ? { move($0) } : nil,
                         onLift: { PhonePlayHaptics.tap() },
                         onStuck: { said = stuck(side, knot, rope: $0, end: $1) })
                    .id(privateData.int("round"))
                if isRace && isPlaying {
                    ForEach(rivals.indices, id: \.self) { at in
                        Text("\(rivals[at].str("team")): \(rivals[at].int("lit")) of \(knot.order.count) lit")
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
        .onChange(of: side.moves) { _, _ in said = nil }
        .task(id: sent) {
            guard sent != nil else { return }
            try? await Task.sleep(for: .seconds(1.5))
            if !Task.isCancelled { sent = nil }
        }
    }

    private func shown(_ side: RopeSide) -> RopeKnot {
        guard let sent, side.knot.can(sent) else { return side.knot }
        return side.knot.moved(sent)
    }

    private func move(_ move: RopeMove) {
        PhonePlayHaptics.thump()
        said = nil
        sent = move
        onAction("move", ["rope": move.rope, "end": move.end, "hole": move.hole])
    }

    // MARK: Words

    private func line(_ side: RopeSide, _ knot: RopeKnot) -> String {
        if phase == "done" || phase == "final" { return ending(side) }
        guard let first = mine.first, side.held.indices.contains(first) else {
            return "You get ropes on the next knot. Help them see it."
        }
        let colour: String = RopeInk.people[side.held[first].colour % RopeInk.people.count].name
        if phase == "look" {
            return "Your \(mine.count == 1 ? "rope is" : "ropes are") \(colour). "
                + (isRace ? "Free the knot before the other team." : "Get every rope clear of the others.")
        }
        if let said { return said }
        if !mine.contains(where: { knot.over($0).isEmpty }) { return "Yours are all buried. Ask whoever is on top." }
        if let last = side.last { return "\(last.by) moved. \(side.lit) of \(knot.order.count) ropes lit." }
        return privateData.int("round") == 1 ? "Drag a ringed end to an empty hole." : "Talk first, then drag."
    }

    private func ending(_ side: RopeSide) -> String {
        if privateData.bool("skipped") { return "Skipped. This is how it comes free." }
        guard privateData.bool("won") else { return "\(rivals.first?.str("team") ?? "The other team") freed it first." }
        let best: Int = privateData.int("best")
        return "Every rope is lit, in \(side.moves) \(side.moves == 1 ? "move" : "moves"). "
            + (side.moves <= best ? "That's the fewest possible." : "The fewest is \(best).")
    }

    /// Why this end can't move.
    private func stuck(_ side: RopeSide, _ knot: RopeKnot, rope: Int, end: Int) -> String {
        PhonePlayHaptics.warning()
        guard mine.contains(rope) else { return "That's \(side.held[rope].name)'s rope. Only they can move it." }
        if knot.nailed[rope][end] { return "That end is nailed down. Try the other one." }
        guard let top = knot.over(rope).last else { return "Let go over an empty hole." }
        return mine.contains(top) ? "Your other rope lies on it. Move that one first."
                                  : "\(side.held[top].name) is lying on it. Ask them to go first."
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
