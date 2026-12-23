import SwiftUI

/// Winner-stays-on tournament, drawn over Four in a Row and Sea Battle when
/// the room has more players than the board seats (or the host picked
/// "Winner stays on"). Between matches it covers the board with the next
/// match-up and the room's picks; during a match it shrinks to a strip at
/// the top so the board stays readable.
///
/// Server side: games/native_hub/engines/tournament.py. The overlay draws
/// nothing when the state has no "tournament" key, so a normal two-player
/// game looks exactly as before.

struct TournamentOverlayState {
    var active = false
    var phase = ""
    var secondsLeft = 0
    var match = 0
    var totalMatches = 0
    var champion = ""
    var challenger = ""
    var streak = 0
    var picksForChampion = 0
    var picksForChallenger = 0
    var spectators = 0
    var upNext: [String] = []
    var lastWinner = ""
    var lastDraw = false
    var goodCalls: [String] = []

    mutating func update(from d: [String: AnyCodable]) {
        guard let t = d["tournament"]?.value as? [String: Any] else {
            active = false
            return
        }
        active = true
        phase = t["phase"] as? String ?? ""
        secondsLeft = t["secondsLeft"] as? Int ?? 0
        match = t["match"] as? Int ?? 0
        totalMatches = t["totalMatches"] as? Int ?? 0
        champion = t["champion"] as? String ?? ""
        challenger = t["challenger"] as? String ?? ""
        streak = t["streak"] as? Int ?? 0
        picksForChampion = t["picksForChampion"] as? Int ?? 0
        picksForChallenger = t["picksForChallenger"] as? Int ?? 0
        spectators = t["spectators"] as? Int ?? 0
        upNext = (t["upNext"] as? [Any] ?? []).compactMap { $0 as? String }
        if let last = t["last"] as? [String: Any] {
            lastWinner = last["winner"] as? String ?? ""
            lastDraw = last["draw"] as? Bool ?? false
            goodCalls = (last["goodCalls"] as? [Any] ?? []).compactMap { $0 as? String }
        } else {
            lastWinner = ""
            lastDraw = false
            goodCalls = []
        }
    }
}

struct TVTournamentOverlay: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: TournamentOverlayState()) { $0.update(from: $1) }
    @StateObject private var voice = TVVoiceHost()

    private var state: TournamentOverlayState { vm.state }

    var body: some View {
        Group {
            if state.active {
                switch state.phase {
                case "match":  strip
                case "predict", "result": card
                default: EmptyView()
                }
            }
        }
        .onAppear { vm.bind(roomCode: room.code) }
        .onChange(of: state.phase) { _, now in announce(now) }
        .onDisappear { voice.stopSpeaking() }
    }

    private var strip: some View {
        VStack {
            HStack(spacing: 18) {
                Text("Match \(state.match) of \(state.totalMatches)")
                    .foregroundStyle(RumpusLook.accent)
                Text("\(state.challenger) vs \(state.champion)")
                    .foregroundStyle(Color.white)
                if !state.upNext.isEmpty {
                    Text("Next: \(state.upNext[0])")
                        .foregroundStyle(Color.white.opacity(0.6))
                }
            }
            .font(.system(size: 26, weight: .bold, design: .rounded))
            .padding(.horizontal, 26)
            .padding(.vertical, 10)
            .background(Capsule().fill(RumpusLook.sceneBottom.opacity(0.92)))
            .padding(.top, 14)
            Spacer()
        }
    }

    private var card: some View {
        ZStack {
            RumpusLook.night.opacity(0.92).ignoresSafeArea()
            VStack(spacing: 26) {
                Text("Winner stays on · Match \(state.match) of \(state.totalMatches)")
                    .font(.system(size: 30, weight: .bold, design: .rounded))
                    .foregroundStyle(RumpusLook.accent)
                if state.phase == "predict" {
                    HStack(spacing: 50) {
                        side(name: state.challenger, label: "Challenger", picks: state.picksForChallenger)
                        Text("vs")
                            .font(.system(size: 44, weight: .heavy, design: .rounded))
                            .foregroundStyle(Color.white.opacity(0.6))
                        side(name: state.champion,
                             label: state.streak > 0 ? "Champion · \(state.streak) win streak" : "Champion",
                             picks: state.picksForChampion)
                    }
                    Text("Everyone else: pick the winner on your phone · \(state.secondsLeft)s")
                        .font(.system(size: 30, weight: .semibold, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.75))
                } else {
                    RumpoView(art: .crown, cheers: 1)
                        .frame(width: 340, height: 270)
                    Text(state.lastDraw ? "It's a draw! \(state.champion) stays on."
                         : "\(state.lastWinner) wins and stays on!")
                        .font(.system(size: 60, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white)
                        .multilineTextAlignment(.center)
                    Text(state.goodCalls.isEmpty ? "Nobody called it."
                         : "Called it: \(state.goodCalls.joined(separator: ", "))")
                        .font(.system(size: 32, weight: .semibold, design: .rounded))
                        .foregroundStyle(RumpusLook.accent)
                        .lineLimit(2)
                    if !state.upNext.isEmpty {
                        Text("Up next: \(state.upNext.joined(separator: ", "))")
                            .font(.system(size: 28, weight: .semibold, design: .rounded))
                            .foregroundStyle(Color.white.opacity(0.65))
                    }
                }
            }
            .padding(60)
        }
    }

    private func side(name: String, label: String, picks: Int) -> some View {
        VStack(spacing: 10) {
            Text(label)
                .font(.system(size: 26, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white.opacity(0.75))
            Text(name)
                .font(.system(size: 64, weight: .heavy, design: .rounded))
                .foregroundStyle(Color.white)
                .lineLimit(1)
                .minimumScaleFactor(0.5)
            Text("\(picks) backing")
                .font(.system(size: 30, weight: .bold, design: .rounded))
                .foregroundStyle(RumpusLook.accent)
        }
        .padding(.horizontal, 40).padding(.vertical, 30)
        .frame(minWidth: 460)
        .tvPanel(radius: ShellTheme.cardRadius)
    }

    private func announce(_ phase: String) {
        switch phase {
        case "predict": voice.speak("Next match! Pick your winner.")
        case "result": voice.speak(state.lastDraw ? "It's a draw! The champion stays on." : "We have a winner! Winner stays on.")
        default: break
        }
    }
}
