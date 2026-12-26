import SwiftUI

/// Shared Kolam on the phone: the whole pattern, and big buttons for the
/// letters that are yours to tap. Everything the TV shows is here too, so a room
/// without a TV can play.
struct SharedKolamControllerView: View {
    let privateData: [String: Any]
    let onAction: (String, [String: Any]) -> Void

    /// A double tap would turn a knot there and back, and cost two taps.
    @State private var tappedAt: [String: Date] = [:]

    private var phase: String { privateData.str("phase", "look") }
    private var threads: Int { privateData.int("threads") }
    private var turnsLeft: Int { privateData.int("turnsLeft") }
    private var isTurning: Bool { phase == "turn" }
    private var mine: [String] { privateData.strings("mine") }
    /// The first board is where a new table learns the game.
    private var isFirst: Bool { privateData.int("round") == 1 }
    private var isJoined: Bool { phase == "done" && privateData.bool("joined") }
    private var last: KolamTold? { KolamTold(privateData["last"]) }

    private var subtitle: String {
        "Level \(privateData.int("round")) of \(privateData.int("totalRounds")). "
            + "Joined \(privateData.int("wins")), need \(privateData.int("target"))"
    }

    var body: some View {
        ControllerShell(title: "Shared Kolam", subtitle: subtitle,
                        secondsLeft: privateData.int("secondsLeft")) {
            ScrollView {
                VStack(spacing: 14) {
                    KolamCounts(threads: threads, turnsLeft: turnsLeft)
                    KolamView(n: max(1, privateData.int("n", 3)),
                              knots: KolamKnot.list(from: privateData.str("knots", "")),
                              colours: (privateData["colours"] as? [Any] ?? []).compactMap { $0 as? Int },
                              letters: KolamLetter.list(from: privateData["letters"]),
                              mine: Set(mine),
                              hit: last.map { KolamHit(letter: $0.letter, id: turnsLeft) },
                              finished: isJoined,
                              onTurn: isTurning ? { turn($0) } : nil)
                    Text(line)
                        .font(.scaled(size: 19, weight: .heavy, design: .rounded))
                        .foregroundStyle(isJoined ? RumpusLook.accent : Color.white)
                        .multilineTextAlignment(.center)
                    if phase == "look" || isTurning { foot }
                }
                .padding(.horizontal, 20)
                .padding(.vertical, 12)
            }
        }
    }

    private var line: String {
        if phase == "look" {
            if isFirst { return "Each colour is its own thread. Join them all into one." }
            return "Look first. Join \(threads) \(threads == 1 ? "thread" : "threads") into one."
        }
        if isTurning {
            if let last { return last.said(threads: threads) }
            if privateData.int("springs") > 0 {
                return "Out of taps, so it started again. That cost \(privateData.int("springCost")) seconds."
            }
            return isFirst ? "Find a knot with two colours. Tapping it can join them."
                           : "Talk first, then tap."
        }
        if privateData.bool("joined") { return "One thread. You did it together." }
        let answer: [String] = privateData.strings("answer")
        let listed: String = answer.count > 1
            ? answer.dropLast().joined(separator: ", ") + " and " + (answer.last ?? "")
            : answer.joined()
        return "Out of time. Tapping \(listed) joins it."
    }

    @ViewBuilder
    private var foot: some View {
        if mine.isEmpty {
            Text("You get letters on the next board. Help them see it.")
                .font(.scaled(size: 16, weight: .bold, design: .rounded))
                .foregroundStyle(PhonePlayDesign.text2)
                .multilineTextAlignment(.center)
        } else {
            Text(mine.count == 1 ? "This letter is yours to tap" : "These letters are yours to tap")
                .font(.scaled(size: 15, weight: .bold, design: .rounded))
                .foregroundStyle(PhonePlayDesign.text2)
            KolamLetterButtons(letters: mine, enabled: isTurning) { turn($0) }
        }
    }

    private func turn(_ letter: String) {
        let now = Date()
        if let before = tappedAt[letter], now.timeIntervalSince(before) < 0.7 { return }
        tappedAt[letter] = now
        PhonePlayHaptics.thump()
        onAction("turn", ["letter": letter])
    }
}

/// "4 threads" and "5 taps left", side by side.
struct KolamCounts: View {
    let threads: Int
    let turnsLeft: Int

    var body: some View {
        HStack(spacing: 10) {
            KolamChip(value: threads, word: threads == 1 ? "thread" : "threads")
            KolamChip(value: turnsLeft, word: turnsLeft == 1 ? "tap left" : "taps left")
        }
    }
}

struct KolamChip: View {
    let value: Int
    let word: String

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 7) {
            Text("\(value)")
                .font(.scaled(size: 22, weight: .black, design: .rounded))
                .contentTransition(.numericText())
            Text(word)
                .font(.scaled(size: 14, weight: .bold, design: .rounded))
                .opacity(0.85)
        }
        .foregroundStyle(Color.white)
        .padding(.horizontal, 16)
        .padding(.vertical, 7)
        .background(Capsule().fill(Color.black.opacity(0.22)))
        .accessibilityElement(children: .combine)
    }
}

/// One big round button for each letter that can be tapped from this phone.
struct KolamLetterButtons: View {
    let letters: [String]
    let enabled: Bool
    let onTurn: (String) -> Void

    var body: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 68), spacing: 10)], spacing: 10) {
            ForEach(letters, id: \.self) { letter in
                Button {
                    onTurn(letter)
                } label: {
                    Text(letter)
                        .font(.scaled(size: 28, weight: .black, design: .rounded))
                        .foregroundStyle(Color(red: 0.14, green: 0.07, blue: 0.25))
                        .frame(width: 68, height: 68)
                        .background(Circle().fill(KolamView.gold))
                }
                .buttonStyle(PhonePlayPressStyle())
                .disabled(!enabled)
                .opacity(enabled ? 1 : 0.45)
                .accessibilityLabel("Tap \(letter)")
            }
        }
    }
}
