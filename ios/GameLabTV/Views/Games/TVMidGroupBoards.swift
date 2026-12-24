import SwiftUI

/// Boards for the mid-group deduction and negotiation games.

// MARK: - Cipher Grid

struct CipherGridState {
    var words: [String] = []
    var revealed: [Int: String] = [:]        // index -> colour, revealed only
    var turn = "red"
    var clue = (word: "", count: 0)
    var guessesLeft = 0
    var redLeft = 0
    var blueLeft = 0
    var winner: String? = nil
    var spymasters: [String: String] = [:]
    var players: [BoardPlayer] = []

    mutating func update(from d: [String: AnyCodable]) {
        words = (d["words"]?.value as? [Any] ?? []).compactMap { $0 as? String }
        if let v = d["turn"]?.value as? String { turn = v }
        if let c = d["clue"]?.value as? [String: Any] {
            clue = (c["word"] as? String ?? "", c["count"] as? Int ?? 0)
        }
        if let v = d["guessesLeft"]?.value as? Int { guessesLeft = v }
        if let v = d["redLeft"]?.value as? Int { redLeft = v }
        if let v = d["blueLeft"]?.value as? Int { blueLeft = v }
        winner = d["winner"]?.value as? String
        if let m = d["spymasterNames"]?.value as? [String: Any] {
            spymasters = m.compactMapValues { $0 as? String }
        }
        // Only revealed tiles carry a colour; the key itself is never sent here.
        revealed = [:]
        for item in (d["revealed"]?.value as? [Any] ?? []) {
            if let r = item as? [String: Any],
               let i = r["index"] as? Int, let c = r["colour"] as? String {
                revealed[i] = c
            }
        }
        players = BoardPlayer.list(from: d["players"]?.value)
    }
}

struct TVCipherGridBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: CipherGridState()) { $0.update(from: $1) }

    private func tileColor(_ index: Int) -> Color {
        switch vm.state.revealed[index] {
        case "red":      return TVTheme.red
        case "blue":     return TVTheme.blue
        // The bystander card's tan card stock, matching the phone's key.
        case "neutral":  return Color(hex: "8d7f6d")
        case "assassin": return .black
        default:         return RumpusLook.sceneTop
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 30) {
                TVBoardTitle(title: "Cipher Grid",
                             detail: vm.state.turn == "red" ? "Red team's turn" : "Blue team's turn",
                             pulse: vm.state.revealed.count)
                Spacer()
                teamPill("Red", left: vm.state.redLeft, color: TVTheme.red,
                         active: vm.state.turn == "red")
                VStack(spacing: 2) {
                    Text(vm.state.clue.word.isEmpty ? "Waiting for a clue"
                         : "\(vm.state.clue.word.uppercased())  \(vm.state.clue.count)")
                        .font(ShellTheme.display(vm.state.clue.word.isEmpty ? 30 : 48, weight: .black))
                        .foregroundStyle(vm.state.clue.word.isEmpty ? Color.white.opacity(0.6) : RumpusLook.accent)
                        .lineLimit(1).minimumScaleFactor(0.5)
                    if vm.state.guessesLeft > 0 {
                        Text("\(vm.state.guessesLeft) guesses left")
                            .font(ShellTheme.display(24, weight: .bold)).foregroundStyle(Color.white.opacity(0.75))
                    }
                }
                .frame(minWidth: 360)
                teamPill("Blue", left: vm.state.blueLeft, color: TVTheme.blue,
                         active: vm.state.turn == "blue")
            }
            .padding(.horizontal, 60).padding(.top, 40)

            Spacer()

            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 12), count: 5),
                      spacing: 12) {
                ForEach(Array(vm.state.words.enumerated()), id: \.offset) { idx, word in
                    Text(word)
                        .font(ShellTheme.display(30, weight: .black))
                        .foregroundStyle(Color.white)
                        .lineLimit(1).minimumScaleFactor(0.6)
                        .padding(.horizontal, 12)
                        .frame(maxWidth: .infinity).frame(height: 112)
                        .background {
                            // A chunky tile that sinks flat once it is turned.
                            let shape = RoundedRectangle(cornerRadius: ShellTheme.chipRadius, style: .continuous)
                            ZStack {
                                shape.fill(tileColor(idx)).overlay { shape.fill(Color.black.opacity(0.4)) }
                                    .offset(y: vm.state.revealed[idx] == nil ? 7 : 0)
                                shape.fill(tileColor(idx))
                                shape.strokeBorder(Color.white.opacity(0.16), lineWidth: 1.5)
                            }
                        }
                        .rotation3DEffect(.degrees(vm.state.revealed[idx] == nil ? 0 : 360), axis: (x: 1, y: 0, z: 0),
                                          perspective: 0.4)
                        .animation(.spring(response: 0.6, dampingFraction: 0.75), value: vm.state.revealed[idx])
                }
            }
            .padding(.horizontal, 90)

            if let winner = vm.state.winner {
                TVAccentPill(text: winner == "red" ? "Red team wins" : "Blue team wins", symbol: "crown.fill", size: 40)
                    .padding(.top, 24)
            }

            Spacer()
            HStack(spacing: 40) {
                ForEach(["red", "blue"], id: \.self) { team in
                    if let name = vm.state.spymasters[team] {
                        Text("\(team == "red" ? "Red" : "Blue") spymaster: \(name)")
                            .font(.system(.headline, design: .rounded)).foregroundStyle(Color.white.opacity(0.55))
                    }
                }
            }
            .padding(.bottom, 40)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }

    private func teamPill(_ title: String, left: Int, color: Color, active: Bool) -> some View {
        VStack(spacing: 4) {
            Text(title).font(ShellTheme.display(24, weight: .bold)).foregroundStyle(Color.white.opacity(0.85))
            TVPopNumber(value: left, size: 48)
        }
        .frame(width: 150).padding(.vertical, 10)
        .background(RoundedRectangle(cornerRadius: ShellTheme.buttonRadius, style: .continuous)
            .fill(color.opacity(active ? 1 : 0.45)))
        .overlay(RoundedRectangle(cornerRadius: ShellTheme.buttonRadius, style: .continuous)
            .strokeBorder(RumpusLook.accent, lineWidth: active ? 4 : 0))
        .scaleEffect(active ? 1.06 : 1)
        .animation(.spring(response: 0.4, dampingFraction: 0.65), value: active)
    }
}

// MARK: - Odd One Out

struct OddOneOutState {
    var phase = "question"
    var round = 0
    var totalRounds = 0
    var secondsLeft = 0
    var voted: Set<String> = []
    var tally: [(name: String, votes: Int)] = []
    var location: String? = nil
    var spyName: String? = nil
    var winner: String? = nil
    var voteCalls = 0
    var voteCallsNeeded = 0
    var players: [BoardPlayer] = []

    mutating func update(from d: [String: AnyCodable]) {
        if let v = d["phase"]?.value as? String { phase = v }
        if let v = d["round"]?.value as? Int { round = v }
        if let v = d["totalRounds"]?.value as? Int { totalRounds = v }
        if let v = d["secondsLeft"]?.value as? Int { secondsLeft = v }
        if let v = d["votedPlayerIDs"]?.value as? [Any] {
            voted = Set(v.compactMap { $0 as? String })
        }
        location = d["location"]?.value as? String
        spyName = d["spyName"]?.value as? String
        voteCalls = d["voteCalls"]?.value as? Int ?? 0
        voteCallsNeeded = d["voteCallsNeeded"]?.value as? Int ?? 0
        winner = d["winner"]?.value as? String
        tally = (d["tally"]?.value as? [Any] ?? []).compactMap {
            guard let t = $0 as? [String: Any] else { return nil }
            return (t["name"] as? String ?? "", t["votes"] as? Int ?? 0)
        }
        players = BoardPlayer.list(from: d["players"]?.value)
    }
}

struct TVOddOneOutBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: OddOneOutState()) { $0.update(from: $1) }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Odd One Out",
                          round: vm.state.round, totalRounds: vm.state.totalRounds,
                          secondsLeft: vm.state.secondsLeft,
                          phaseLabel: vm.state.phase == "question" ? "ask questions"
                                    : vm.state.phase == "vote" ? "vote" : "reveal")
            Spacer()
            if let location = vm.state.location {
                // Revealed only once the round is over.
                VStack(spacing: 26) {
                    TVRumpoMoment(art: vm.state.winner == "spy" ? .spy : .crown,
                                  headline: vm.state.winner == "spy" ? "The spy wins" : "Players win",
                                  detail: vm.state.spyName.map { "The spy was \($0)" },
                                  celebrate: true)
                    Text("The location was \(location)")
                        .font(ShellTheme.display(38, weight: .black))
                        .foregroundStyle(Color.white)
                        .padding(.horizontal, 40).padding(.vertical, 18)
                        .tvPanel()
                }
            } else if vm.state.phase == "vote" {
                VStack(spacing: 14) {
                    Text("Who is the spy?").font(ShellTheme.display(72, weight: .black))
                        .foregroundStyle(Color.white).padding(.bottom, 10)
                    ForEach(Array(vm.state.tally.enumerated()), id: \.offset) { _, t in
                        HStack {
                            Text(t.name).font(.system(.title2, design: .rounded)).foregroundStyle(Color.white)
                            Spacer()
                            HStack(spacing: 6) {
                                ForEach(0..<max(0, t.votes), id: \.self) { _ in
                                    Circle().fill(RumpusLook.accent).frame(width: 22, height: 22)
                                        .transition(.scale)
                                }
                            }
                        }
                        .padding(.horizontal, 28).padding(.vertical, 14)
                        .tvPanel()
                    }
                }
                .padding(.horizontal, 250)
            } else {
                VStack(spacing: 26) {
                    TVRumpoMoment(art: .spy, headline: "Question each other",
                                  detail: "Everyone knows the location, except one of you", color: .white)
                    if vm.state.voteCalls > 0 {
                        TVAccentPill(text: "\(vm.state.voteCalls) of \(vm.state.voteCallsNeeded) want to vote",
                                     symbol: "hand.raised.fill", size: 34)
                            .transition(.scale.combined(with: .opacity))
                    }
                }
                .animation(.spring(response: 0.4, dampingFraction: 0.65), value: vm.state.voteCalls)
            }
            Spacer()
            TVScoreStrip(players: vm.state.players, highlight: vm.state.voted)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }
}

// MARK: - Sealed Auction

struct AuctionState {
    var base = RoundBoardState()
    var lotName = ""
    var lotValue = 0
    var power: String? = nil
    var bids: [(name: String, amount: Int)] = []
    var winnerName: String? = nil
    var tied = false
    var effect: String? = nil
    var doubled = false
    var budgets: [(name: String, budget: Int)] = []

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        if let v = d["lotName"]?.value as? String { lotName = v }
        if let v = d["lotValue"]?.value as? Int { lotValue = v }
        power = d["power"]?.value as? String
        budgets = (d["budgets"]?.value as? [Any] ?? []).compactMap {
            guard let b = $0 as? [String: Any] else { return nil }
            return (b["name"] as? String ?? "", b["budget"] as? Int ?? 0)
        }
        if let r = d["result"]?.value as? [String: Any], !r.isEmpty {
            winnerName = r["winnerName"] as? String
            tied = r["tied"] as? Bool ?? false
            effect = r["effect"] as? String
            doubled = r["doubled"] as? Bool ?? false
            var list: [(name: String, amount: Int)] = (r["bids"] as? [Any] ?? []).compactMap {
                guard let b = $0 as? [String: Any] else { return nil }
                return (b["name"] as? String ?? "", b["amount"] as? Int ?? 0)
            }
            // Older servers sent highest first; the reveal always runs lowest first.
            if (r["order"] as? String) != "ascending" { list.reverse() }
            bids = list
        } else {
            bids = []; winnerName = nil; tied = false; effect = nil; doubled = false
        }
    }
}

struct TVSealedAuctionBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: AuctionState()) { $0.update(from: $1) }
    /// How many bids the reveal has shown so far, lowest first.
    @State private var shown = 0
    @State private var revealTask: Task<Void, Never>? = nil

    private var allShown: Bool { shown >= vm.state.bids.count }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Sealed Auction",
                          round: vm.state.base.round, totalRounds: vm.state.base.totalRounds,
                          secondsLeft: vm.state.base.secondsLeft,
                          phaseLabel: vm.state.base.phase == "bid" ? "bids are sealed" : "reveal")
            Spacer()
            VStack(spacing: 26) {
                VStack(spacing: 8) {
                    if vm.state.power != nil {
                        Text("Power lot")
                            .font(ShellTheme.display(28, weight: .bold))
                            .foregroundStyle(Color.white.opacity(0.75))
                    }
                    Text(vm.state.lotName).font(ShellTheme.display(68, weight: .black))
                        .foregroundStyle(Color.white).multilineTextAlignment(.center)
                        .lineLimit(2).minimumScaleFactor(0.6)
                    TVAccentPill(text: "Worth \(vm.state.lotValue * 10) points")
                }
                .padding(.horizontal, 70).padding(.vertical, 30)
                .tvPanel(radius: ShellTheme.cardRadius)
                .id(vm.state.lotName)
                .tvStaggeredAppear(index: 0)

                if vm.state.base.phase == "bid" {
                    TVWaitingRow(players: vm.state.base.players.map { ($0.id, $0.name) },
                                 done: vm.state.base.submitted, verb: "have bid")
                } else {
                    VStack(spacing: 10) {
                        ForEach(Array(vm.state.bids.prefix(shown).enumerated()), id: \.offset) { i, b in
                            let isTop = allShown && i == vm.state.bids.count - 1 && !vm.state.tied
                            HStack {
                                Text(b.name).font(.system(.title3, design: .rounded)).foregroundStyle(Color.white)
                                Spacer()
                                Text("\(b.amount)").font(.system(.title2, design: .rounded, weight: .bold))
                                    .foregroundStyle(isTop ? RumpusLook.accent : Color.white.opacity(0.75))
                            }
                            .padding(.horizontal, 28).padding(.vertical, 12)
                            .tvPanel(lit: isTop)
                            .transition(.move(edge: .bottom).combined(with: .opacity))
                        }
                        if allShown {
                            if vm.state.tied {
                                Text("Tied, so nobody wins the lot")
                                    .font(.system(.title3, design: .rounded)).foregroundStyle(TVTheme.orange)
                            } else if let w = vm.state.winnerName {
                                Text(vm.state.doubled ? "\(w) wins, and it scores double!" : "\(w) wins the lot!")
                                    .font(ShellTheme.display(44, weight: .black)).foregroundStyle(RumpusLook.accent)
                            }
                            if let effect = vm.state.effect {
                                Text(effect)
                                    .font(.system(.title3, design: .rounded, weight: .semibold)).foregroundStyle(TVTheme.orange)
                            }
                        } else {
                            Text("Next bid…")
                                .font(ShellTheme.display(28, weight: .bold)).foregroundStyle(Color.white.opacity(0.6))
                        }
                    }
                    .padding(.horizontal, 260)
                    .animation(.spring(response: 0.4, dampingFraction: 0.8), value: shown)
                }
            }
            Spacer()
            TVScoreStrip(players: vm.state.base.players, highlight: vm.state.base.submitted)
        }
        .onAppear { vm.bind(roomCode: room.code) }
        .onChange(of: vm.state.bids.count) { _, count in startReveal(count) }
        .onDisappear { revealTask?.cancel() }
    }

    /// One bid every second, lowest first, so the room hears the winner last.
    private func startReveal(_ count: Int) {
        revealTask?.cancel()
        shown = 0
        guard count > 0 else { return }
        revealTask = Task { @MainActor in
            for i in 1...count {
                try? await Task.sleep(nanoseconds: i == count ? 1_500_000_000 : 900_000_000)
                if Task.isCancelled { return }
                shown = i
            }
        }
    }
}

// MARK: - Spectrum

struct WavelengthState {
    var base = RoundBoardState()
    var leftLabel = ""
    var rightLabel = ""
    var clue = ""
    var dial: Int? = nil
    var target: Int? = nil
    var points: Int? = nil
    var psychicName = ""
    var callsIn = 0
    var callSide: String? = nil
    var callRight: [String] = []

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        if let v = d["leftLabel"]?.value as? String { leftLabel = v }
        if let v = d["rightLabel"]?.value as? String { rightLabel = v }
        if let v = d["clue"]?.value as? String { clue = v }
        if let v = d["psychicName"]?.value as? String { psychicName = v }
        dial = d["dial"]?.value as? Int
        target = d["target"]?.value as? Int
        points = d["pointsAwarded"]?.value as? Int
        callsIn = d["callsIn"]?.value as? Int ?? 0
        if let r = d["callResult"]?.value as? [String: Any] {
            callSide = r["side"] as? String
            callRight = r["right"] as? [String] ?? []
        } else {
            callSide = nil; callRight = []
        }
    }
}

struct TVWavelengthBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: WavelengthState()) { $0.update(from: $1) }

    private let width: CGFloat = 1100

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Spectrum",
                          round: vm.state.base.round, totalRounds: vm.state.base.totalRounds,
                          secondsLeft: vm.state.base.secondsLeft,
                          phaseLabel: "\(vm.state.psychicName) is the psychic")
            Spacer()
            VStack(spacing: 34) {
                Text(vm.state.clue.isEmpty ? "Waiting for a clue…" : "“\(vm.state.clue)”")
                    .font(ShellTheme.display(vm.state.clue.isEmpty ? 52 : 84, weight: .black))
                    .foregroundStyle(vm.state.clue.isEmpty ? Color.white.opacity(0.5) : Color.white)
                    .lineLimit(1).minimumScaleFactor(0.5)

                ZStack(alignment: .leading) {
                    LinearGradient(colors: [TVTheme.blue, RumpusLook.sceneGlow, TVTheme.pink],
                                   startPoint: .leading, endPoint: .trailing)
                        .frame(width: width, height: 72)
                        .clipShape(Capsule())

                    // The target band appears only at reveal.
                    if let target = vm.state.target {
                        Capsule().fill(RumpusLook.accent)
                            .frame(width: 64, height: 92)
                            .offset(x: width * CGFloat(target) / 100 - 32, y: 0)
                            .transition(.scale)
                    }
                    if let dial = vm.state.dial {
                        Capsule().fill(Color.white)
                            .frame(width: 14, height: 112)
                            .overlay { Capsule().strokeBorder(RumpusLook.ink, lineWidth: 3) }
                            .offset(x: width * CGFloat(dial) / 100 - 7, y: 0)
                            .animation(.spring(response: 0.35, dampingFraction: 0.7), value: dial)
                    }
                }
                .frame(width: width, height: 116)

                HStack {
                    Text(vm.state.leftLabel).font(ShellTheme.display(40, weight: .black)).foregroundStyle(Color.white)
                    Spacer()
                    Text(vm.state.rightLabel).font(ShellTheme.display(40, weight: .black)).foregroundStyle(Color.white)
                }
                .frame(width: width)

                if vm.state.base.phase == "call" {
                    Text("Left or right of the dial? Call it on your phone  ·  \(vm.state.callsIn) in")
                        .font(.system(.title2, design: .rounded, weight: .bold))
                        .foregroundStyle(RumpusLook.accent)
                }

                if let points = vm.state.points {
                    Text(points > 0 ? "+\(points)" : "Missed")
                        .font(ShellTheme.display(84, weight: .black))
                        .foregroundStyle(points > 0 ? RumpusLook.accent : Color.white.opacity(0.6))
                    if let side = vm.state.callSide {
                        Text(vm.state.callRight.isEmpty ? "Nobody called \(side)"
                             : "\(vm.state.callRight.joined(separator: ", ")) called \(side): +100")
                            .font(.system(.title3, design: .rounded, weight: .semibold))
                            .foregroundStyle(vm.state.callRight.isEmpty ? Color.white.opacity(0.5) : RumpusLook.accent)
                    }
                }
            }
            Spacer()
            TVScoreStrip(players: vm.state.base.players, highlight: vm.state.base.submitted)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }
}

// MARK: - Bollywood Charades

struct CharadesState {
    var base = RoundBoardState()
    var actorName = ""
    var title: String? = nil
    var correctNames: [String] = []

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        if let v = d["actorName"]?.value as? String { actorName = v }
        title = d["title"]?.value as? String
        correctNames = (d["correctNames"]?.value as? [Any] ?? []).compactMap { $0 as? String }
    }
}

struct TVBollywoodCharadesBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: CharadesState()) { $0.update(from: $1) }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Bollywood Charades",
                          round: vm.state.base.round, totalRounds: vm.state.base.totalRounds,
                          secondsLeft: vm.state.base.secondsLeft,
                          phaseLabel: "\(vm.state.actorName) is acting")
            Spacer()
            VStack(spacing: 26) {
                if let title = vm.state.title {
                    TVRumpoMoment(art: .headsUp, headline: title, detail: "That was the film")
                } else {
                    TVRumpoMoment(art: .headsUp, headline: "Act it out, no words!",
                                  detail: "Only \(vm.state.actorName) knows the film", color: .white)
                }

                if !vm.state.correctNames.isEmpty {
                    VStack(spacing: 8) {
                        Text("Got it").font(ShellTheme.display(26, weight: .bold))
                            .foregroundStyle(Color.white.opacity(0.75))
                        HStack(spacing: 12) {
                            ForEach(vm.state.correctNames, id: \.self) { name in
                                TVAccentPill(text: name, symbol: "checkmark", size: 26)
                                    .transition(.scale.combined(with: .opacity))
                            }
                        }
                    }
                }
            }
            Spacer()
            TVScoreStrip(players: vm.state.base.players, highlight: vm.state.base.submitted)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }
}
