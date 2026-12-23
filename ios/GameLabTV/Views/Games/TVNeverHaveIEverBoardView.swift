import SwiftUI

/// TV board for Never Have I Ever. The statement goes up (and is read aloud);
/// everyone answers privately on their phone; then the room finds out who has.
/// During the answer phase this only ever shows how many have answered. Who said
/// what stays on the phones until the reveal.
///
/// Server side: games/native_hub/engines/never_have_i_ever.py.

struct NHIEPack: Identifiable, Equatable {
    let id: String
    let name: String
    let symbol: String
    let blurb: String
    let adult: Bool
}

struct NHIEBoardState {
    var base = RoundBoardState()
    var statement = ""
    var packName = ""
    var packChoices: [NHIEPack] = []
    var haveCount = 0
    var neverCount = 0
    var confessors: [String] = []
    var spotlight: String? = nil
    var verdict = ""

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        statement = d["statement"]?.value as? String ?? ""
        if let pack = d["pack"]?.value as? [String: Any] {
            packName = pack["name"] as? String ?? ""
        }
        packChoices = (d["packChoices"]?.value as? [Any] ?? []).compactMap { item in
            guard let p = item as? [String: Any], let id = p["id"] as? String else { return nil }
            return NHIEPack(id: id,
                            name: p["name"] as? String ?? "",
                            symbol: p["symbol"] as? String ?? "questionmark",
                            blurb: p["blurb"] as? String ?? "",
                            adult: p["adult"] as? Bool ?? false)
        }
        haveCount = d["haveCount"]?.value as? Int ?? 0
        neverCount = d["neverCount"]?.value as? Int ?? 0
        confessors = (d["confessors"]?.value as? [Any] ?? []).compactMap { $0 as? String }
        spotlight = d["spotlight"]?.value as? String
        verdict = d["verdict"]?.value as? String ?? ""
    }
}

struct TVNeverHaveIEverBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: NHIEBoardState()) { $0.update(from: $1) }
    @StateObject private var voice = TVVoiceHost()

    private var state: NHIEBoardState { vm.state }
    private var phase: String { state.base.phase }

    private var phaseLabel: String {
        switch phase {
        case "pack": return "the host is choosing a pack"
        case "answer": return state.packName.isEmpty ? "answer on your phone" : state.packName
        default: return "the reveal"
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Never Have I Ever",
                          round: state.base.round, totalRounds: state.base.totalRounds,
                          secondsLeft: phase == "reveal" ? 0 : state.base.secondsLeft,
                          phaseLabel: phaseLabel)
            Spacer(minLength: 12)
            content
            Spacer(minLength: 12)
            TVScoreStrip(players: state.base.players, highlight: state.base.submitted)
                .padding(.bottom, 30)
        }
        .onAppear { vm.bind(roomCode: room.code) }
        .onChange(of: state.statement) { _, statement in
            guard !statement.isEmpty else { return }
            voice.speak("Never have I ever \(statement).")
        }
        // No stopSpeaking on disappear: inside a Game Night this board goes away
        // as the night's next announcement starts, and stopping would cut it off.
    }

    @ViewBuilder
    private var content: some View {
        switch phase {
        case "pack":
            packChooser
        case "answer":
            VStack(spacing: 30) {
                statementView
                TVWaitingRow(players: state.base.players.map { ($0.id, $0.name) },
                             done: state.base.submitted, verb: "answered")
            }
        default:
            reveal
        }
    }

    private var statementView: some View {
        VStack(spacing: 18) {
            Text("Never have I ever…")
                .font(ShellTheme.display(36, weight: .bold))
                .foregroundStyle(Color.white.opacity(0.75))
            Text(state.statement)
                .font(ShellTheme.display(76, weight: .black))
                .foregroundStyle(Color.white)
                .multilineTextAlignment(.center)
                .minimumScaleFactor(0.6)
                .padding(.horizontal, 120)
        }
    }

    private var packChooser: some View {
        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 20), count: 4), spacing: 20) {
            ForEach(state.packChoices) { pack in
                VStack(spacing: 10) {
                    Image(systemName: pack.symbol)
                        .font(.system(size: 44, weight: .bold, design: .rounded))
                        .foregroundStyle(Color.white)
                    Text(pack.name)
                        .font(.system(size: 26, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white)
                        .lineLimit(1).minimumScaleFactor(0.6)
                    Text(pack.adult ? "18+" : pack.blurb)
                        .font(.system(size: 18, weight: .semibold, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.75))
                        .lineLimit(2).multilineTextAlignment(.center)
                }
                .frame(maxWidth: .infinity, minHeight: 170)
                .padding(14)
                .tvPanel()
            }
        }
        .padding(.horizontal, 100)
    }

    private var reveal: some View {
        VStack(spacing: 24) {
            statementView
            HStack(spacing: 80) {
                count("I have", state.haveCount, RumpusLook.accent)
                count("Never", state.neverCount, Color.white)
            }
            if !state.confessors.isEmpty {
                HStack(spacing: 12) {
                    ForEach(Array(state.confessors.prefix(8).enumerated()), id: \.offset) { _, name in
                        Text(name)
                            .font(.system(size: 26, weight: .semibold, design: .rounded))
                            .foregroundStyle(Color.black)
                            .padding(.horizontal, 18).padding(.vertical, 8)
                            .background(Capsule().fill(Color.white))
                    }
                    if state.confessors.count > 8 {
                        Text("+\(state.confessors.count - 8)")
                            .font(.system(size: 26, weight: .semibold, design: .rounded))
                            .foregroundStyle(Color.white.opacity(0.7))
                    }
                }
            }
            if let spotlight = state.spotlight {
                Text("\(spotlight), tell us the story!")
                    .font(.system(size: 36, weight: .heavy, design: .rounded))
                    .foregroundStyle(RumpusLook.accent)
            }
            Text(state.verdict)
                .font(.system(size: 30, weight: .medium, design: .rounded))
                .foregroundStyle(Color.white.opacity(0.75))
        }
    }

    private func count(_ label: String, _ value: Int, _ tint: Color) -> some View {
        VStack(spacing: 4) {
            Text("\(value)")
                .font(ShellTheme.display(130, weight: .black))
                .foregroundStyle(tint)
            Text(label)
                .font(ShellTheme.display(30, weight: .bold))
                .foregroundStyle(Color.white.opacity(0.55))
        }
    }
}
