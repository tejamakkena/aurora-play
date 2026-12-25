import SwiftUI

/// Boards for the party and mid-group games.
///
/// Each one renders only what the whole room may see. Anything secret — a
/// colour key, a hidden target, a spy's identity — arrives on phones through
/// `private_state` and deliberately never reaches these views.

// MARK: - Shared chrome

/// Rumpo playing this game, its name, what is happening, the round and the
/// clock. Used by every round-based board.
struct TVRoundHeader: View {
    let title: String
    let round: Int
    let totalRounds: Int
    let secondsLeft: Int
    var phaseLabel: String? = nil

    var body: some View {
        HStack(alignment: .center, spacing: 24) {
            TVBoardTitle(title: title, detail: phaseLabel, pulse: round)
            Spacer(minLength: 20)
            if totalRounds > 0 {
                TVRoundPill(round: round, total: totalRounds)
            }
            if secondsLeft > 0 {
                TVBoardClock(secondsLeft: secondsLeft)
                    .transition(.scale.combined(with: .opacity))
            }
        }
        .frame(minHeight: 92)
        .padding(.horizontal, 60).padding(.top, 40)
    }
}

/// A scoreboard strip, leader first. Used by every round-based board.
struct TVScoreStrip: View {
    let players: [BoardPlayer]
    var highlight: Set<String> = []

    var body: some View {
        let sorted: [BoardPlayer] = players.sorted { $0.score > $1.score }
        let hidden: Int = max(0, sorted.count - Self.maxShown)
        let best: Int = sorted.first?.score ?? 0
        HStack(spacing: 14) {
            ForEach(sorted.prefix(Self.maxShown)) { p in
                TVScorePod(id: p.id, name: p.name, score: p.score,
                           leads: best > 0 && p.score == best,
                           done: highlight.contains(p.id))
            }
            if hidden > 0 {
                Text("+\(hidden) more")
                    .font(ShellTheme.display(24, weight: .bold))
                    .foregroundStyle(Color.white.opacity(0.7))
                    .padding(.horizontal, 10)
            }
        }
        .animation(.spring(response: 0.5, dampingFraction: 0.75), value: sorted.map(\.id))
        .frame(maxWidth: .infinity)
        .padding(.horizontal, 40)
        .padding(.bottom, 34)
    }

    /// The leaders a TV width can show; the rest become "+N more".
    static let maxShown = 6
}

/// A player row as it appears inside `boardState`.
struct BoardPlayer: Identifiable, Equatable {
    let id: String
    let name: String
    var score: Int = 0
    var extra: String? = nil

    static func list(from value: Any?) -> [BoardPlayer] {
        guard let raw = value as? [Any] else { return [] }
        return raw.compactMap { item in
            guard let d = item as? [String: Any],
                  let id = d["id"] as? String ?? d["playerID"] as? String
            else { return nil }
            return BoardPlayer(id: id,
                               name: d["name"] as? String ?? "Player",
                               score: d["score"] as? Int ?? 0)
        }
    }
}

/// Boilerplate every round-based board shares.
struct RoundBoardState {
    var round = 0
    var totalRounds = 0
    var phase = ""
    var secondsLeft = 0
    var submitted: Set<String> = []
    var players: [BoardPlayer] = []

    mutating func updateBase(from data: [String: AnyCodable]) {
        if let v = data["round"]?.value as? Int        { round = v }
        if let v = data["totalRounds"]?.value as? Int  { totalRounds = v }
        if let v = data["phase"]?.value as? String     { phase = v }
        if let v = data["secondsLeft"]?.value as? Int  { secondsLeft = v }
        if let v = data["submittedPlayerIDs"]?.value as? [Any] {
            submitted = Set(v.compactMap { $0 as? String })
        }
        players = BoardPlayer.list(from: data["players"]?.value)
    }
}

/// Every board here binds the same way; this removes 19 copies of the closure.
@MainActor
class TVBoardModel<S>: ObservableObject {
    @Published var state: S
    private let socket = GameSocketManager.shared
    private let apply: (inout S, [String: AnyCodable]) -> Void

    init(initial: S, apply: @escaping (inout S, [String: AnyCodable]) -> Void) {
        self.state = initial
        self.apply = apply
    }

    func bind(roomCode: String) {
        socket.on(.gameState) { [weak self] (r: GameStateResponse) in
            guard let self, r.roomCode == roomCode else { return }
            self.apply(&self.state, r.boardState)
        }
        #if DEBUG
        if let demo = DemoState.state { apply(&state, demo) }
        #endif
    }
}

// MARK: - Bluff It

struct BluffState {
    var base = RoundBoardState()
    var prompt = ""
    var options: [String] = []
    var truth: String? = nil
    var truthIndex: Int? = nil
    var owners: [(index: Int, name: String)] = []

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        if let v = d["prompt"]?.value as? String { prompt = v }
        truth = d["truth"]?.value as? String
        truthIndex = d["truthIndex"]?.value as? Int
        options = (d["options"]?.value as? [Any] ?? []).compactMap {
            ($0 as? [String: Any])?["text"] as? String
        }
        owners = (d["optionOwners"]?.value as? [Any] ?? []).compactMap {
            guard let o = $0 as? [String: Any], let i = o["index"] as? Int else { return nil }
            return (i, o["ownerName"] as? String ?? "")
        }
    }
}

struct TVBluffItBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: BluffState()) { $0.update(from: $1) }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Bluff It",
                          round: vm.state.base.round, totalRounds: vm.state.base.totalRounds,
                          secondsLeft: vm.state.base.secondsLeft,
                          phaseLabel: vm.state.base.phase == "write" ? "write a lie"
                                    : vm.state.base.phase == "pick" ? "find the truth" : "reveal")
            Spacer()
            VStack(spacing: 34) {
                // The reveal view carries the prompt as its own headline.
                if vm.state.base.phase != "reveal" {
                    PartyPromptCard(text: vm.state.prompt)
                }

                if vm.state.base.phase == "write" {
                    PartySubmissionTracker(players: vm.state.base.players,
                                           submitted: vm.state.base.submitted,
                                           verb: "have written")
                } else if vm.state.base.phase == "reveal" {
                    stagedReveal
                } else {
                    optionsGrid
                }
            }
            Spacer()
            TVScoreStrip(players: vm.state.base.players, highlight: vm.state.base.submitted)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }

    /// The answers to pick from, dealt in one by one as lettered glass cards.
    private var optionsGrid: some View {
        LazyVGrid(columns: [GridItem(.flexible(), spacing: 22), GridItem(.flexible(), spacing: 22)],
                  spacing: 22) {
            ForEach(Array(vm.state.options.enumerated()), id: \.offset) { idx, text in
                BluffOptionCard(index: idx, text: text)
                    .tvStaggeredAppear(index: idx, step: 0.1)
            }
        }
        .padding(.horizontal, 120)
        .id("options-\(vm.state.base.round)-\(vm.state.prompt)")
    }

    /// The staged big-screen reveal: each lie appears one by one with its
    /// author, then the truth gets the spotlight.
    private var stagedReveal: some View {
        let rows = vm.state.options.enumerated().compactMap { idx, text -> TVRevealRow? in
            guard idx != vm.state.truthIndex,
                  let owner = vm.state.owners.first(where: { $0.index == idx })
            else { return nil }
            return TVRevealRow(id: "opt-\(idx)", name: owner.name, detail: text)
        }
        let spotlight: TVRevealSpotlight? = {
            guard let truth = vm.state.truth, !truth.isEmpty else { return nil }
            return TVRevealSpotlight(title: "The truth", name: truth)
        }()
        return TVRevealBoardView(
            roundKey: "bluff-\(vm.state.base.round)-\(vm.state.prompt)",
            headline: vm.state.prompt,
            rows: rows,
            spotlight: spotlight,
            emptyMessage: "Nobody wrote a lie this round")
    }
}

// MARK: - Last Tap Standing

struct LastTapState {
    struct Result: Identifiable {
        let id: String
        let name: String
        let detail: String
        let lives: Int
        let out: Bool
        let falseStart: Bool
    }

    var phase = "arming"
    var round = 0
    var kind = "reaction"
    var title = ""
    var howTo = ""
    var targetName = ""
    var targetHex = ""
    var secondsLeft = 0.0
    var introSeconds = 0.0
    var aliveCount = 0
    var alive: Set<String> = []
    var eliminated: Set<String> = []
    var progress: [String: Double] = [:]
    var lives: [String: Int] = [:]
    var maxLives = 2
    var results: [Result] = []
    var players: [BoardPlayer] = []
    var winner: String? = nil

    private static func number(_ value: Any?) -> Double? {
        if let v = value as? Double { return v }
        if let v = value as? Int { return Double(v) }
        return nil
    }

    mutating func update(from d: [String: AnyCodable]) {
        if let v = d["phase"]?.value as? String { phase = v }
        if let v = d["round"]?.value as? Int { round = v }
        if let v = d["kind"]?.value as? String { kind = v }
        if let v = d["title"]?.value as? String { title = v }
        if let v = d["howTo"]?.value as? String { howTo = v }
        if let v = d["maxLives"]?.value as? Int { maxLives = v }
        if let t = d["target"]?.value as? [String: Any] {
            targetName = t["name"] as? String ?? ""
            targetHex = t["hex"] as? String ?? ""
        } else {
            targetName = ""
            targetHex = ""
        }
        secondsLeft = LastTapState.number(d["secondsLeft"]?.value) ?? 0
        introSeconds = LastTapState.number(d["introSeconds"]?.value) ?? 0
        if let v = d["aliveCount"]?.value as? Int { aliveCount = v }
        if let v = d["alivePlayerIDs"]?.value as? [Any] {
            alive = Set(v.compactMap { $0 as? String })
        }
        eliminated = Set((d["eliminatedPlayerIDs"]?.value as? [Any] ?? []).compactMap { $0 as? String })
        winner = d["winner"]?.value as? String
        players = BoardPlayer.list(from: d["players"]?.value)
        var livesNow: [String: Int] = [:]
        for raw in d["players"]?.value as? [Any] ?? [] {
            if let p = raw as? [String: Any], let id = p["id"] as? String {
                livesNow[id] = p["lives"] as? Int ?? 0
            }
        }
        lives = livesNow
        var bars: [String: Double] = [:]
        for (key, value) in d["progress"]?.value as? [String: Any] ?? [:] {
            bars[key] = LastTapState.number(value) ?? 0
        }
        progress = bars
        let gone = eliminated
        results = (d["results"]?.value as? [Any] ?? []).compactMap {
            guard let r = $0 as? [String: Any], let id = r["playerID"] as? String else { return nil }
            return Result(id: id,
                          name: r["name"] as? String ?? "",
                          detail: r["detail"] as? String ?? "",
                          lives: r["lives"] as? Int ?? 0,
                          out: gone.contains(id),
                          falseStart: r["falseStart"] as? Bool ?? false)
        }
    }
}

struct TVLastTapBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: LastTapState()) { $0.update(from: $1) }

    private var isReactionGo: Bool { vm.state.kind == "reaction" && vm.state.phase == "go" }

    private var background: Color {
        if isReactionGo { return TVTheme.green }
        if vm.state.kind == "colour" && vm.state.phase == "go" && !vm.state.targetHex.isEmpty {
            return Color(hex: vm.state.targetHex)
        }
        return .clear
    }

    var body: some View {
        ZStack {
            background.ignoresSafeArea()
                .animation(.easeIn(duration: 0.05), value: vm.state.phase)

            VStack(spacing: 0) {
                TVRoundHeader(title: "Last Tap Standing",
                              round: vm.state.round, totalRounds: 0, secondsLeft: 0,
                              phaseLabel: "\(vm.state.aliveCount) still in")
                Spacer()
                content
                Spacer()
                livesStrip
            }
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }

    @ViewBuilder
    private var content: some View {
        switch vm.state.phase {
        case "arming":
            arming
        case "go":
            playing
        case "final":
            TVRumpoMoment(art: .crown,
                          headline: vm.state.players.first { $0.id == vm.state.winner }?.name ?? "Winner",
                          detail: "Last tap standing", celebrate: true)
        default:
            reveal
        }
    }

    private var arming: some View {
        VStack(spacing: 18) {
            if vm.state.kind == "reaction" {
                Text("Wait…")
                    .font(.system(size: 170, weight: .black, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.35))
                Text(vm.state.howTo)
                    .font(.system(size: 34, weight: .semibold, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.6))
            } else {
                Text("Next up")
                    .font(.system(size: 32, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.75))
                Text(vm.state.title)
                    .font(.system(size: 130, weight: .black, design: .rounded))
                    .foregroundStyle(Color.white)
                    .minimumScaleFactor(0.5).lineLimit(1)
                Text(vm.state.howTo)
                    .font(.system(size: 40, weight: .semibold, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.75))
                if vm.state.kind == "colour", !vm.state.targetName.isEmpty {
                    Text("Get ready to find \(vm.state.targetName)")
                        .font(.system(size: 30, weight: .medium, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.5))
                }
            }
        }
        .multilineTextAlignment(.center)
        .padding(.horizontal, 120)
    }

    @ViewBuilder
    private var playing: some View {
        switch vm.state.kind {
        case "reaction":
            Text("Tap!")
                .font(.system(size: 190, weight: .heavy, design: .rounded))
                .foregroundStyle(Color.black)
        case "colour":
            VStack(spacing: 10) {
                Text("TAP")
                    .font(.system(size: 44, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.9))
                Text(vm.state.targetName.uppercased())
                    .font(.system(size: 190, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white)
                    .shadow(color: .black.opacity(0.45), radius: 10)
                    .minimumScaleFactor(0.5).lineLimit(1)
                timer
            }
        default:
            VStack(spacing: 28) {
                Text(vm.state.title)
                    .font(.system(size: 92, weight: .black, design: .rounded))
                    .foregroundStyle(Color.white)
                    .minimumScaleFactor(0.5).lineLimit(1)
                progressBars
                timer
            }
        }
    }

    private var timer: some View {
        Text(String(format: "%.0f", max(0, vm.state.secondsLeft.rounded(.up))))
            .font(.system(size: 64, weight: .bold, design: .rounded))
            .foregroundStyle(Color.white.opacity(0.8))
            .monospacedDigit()
    }

    private var progressBars: some View {
        VStack(spacing: 14) {
            ForEach(vm.state.players.filter { vm.state.alive.contains($0.id) }) { p in
                HStack(spacing: 20) {
                    Text(p.name)
                        .font(.system(size: 30, weight: .semibold, design: .rounded))
                        .foregroundStyle(Color.white)
                        .frame(width: 260, alignment: .leading)
                        .lineLimit(1)
                    GeometryReader { geo in
                        ZStack(alignment: .leading) {
                            Capsule().fill(Color.white.opacity(0.12))
                            Capsule()
                                .fill(RumpusLook.accent)
                                .frame(width: max(14, geo.size.width * CGFloat(min(1, vm.state.progress[p.id] ?? 0))))
                                .animation(.easeOut(duration: 0.12), value: vm.state.progress[p.id] ?? 0)
                        }
                    }
                    .frame(height: 26)
                }
            }
        }
        .padding(.horizontal, 160)
    }

    private var reveal: some View {
        VStack(spacing: 14) {
            Text(vm.state.title)
                .font(.system(size: 56, weight: .black, design: .rounded))
                .foregroundStyle(Color.white)
            ForEach(Array(vm.state.results.prefix(8).enumerated()), id: \.offset) { i, r in
                HStack(spacing: 20) {
                    Text("\(i + 1)").font(.system(.title2, design: .rounded, weight: .bold))
                        .foregroundStyle(Color.white.opacity(0.4)).frame(width: 44)
                    Text(r.name).font(.system(.title2, design: .rounded)).foregroundStyle(Color.white)
                    Spacer()
                    if r.out {
                        Text("Out")
                            .font(.system(.headline, design: .rounded, weight: .heavy))
                            .foregroundStyle(TVTheme.red)
                    } else {
                        Text(String(repeating: "\u{2665}", count: max(0, r.lives)))
                            .font(.system(.headline, design: .rounded))
                            .foregroundStyle(TVTheme.red)
                    }
                    Text(r.detail)
                        .font(.system(.title3, design: .rounded, weight: .bold))
                        .foregroundStyle(r.falseStart || r.out ? TVTheme.red : RumpusLook.accent)
                        .frame(minWidth: 220, alignment: .trailing)
                }
                .padding(.horizontal, 30).padding(.vertical, 12)
                .tvPanel()
            }
        }
        .padding(.horizontal, 200)
    }

    /// Lives for everyone still in (hearts), so the table sees who is close
    /// to going out.
    private var livesStrip: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 14) {
                ForEach(vm.state.players) { p in
                    let alive = vm.state.alive.contains(p.id)
                    HStack(spacing: 10) {
                        Text(p.name).font(.system(.headline, design: .rounded))
                            .foregroundStyle(alive ? Color.white : Color.white.opacity(0.35))
                        Text(alive ? String(repeating: "\u{2665}", count: max(0, vm.state.lives[p.id] ?? 0)) : "out")
                            .font(.system(.subheadline, design: .rounded, weight: .bold))
                            .foregroundStyle(alive ? TVTheme.red : Color.white.opacity(0.35))
                    }
                    .padding(.horizontal, 16).padding(.vertical, 8)
                    .background(Capsule().fill(RumpusLook.sceneBottom.opacity(alive ? 0.88 : 0.4)))
                }
            }
            .padding(.horizontal, 60)
        }
        .padding(.bottom, 24)
    }
}

// MARK: - Herd

struct HerdState {
    var base = RoundBoardState()
    var prompt = ""
    var clusters: [(text: String, size: Int, names: [String])] = []

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        if let v = d["prompt"]?.value as? String { prompt = v }
        clusters = (d["clusters"]?.value as? [Any] ?? []).compactMap {
            guard let c = $0 as? [String: Any] else { return nil }
            return (c["text"] as? String ?? "", c["size"] as? Int ?? 0,
                    (c["names"] as? [Any] ?? []).compactMap { $0 as? String })
        }
    }
}

struct TVHerdBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: HerdState()) { $0.update(from: $1) }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Herd",
                          round: vm.state.base.round, totalRounds: vm.state.base.totalRounds,
                          secondsLeft: vm.state.base.secondsLeft,
                          phaseLabel: "match the majority")
            Spacer()
            VStack(spacing: 32) {
                if vm.state.base.phase == "answer" {
                    PartyPromptCard(text: vm.state.prompt)
                    PartySubmissionTracker(players: vm.state.base.players,
                                           submitted: vm.state.base.submitted,
                                           verb: "answered")
                } else {
                    // The reveal view carries the prompt as its own headline.
                    stagedReveal
                }
            }
            Spacer()
            TVScoreStrip(players: vm.state.base.players, highlight: vm.state.base.submitted)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }

    /// The staged big-screen reveal: clusters appear one by one, biggest
    /// herd first, then the biggest herd gets the spotlight.
    private var stagedReveal: some View {
        let rows = vm.state.clusters.enumerated().map { i, c in
            TVRevealRow(id: "cluster-\(i)", name: c.text,
                        detail: c.names.joined(separator: ", "),
                        sublabel: c.size == 1 ? "1 player" : "\(c.size) players",
                        isWinner: i == 0 && c.size >= 2)
        }
        let spotlight: TVRevealSpotlight? = {
            guard let top = vm.state.clusters.first, top.size >= 2 else { return nil }
            return TVRevealSpotlight(title: "Biggest herd", name: top.text,
                                     detail: "\(top.size) players thought alike")
        }()
        return TVRevealBoardView(
            roundKey: "herd-\(vm.state.base.round)-\(vm.state.prompt)",
            headline: vm.state.prompt,
            rows: rows,
            spotlight: spotlight,
            emptyMessage: "Nobody answered this round")
    }
}

// MARK: - Emoji Charades

struct EmojiMovieState {
    var base = RoundBoardState()
    var entries: [(emoji: String, owner: String, title: String?)] = []
    var composedCount = 0

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        if let v = d["composedCount"]?.value as? Int { composedCount = v }
        entries = (d["entries"]?.value as? [Any] ?? []).compactMap {
            guard let e = $0 as? [String: Any] else { return nil }
            return (e["emoji"] as? String ?? "", e["ownerName"] as? String ?? "",
                    e["title"] as? String)
        }
    }
}

struct TVEmojiMovieBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: EmojiMovieState()) { $0.update(from: $1) }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Emoji Charades",
                          round: vm.state.base.round, totalRounds: vm.state.base.totalRounds,
                          secondsLeft: vm.state.base.secondsLeft,
                          phaseLabel: vm.state.base.phase)
            Spacer()
            if vm.state.base.phase == "compose" {
                VStack(spacing: 18) {
                    Image(systemName: "pencil").font(.system(size: 90, weight: .regular, design: .rounded)).foregroundStyle(Color.white.opacity(0.7))
                    Text("Everyone is describing their secret title")
                        .font(.system(.title2, design: .rounded)).foregroundStyle(Color.white.opacity(0.6))
                    Text("\(vm.state.composedCount) submitted")
                        .font(.system(.title3, design: .rounded)).foregroundStyle(RumpusLook.accent)
                }
            } else if vm.state.base.phase == "reveal" {
                stagedReveal
            } else {
                LazyVGrid(columns: Array(repeating: GridItem(.flexible()), count: 3), spacing: 22) {
                    ForEach(Array(vm.state.entries.enumerated()), id: \.offset) { _, e in
                        VStack(spacing: 10) {
                            Text(e.emoji).font(.system(size: 62, weight: .regular, design: .rounded))
                            if let title = e.title {
                                Text(title).font(.system(.headline, design: .rounded, weight: .bold)).foregroundStyle(TVTheme.green)
                            }
                            Text(e.owner).font(.system(.caption, design: .rounded)).foregroundStyle(Color.white.opacity(0.4))
                        }
                        .frame(maxWidth: .infinity).padding(.vertical, 22)
                        .tvPanel()
                    }
                }
                .padding(.horizontal, 90)
            }
            Spacer()
            TVScoreStrip(players: vm.state.base.players, highlight: vm.state.base.submitted)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }

    /// The staged big-screen reveal: each emoji clue appears with its
    /// revealed title, one by one. No single winner in this game.
    private var stagedReveal: some View {
        let rows = vm.state.entries.enumerated().map { i, e in
            TVRevealRow(id: "entry-\(i)",
                        name: e.owner.isEmpty ? "Player" : e.owner,
                        detail: e.emoji,
                        sublabel: e.title)
        }
        return TVRevealBoardView(
            roundKey: "emoji-\(vm.state.base.round)",
            headline: "The films",
            rows: rows,
            spotlight: nil,
            emptyMessage: "Nobody composed a clue this round")
    }
}

// MARK: - Name Place Animal Thing

struct NPATState {
    var base = RoundBoardState()
    var letter = ""
    var answers: [(id: String, name: String, values: [String])] = []
    var totals: [String: Int] = [:]   // playerID -> points this round
    /// First to hand in a full sheet; the clock drops to 15 seconds for the rest.
    var firstDone: String? = nil

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        if let v = d["letter"]?.value as? String { letter = v }
        firstDone = d["firstDone"]?.value as? String
        answers = (d["answers"]?.value as? [Any] ?? []).compactMap {
            guard let a = $0 as? [String: Any] else { return nil }
            return (a["playerID"] as? String ?? "",
                    a["name"] as? String ?? "",
                    ["name", "place", "animal", "thing"].map { a[$0] as? String ?? "—" })
        }
        totals = [:]
        for item in (d["breakdown"]?.value as? [Any] ?? []) {
            guard let b = item as? [String: Any],
                  let pid = b["playerID"] as? String else { continue }
            totals[pid, default: 0] += b["points"] as? Int ?? 0
        }
    }
}

struct TVNPATBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: NPATState()) { $0.update(from: $1) }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Name Place Animal Thing",
                          round: vm.state.base.round, totalRounds: vm.state.base.totalRounds,
                          secondsLeft: vm.state.base.secondsLeft,
                          phaseLabel: vm.state.base.phase != "fill" ? nil
                            : vm.state.firstDone.map { "\($0) is done. Hurry!" })
            Spacer()
            if vm.state.base.phase == "fill" {
                VStack(spacing: 26) {
                    TVHeroLetter(letter: vm.state.letter, tileSize: 250)
                    categoryChips
                    PartySubmissionTracker(players: vm.state.base.players,
                                           submitted: vm.state.base.submitted,
                                           verb: "submitted")
                }
            } else {
                stagedReveal
            }
            Spacer()
            TVScoreStrip(players: vm.state.base.players, highlight: vm.state.base.submitted)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }

    private static let categories: [(title: String, symbol: String)] = [
        ("Name", "person.fill"), ("Place", "mappin.and.ellipse"),
        ("Animal", "pawprint.fill"), ("Thing", "cube.fill"),
    ]

    /// The four columns everyone is filling in, dealt in per round.
    private var categoryChips: some View {
        HStack(spacing: 22) {
            ForEach(Array(TVNPATBoardView.categories.enumerated()), id: \.offset) { index, category in
                HStack(spacing: 12) {
                    Image(systemName: category.symbol)
                    Text(category.title)
                }
                .font(ShellTheme.display(32, weight: .black))
                .foregroundStyle(Color.white)
                .padding(.horizontal, 30).padding(.vertical, 16)
                .tvPanel()
                .tvStaggeredAppear(index: index, step: 0.1)
            }
        }
        .id("npat-chips-\(vm.state.base.round)")
    }

    /// The staged big-screen reveal: each player's answers appear one by
    /// one with their points, then the top scorer gets the spotlight.
    private var stagedReveal: some View {
        let rows = vm.state.answers.map { a in
            let pts = vm.state.totals[a.id] ?? 0
            return TVRevealRow(id: a.id, name: a.name,
                               detail: a.values.joined(separator: "  ·  "),
                               sublabel: pts == 1 ? "1 pt" : "\(pts) pts")
        }
        let spotlight: TVRevealSpotlight? = {
            let ranked = vm.state.answers.sorted {
                (vm.state.totals[$0.id] ?? 0) > (vm.state.totals[$1.id] ?? 0)
            }
            guard let best = ranked.first,
                  (vm.state.totals[best.id] ?? 0) > 0 else { return nil }
            let pts = vm.state.totals[best.id] ?? 0
            return TVRevealSpotlight(title: "Top scorer", name: best.name,
                                     detail: pts == 1 ? "1 pt" : "\(pts) pts")
        }()
        return TVRevealBoardView(
            roundKey: "npat-\(vm.state.base.round)-\(vm.state.letter)",
            headline: "Letter \(vm.state.letter)",
            rows: rows,
            spotlight: spotlight,
            emptyMessage: "Nobody submitted this round")
    }
}

// MARK: - Party chrome (Bluff It, Herd, NPAT, Most Likely To)

/// The round's question, large, on a purple card that swings in whenever the
/// prompt changes.
private struct PartyPromptCard: View {
    let text: String
    var lead: String? = nil

    var body: some View {
        VStack(spacing: 10) {
            if let lead {
                Text(lead)
                    .font(ShellTheme.display(30, weight: .bold))
                    .foregroundStyle(Color.white.opacity(0.75))
            }
            Text(text)
                .font(ShellTheme.display(64, weight: .black))
                .foregroundStyle(Color.white)
                .multilineTextAlignment(.center)
                .lineLimit(3)
                .minimumScaleFactor(0.5)
        }
        .padding(.horizontal, 60)
        .padding(.vertical, 40)
        .frame(maxWidth: .infinity)
        .tvPanel(radius: ShellTheme.cardRadius)
        .padding(.horizontal, 110)
        .tvStaggeredAppear(index: 0)
        // Outermost, so a new prompt is a new view and the entrance replays.
        .id(text)
    }
}

/// "3 of 6 answered", with one token per player that lights up and hops the
/// moment they lock in.
private struct PartySubmissionTracker: View {
    let players: [BoardPlayer]
    let submitted: Set<String>
    let verb: String

    var body: some View {
        TVWaitingRow(players: players.map { ($0.id, $0.name) }, done: submitted, verb: verb)
    }
}

/// A lettered answer card for Bluff It's pick phase.
private struct BluffOptionCard: View {
    let index: Int
    let text: String

    private var letter: String {
        let letters = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L"]
        return index < letters.count ? letters[index] : "\(index + 1)"
    }

    var body: some View {
        HStack(spacing: 20) {
            Text(letter)
                .font(ShellTheme.display(34, weight: .black))
                .foregroundStyle(RumpusLook.ink)
                .frame(width: 64, height: 64)
                .background(Circle().fill(Color.white))
            Text(text)
                .font(ShellTheme.display(32, weight: .bold))
                .foregroundStyle(Color.white)
                .lineLimit(2)
                .minimumScaleFactor(0.7)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 24).padding(.vertical, 18)
        .tvPanel()
    }
}

// MARK: - Most Likely To

struct MostLikelyResult: Identifiable {
    let id: String
    let name: String
    let votes: Int
    let topVoted: Bool
}

struct MostLikelyState {
    var base = RoundBoardState()
    var prompt = ""
    var votesSoFar = 0
    var results: [MostLikelyResult] = []

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        if let v = d["prompt"]?.value as? String { prompt = v }
        if let v = d["votesSoFar"]?.value as? Int { votesSoFar = v }
        let raw = d["roundResults"]?.value as? [Any] ?? []
        results = raw.compactMap { item -> MostLikelyResult? in
            guard let r = item as? [String: Any],
                  let id = r["playerID"] as? String else { return nil }
            return MostLikelyResult(id: id,
                                    name: r["name"] as? String ?? "Player",
                                    votes: r["votes"] as? Int ?? 0,
                                    topVoted: r["topVoted"] as? Bool ?? false)
        }
    }
}

struct TVMostLikelyToBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: MostLikelyState()) { $0.update(from: $1) }

    private var isReveal: Bool { vm.state.base.phase == "reveal" }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Most Likely To",
                          round: vm.state.base.round, totalRounds: vm.state.base.totalRounds,
                          secondsLeft: vm.state.base.secondsLeft,
                          phaseLabel: isReveal ? "the room has spoken" : "secret ballot")
            Spacer()
            VStack(spacing: 40) {
                if isReveal {
                    // The reveal view carries the prompt as its own headline.
                    stagedReveal
                } else {
                    // Prompts already read "Most likely to ...".
                    PartyPromptCard(text: vm.state.prompt, lead: "Who is…")
                    PartySubmissionTracker(players: vm.state.base.players,
                                           submitted: vm.state.base.submitted,
                                           verb: "votes in. Vote on your phone.")
                }
            }
            Spacer()
            TVScoreStrip(players: vm.state.base.players, highlight: vm.state.base.submitted)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }

    /// The staged big-screen reveal: tallies appear one by one, then the
    /// top-voted player gets the spotlight.
    private var stagedReveal: some View {
        let rows = vm.state.results.map { r in
            TVRevealRow(id: r.id, name: r.name,
                        detail: r.votes == 1 ? "1 vote" : "\(r.votes) votes",
                        isWinner: r.topVoted)
        }
        let tops = vm.state.results.filter(\.topVoted)
        let spotlight: TVRevealSpotlight? = {
            guard let first = tops.first else { return nil }
            return TVRevealSpotlight(
                title: "Most voted",
                name: tops.map(\.name).joined(separator: ", "),
                detail: first.votes == 1 ? "1 vote" : "\(first.votes) votes")
        }()
        return TVRevealBoardView(
            roundKey: "most-likely-\(vm.state.base.round)-\(vm.state.prompt)",
            headline: vm.state.prompt,
            rows: rows,
            spotlight: spotlight,
            emptyMessage: "Nobody voted this round")
    }
}
