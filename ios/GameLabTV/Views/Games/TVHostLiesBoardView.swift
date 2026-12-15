import SwiftUI

/// TV board for Two Truths and a Lie (game id `host_lies`, which used to be
/// The Host Is Lying).
///
/// Everyone writes two true things about themselves and one lie on their
/// phone. Then each player takes the hot seat in turn: their three statements
/// go up here, the room grills them out loud, everyone else picks the lie on
/// their phone, and the reveal shows who spotted it and who was fooled.
///
/// Server side: games/native_hub/engines/two_truths.py.

struct TwoTruthsBoardState {
    var base = RoundBoardState()
    var written = 0
    var subject = ""
    var statements: [String] = []
    var votesSoFar = 0
    var voters = 0
    var lieIndex = -1
    var counts: [Int] = []
    var spotted: [String] = []
    var fooled: [String] = []

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        written = d["written"]?.value as? Int ?? 0
        subject = d["subject"]?.value as? String ?? ""
        statements = (d["statements"]?.value as? [Any] ?? []).compactMap { $0 as? String }
        votesSoFar = d["votesSoFar"]?.value as? Int ?? 0
        voters = d["voters"]?.value as? Int ?? 0
        if let r = d["reveal"]?.value as? [String: Any] {
            lieIndex = r["lieIndex"] as? Int ?? -1
            counts = (r["counts"] as? [Any] ?? []).compactMap { $0 as? Int }
            spotted = (r["spotted"] as? [Any] ?? []).compactMap { $0 as? String }
            fooled = (r["fooled"] as? [Any] ?? []).compactMap { $0 as? String }
        } else {
            lieIndex = -1
            counts = []
            spotted = []
            fooled = []
        }
    }
}

struct TVHostLiesBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: TwoTruthsBoardState()) { $0.update(from: $1) }
    @StateObject private var voice = TVVoiceHost()

    private var state: TwoTruthsBoardState { vm.state }
    private var phase: String { state.base.phase }
    private var isReveal: Bool { phase == "reveal" }

    private var phaseLabel: String {
        switch phase {
        case "write":  return "two truths and a lie, on your phone"
        case "grill":  return "grill \(state.subject) out loud"
        case "vote":   return "which one is the lie?"
        case "reveal": return "the truth comes out"
        default:       return ""
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(symbol: "theatermasks.fill", title: "Two Truths and a Lie",
                          round: state.base.round, totalRounds: state.base.totalRounds,
                          secondsLeft: state.base.secondsLeft, phaseLabel: phaseLabel)
            Spacer(minLength: 12)
            stage
            Spacer(minLength: 12)
            TVScoreStrip(players: state.base.players)
        }
        .padding(.horizontal, 80)
        .padding(.bottom, 30)
        .onAppear { vm.bind(roomCode: room.code) }
        .onChange(of: phase) { _, now in announce(now) }
        .onDisappear { voice.stopSpeaking() }
    }

    @ViewBuilder
    private var stage: some View {
        if phase == "write" {
            VStack(spacing: 18) {
                Text("Write two truths and one lie about yourself")
                    .font(.system(size: 48, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white)
                    .multilineTextAlignment(.center)
                Text("The best lies sound boring. The best truths sound made up.")
                    .font(.system(size: 30, weight: .semibold, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.6))
                Text("\(state.written) of \(state.base.players.count) ready")
                    .font(.system(size: 34, weight: .bold, design: .rounded))
                    .foregroundStyle(TVTheme.orange)
                    .padding(.top, 10)
            }
        } else if phase == "final" {
            Text("Game over")
                .font(.system(size: 60, weight: .heavy, design: .rounded))
                .foregroundStyle(Color.white)
        } else {
            VStack(spacing: 20) {
                Text("\(state.subject) says...")
                    .font(.system(size: 40, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.8))
                ForEach(Array(state.statements.enumerated()), id: \.offset) { pair in
                    statementRow(index: pair.offset, text: pair.element)
                }
                footer
            }
        }
    }

    private func statementRow(index: Int, text: String) -> some View {
        let isLie = isReveal && index == state.lieIndex
        let dimmed = isReveal && !isLie
        let votes = index < state.counts.count ? state.counts[index] : 0
        return HStack(spacing: 24) {
            Text("\(index + 1)")
                .font(.system(size: 44, weight: .heavy, design: .rounded))
                .foregroundStyle(Color.white)
                .frame(width: 70, height: 70)
                .background(Circle().fill(Color.white.opacity(0.15)))
            Text(text)
                .font(.system(size: 40, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white)
                .multilineTextAlignment(.leading)
                .minimumScaleFactor(0.6)
                .frame(maxWidth: .infinity, alignment: .leading)
            if isReveal {
                VStack(spacing: 2) {
                    Text(isLie ? "LIE" : "TRUE")
                        .font(.system(size: 30, weight: .heavy, design: .rounded))
                        .foregroundStyle(isLie ? TVTheme.red : TVTheme.green)
                    Text("\(votes) picked")
                        .font(.system(size: 22, weight: .semibold, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.7))
                }
            }
        }
        .padding(.horizontal, 30)
        .padding(.vertical, 18)
        .background(RoundedRectangle(cornerRadius: 28, style: .continuous)
            .fill(isLie ? TVTheme.red.opacity(0.35) : Color.white.opacity(0.08)))
        .opacity(dimmed ? 0.6 : 1)
        .animation(.easeInOut(duration: 0.4), value: isReveal)
    }

    @ViewBuilder
    private var footer: some View {
        if phase == "vote" {
            Text("\(state.votesSoFar) of \(max(state.voters, state.votesSoFar)) have picked")
                .font(.system(size: 30, weight: .semibold, design: .rounded))
                .foregroundStyle(Color.white.opacity(0.6))
        } else if isReveal {
            VStack(spacing: 8) {
                Text(state.fooled.isEmpty ? "Nobody was fooled!"
                     : "Fooled: \(state.fooled.joined(separator: ", "))")
                    .font(.system(size: 32, weight: .bold, design: .rounded))
                    .foregroundStyle(TVTheme.orange)
                if !state.spotted.isEmpty {
                    Text("Spotted it: \(state.spotted.joined(separator: ", "))")
                        .font(.system(size: 28, weight: .semibold, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.8))
                }
            }
            .multilineTextAlignment(.center)
            .lineLimit(2)
        }
    }

    private func announce(_ phase: String) {
        switch phase {
        case "grill":
            guard state.statements.count == 3 else { return }
            voice.speak("One. \(state.statements[0]). Two. \(state.statements[1]). Three. \(state.statements[2]). Grill them!")
        case "vote":
            voice.speak("Which one is the lie? Pick it on your phone.")
        case "reveal":
            voice.speak(state.fooled.isEmpty ? "Nobody was fooled!" : "The lie was number \(state.lieIndex + 1)!")
        default:
            break
        }
    }
}
