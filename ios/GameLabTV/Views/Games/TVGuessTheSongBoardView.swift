import SwiftUI

/// TV board for Guess the Song. A word goes up; the team shouts a song that fits
/// it (the word in the title, its meaning, or the word as a prop in the
/// scene). A judge on a phone taps Guessed or Not guessed. The answers stay off
/// this screen until the judge says the team missed. Then they appear here with a
/// joke, and a guess gets praise and a joke.
///
/// Server side: games/native_hub/engines/guess_the_song.py.

struct GTSTeam: Identifiable, Equatable {
    let id: Int
    let name: String
    let symbol: String
    let score: Int

    init?(_ any: Any?) {
        guard let d = any as? [String: Any], let id = d["id"] as? Int else { return nil }
        self.id = id
        name = d["name"] as? String ?? ""
        symbol = d["symbol"] as? String ?? "music.note"
        score = d["score"] as? Int ?? 0
    }
}

struct GuessSongBoardState {
    var base = RoundBoardState()
    var word = ""
    var hint: String? = nil
    /// What the hint is ("English", the word's meaning); empty for a deck
    /// without hints. Older servers send none: English.
    var hintLabel = "English"
    var isTeamMode = false
    var activeTeam: GTSTeam? = nil
    var teams: [GTSTeam] = []
    var judgeName: String? = nil
    var outcome: String? = nil
    var answers: [String] = []
    var humor = ""
    var filler = ""

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        word = d["word"]?.value as? String ?? ""
        hint = d["hint"]?.value as? String
        hintLabel = d["hintLabel"]?.value as? String ?? "English"
        isTeamMode = (d["mode"]?.value as? String) == "teams"
        activeTeam = GTSTeam(d["activeTeam"]?.value)
        teams = (d["teams"]?.value as? [Any] ?? []).compactMap { GTSTeam($0) }
        judgeName = d["judgeName"]?.value as? String
        outcome = d["outcome"]?.value as? String
        answers = (d["answers"]?.value as? [Any] ?? []).compactMap { $0 as? String }
        humor = d["humor"]?.value as? String ?? ""
        filler = d["filler"]?.value as? String ?? ""
    }

    /// Changes once per verdict, so the joke is read aloud once per round.
    var verdictKey: String {
        guard let outcome else { return "" }
        return "\(base.round)-\(outcome)"
    }
}

struct TVGuessTheSongBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: GuessSongBoardState()) { $0.update(from: $1) }
    @StateObject private var voice = TVVoiceHost()

    private var state: GuessSongBoardState { vm.state }
    private var phase: String { state.base.phase }
    private var guessed: Bool { state.outcome == "guessed" }

    private var phaseLabel: String {
        if state.isTeamMode, let team = state.activeTeam { return "\(team.name) is up" }
        return "everyone guesses"
    }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Guess the Song",
                          round: state.base.round, totalRounds: state.base.totalRounds,
                          secondsLeft: phase == "reveal" ? 0 : state.base.secondsLeft,
                          phaseLabel: phaseLabel)
            Spacer(minLength: 12)
            if phase == "reveal" { reveal } else { wordView }
            Spacer(minLength: 12)
            teamStrip
        }
        .onAppear { vm.bind(roomCode: room.code) }
        .onChange(of: state.word) { _, word in
            guard !word.isEmpty, phase == "guess" else { return }
            // A Hindi or Telugu word is said the way a native speaker would.
            voice.speak("Your word is \(word).", style: state.hintLabel.isEmpty ? "quiz" : "indian")
        }
        .onChange(of: state.verdictKey) { _, key in
            guard !key.isEmpty, !state.humor.isEmpty else { return }
            voice.speak((guessed ? "Good job! " : "Not guessed. ") + state.humor,
                        style: guessed ? "playful" : "roast")
        }
    }

    private var wordView: some View {
        VStack(spacing: 22) {
            Text("Name a song with…")
                .font(ShellTheme.display(38, weight: .bold))
                .foregroundStyle(Color.white.opacity(0.8))
            Text(state.word)
                .font(ShellTheme.display(200, weight: .black))
                .foregroundStyle(RumpusLook.accent)
                .lineLimit(1).minimumScaleFactor(0.3)
                .id(state.word)
                .tvStaggeredAppear(index: 0)
                .padding(.horizontal, 100)
            Text(state.hintLabel.isEmpty ? "The word in the title, or in the scene"
                 : "A song with the word, its meaning, or the word in the scene")
                .font(.system(size: 26, weight: .medium, design: .rounded))
                .foregroundStyle(Color.white.opacity(0.55))
            if let hint = state.hint {
                Text("\(state.hintLabel.isEmpty ? "Hint" : state.hintLabel): \(hint)")
                    .font(.system(size: 40, weight: .heavy, design: .rounded))
                    .foregroundStyle(RumpusLook.accent)
            }
            if phase == "verdict" {
                Text("Time is up! Waiting for the judge...")
                    .font(.system(size: 36, weight: .semibold, design: .rounded))
                    .foregroundStyle(Color.white)
            } else if let judge = state.judgeName {
                Text("\(judge) is judging")
                    .font(.system(size: 26, weight: .medium, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.45))
            }
        }
    }

    private var reveal: some View {
        VStack(spacing: 24) {
            Text(state.word)
                .font(.system(size: 54, weight: .heavy, design: .rounded))
                .foregroundStyle(Color.white.opacity(0.6))
            if guessed {
                TVRumpoMoment(art: .guessSong, headline: "Good job!", celebrate: true)
            } else {
                Label("Not guessed", systemImage: "xmark.circle.fill")
                    .font(.system(size: 84, weight: .heavy, design: .rounded))
                    .foregroundStyle(ShellTheme.red)
                if !state.answers.isEmpty {
                    VStack(spacing: 10) {
                        Text("It could have been")
                            .font(ShellTheme.display(28, weight: .bold))
                            .foregroundStyle(Color.white.opacity(0.75))
                        ForEach(state.answers, id: \.self) { song in
                            Text(song)
                                .font(.system(size: 38, weight: .semibold, design: .rounded))
                                .foregroundStyle(Color.white)
                                .lineLimit(1).minimumScaleFactor(0.6)
                        }
                    }
                }
            }
            Text(state.humor)
                .font(.system(size: 34, weight: .medium, design: .rounded))
                .foregroundStyle(RumpusLook.accent)
                .multilineTextAlignment(.center)
                .padding(.horizontal, 160)
            if !state.filler.isEmpty {
                Text(state.filler)
                    .font(.system(size: 24, weight: .regular, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.5))
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 200)
            }
        }
    }

    private var teamStrip: some View {
        HStack(spacing: 24) {
            ForEach(state.teams) { team in
                HStack(spacing: 12) {
                    Image(systemName: team.symbol)
                        .font(.system(size: 28, weight: .bold, design: .rounded))
                        .foregroundStyle(Color.white)
                    Text(team.name)
                        .font(.system(size: 28, weight: .semibold, design: .rounded))
                        .foregroundStyle(Color.white)
                    Text("\(team.score)")
                        .font(.system(size: 34, weight: .heavy, design: .rounded))
                        .foregroundStyle(RumpusLook.accent)
                }
                .padding(.horizontal, 24).padding(.vertical, 12)
                .tvPanel(lit: team.id == state.activeTeam?.id)
            }
        }
        .padding(.bottom, 30)
    }
}
