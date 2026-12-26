import SwiftUI

// Lives in the TV target (it used to sit in Shared/Views/ResultsView.swift):
// only RootTVView shows it, and its 3D shell styling uses the TV-only
// ShellTheme kit in Views/Theme/TVShellTheme.swift.

/// One name on the podium or the ranking list: a player's score for this
/// game, or (on the Game Night champion screen) their night total.
struct TVResultsEntry: Identifiable, Equatable {
    let id: String
    let name: String
    let score: Int
    let isBot: Bool
    /// 1 = winner. Equal ranks are a tie.
    var rank: Int
    /// A short note under the score ("Winner", "Out in round 3").
    var detail: String? = nil
    /// What the score reads as ("12 pts", "Winner"); empty hides it.
    var scoreText: String

    init(result: RoomResult, isBot: Bool) {
        id = result.playerID
        name = result.name
        score = result.score
        self.isBot = isBot
        rank = result.rank
        detail = result.detail
        scoreText = result.scoreLabel ?? "\(result.score) pts"
    }

    init(standing: NightStanding, rank: Int) {
        id = standing.playerID
        name = standing.name
        score = standing.points
        isBot = standing.isBot ?? false
        self.rank = rank
        scoreText = "\(standing.points) pts"
    }
}

/// End-of-game results: a 3D podium whose blocks rise in sequence (3rd, 2nd,
/// then 1st with a confetti burst), the rest of the ranking sliding in as
/// cards, and Play Again / Back to Games.
///
/// During a Game Night (room.night) the podium is followed by the night's
/// standings, totals counting up by the points just earned, and the main
/// button moves the room to the next game. When the night is finished the
/// whole screen becomes the Champion screen: the night's podium, everyone's
/// total, confetti, and End night.
struct TVResultsView: View {
    let room: Room
    let onPlayAgain: () -> Void
    let onBackToGames: () -> Void
    /// Night totals from before this game (TVRootViewModel's snapshot), for
    /// the "+N" animation. Empty outside a night.
    var nightTotalsBefore: [String: Int] = [:]
    var onNextGame: (() -> Void)? = nil
    /// Game Night only: play the game that just ended once more, as the next game.
    var onReplayGame: (() -> Void)? = nil
    var onEndNight: (() -> Void)? = nil

    /// Reveal sequence: 0 nothing, 1 third place, 2 second, 3 first +
    /// confetti, 4 the rest of the ranking, 5 (night games only) the night
    /// standings.
    @State private var stage: Int = 0
    /// Bumped to replay the reveal (when the champion screen takes over).
    @State private var revealRun: Int = 0
    @Namespace private var resultsFocus

    private var isChampion: Bool { room.night?.finished ?? false }
    private var isNightGame: Bool { room.night != nil && !isChampion }

    private var entries: [TVResultsEntry] {
        if isChampion, let night = room.night {
            var rows: [TVResultsEntry] = []
            for standing in night.standings.sorted(by: { $0.points > $1.points }) {
                let tied: Bool = rows.last.map { $0.score == standing.points } ?? false
                rows.append(TVResultsEntry(standing: standing,
                                           rank: tied ? (rows.last?.rank ?? 1) : rows.count + 1))
            }
            return rows
        }
        // The game's own ranking from the server: a game that only records
        // its winner (Battleship, Chess) or keeps its own score no longer
        // falls back to join order, which put the host first.
        let bots: Set<String> = Set(room.players.filter(\.isBot).map(\.id))
        return room.finalRanking.map { TVResultsEntry(result: $0, isBot: bots.contains($0.playerID)) }
    }

    private var podiumEntries: [TVResultsEntry] { Array(entries.prefix(3)) }
    private var restEntries: [TVResultsEntry] { Array(entries.dropFirst(3)) }

    var body: some View {
        ZStack {
            VStack(spacing: 24) {
                header

                if let teams = room.teams {
                    TVTeamScoreStrip(teams: teams, isShown: stage >= 3)
                }

                middle
                    .frame(maxHeight: .infinity)

                actionButtons
            }
            // Small outer padding: tvOS adds its own overscan safe area.
            .padding(.horizontal, 40)
            .padding(.top, 20)
            .padding(.bottom, 20)

            if stage >= 3 && !entries.isEmpty && ending != .togetherLost {
                ShellConfetti(particleCount: isChampion ? 220 : 160,
                              duration: isChampion ? 7.0 : 5.5,
                              origin: UnitPoint(x: restEntries.isEmpty ? 0.5 : 0.34, y: 0.42))
                    .id(isChampion)
                    .ignoresSafeArea()
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .focusScope(resultsFocus)
        .onChange(of: isChampion) { _, nowChampion in
            // The last night game's "Crown the champion" lands on this same
            // screen: replay the reveal for the night's podium.
            if nowChampion {
                stage = 0
                revealRun += 1
            }
        }
        .task(id: revealRun) { await runReveal() }
    }

    // MARK: Header

    private var header: some View {
        VStack(spacing: 8) {
            Text(eyebrowText)
                .font(ShellTheme.eyebrow(24))
                .tracking(8)
                .foregroundStyle(isChampion ? ShellTheme.gold : ShellTheme.textSecondary)
            Text(winnerLine)
                .font(ShellTheme.display(64, weight: .black))
                .foregroundStyle(LinearGradient(colors: [Color.white, ShellTheme.gold],
                                                startPoint: .top,
                                                endPoint: .bottom))
                .shadow(color: ShellTheme.gold.opacity(0.4), radius: 20)
                .lineLimit(1)
                .minimumScaleFactor(0.5)
                .opacity(stage >= 3 ? 1 : 0)
                .scaleEffect(stage >= 3 ? 1 : 0.8)
            Text(subtitleText)
                .font(.system(size: 26, weight: .medium, design: .rounded))
                .foregroundStyle(ShellTheme.textTertiary)
        }
    }

    private var eyebrowText: String {
        if isChampion { return "GAME NIGHT CHAMPION" }
        if let night = room.night {
            let total: Int = night.playlist.count
            let number: Int = min(total, night.index + 1)
            return "GAME NIGHT  ·  GAME \(number) OF \(total)"
        }
        return "FINAL RESULTS"
    }

    private var subtitleText: String {
        if isChampion, let night = room.night {
            return night.gamesPlayed == 1 ? "1 game played" : "\(night.gamesPlayed) games played"
        }
        return room.gameID.displayName
    }

    /// How this game ends. A podium only makes sense when players beat each
    /// other: a bomb the whole room failed to defuse used to put three crowns
    /// on it, say "It's a tie!" and throw confetti.
    private enum Ending { case ranked, togetherWon, togetherLost, noWinner, draw }

    private var ending: Ending {
        guard !isChampion, let first = entries.first else { return .ranked }
        if [.defuse, .heistEscape, .sharedKolam].contains(room.gameID)
            || (room.gameID == .knotAlone && entries.allSatisfy { $0.rank == first.rank }) {      // not a race
            return first.score > 0 ? .togetherWon : .togetherLost
        }
        // The server sends an empty score for everyone in games without a
        // winner, such as Truth or Dare.
        if entries.allSatisfy({ $0.scoreText.isEmpty }) { return .noWinner }
        // Nobody scored: crowning the whole table for 0 points feels like a bug.
        return entries.count > 1 && entries.allSatisfy { $0.score == 0 } ? .draw : .ranked
    }

    private var winnerLine: String {
        guard let winner = entries.first else {
            return isChampion ? "Night over" : "Game over"
        }
        switch ending {
        case .togetherWon:  return "You all did it!"
        case .togetherLost: return "Not this time"
        case .noWinner:     return "Good game, everyone!"
        case .draw:         return "It's a draw!"
        case .ranked:       break
        }
        if winner.scoreText == "Won" {
            // Mafia and Heist are won by a side, not tied.
            let names: [String] = entries.filter { $0.scoreText == "Won" }.map(\.name)
            if names.count == 1 { return "\(winner.name) wins!" }
            return names.count <= 3 ? names.joined(separator: " and ") + " win!" : "\(names.count) players win!"
        }
        if entries.count > 1, entries[1].rank == winner.rank {
            return "It's a tie!"
        }
        return isChampion ? "\(winner.name) wins the night!" : "\(winner.name) wins!"
    }

    // MARK: Middle

    @ViewBuilder
    private var middle: some View {
        if isNightGame && stage >= 5, let night = room.night {
            nightBoard(night)
                .transition(.asymmetric(insertion: .move(edge: .trailing).combined(with: .opacity),
                                        removal: .opacity))
        } else if ending != .ranked {
            VStack(spacing: 28) {
                RumpoView(art: room.gameID.rumpo, cheers: stage >= 3 && ending != .togetherLost ? 1 : 0)
                    .frame(width: 460, height: 400)
                HStack(spacing: 26) {
                    ForEach(entries.prefix(10)) { entry in
                        VStack(spacing: 8) {
                            ShellAvatarToken(id: entry.id, name: entry.name, size: 76)
                            Text(entry.name)
                                .font(ShellTheme.display(22, weight: .bold))
                                .foregroundStyle(Color.white)
                                .lineLimit(1)
                                .frame(maxWidth: 130)
                        }
                        .shellHop(trigger: stage >= 3 && ending != .togetherLost ? 1 : 0, height: 30)
                    }
                }
            }
            .transition(.opacity)
        } else {
            HStack(alignment: .bottom, spacing: 56) {
                ResultsPodium(entries: podiumEntries, stage: stage)
                    .frame(maxWidth: .infinity)

                if !restEntries.isEmpty {
                    ResultsRankingList(title: isChampion ? "EVERYONE TONIGHT" : "LEADERBOARD",
                                       entries: restEntries,
                                       isShown: stage >= 4)
                        .frame(width: 620)
                }
            }
            .transition(.opacity)
        }
    }

    private func nightBoard(_ night: GameNight) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            HStack(spacing: 12) {
                Image(systemName: "moon.stars.fill")
                    .font(.system(size: 28, weight: .bold, design: .rounded))
                    .foregroundStyle(ShellTheme.gold)
                Text("NIGHT STANDINGS")
                    .font(ShellTheme.eyebrow(24))
                    .tracking(6)
                    .foregroundStyle(Color.white)
                Spacer(minLength: 16)
                TVNightPlaylistStrip(slots: TVNightSlot.slots(from: night.playlist),
                                     currentIndex: night.index,
                                     tileSize: 44)
            }
            TVNightStandingsBoard(standings: night.standings, totalsBefore: nightTotalsBefore)
        }
        .frame(maxWidth: 1240, maxHeight: .infinity, alignment: .top)
    }

    // MARK: Buttons

    @ViewBuilder
    private var actionButtons: some View {
        if isChampion {
            HStack(spacing: 32) {
                Button(action: onBackToGames) {
                    Label("Back to Games", systemImage: "square.grid.2x2.fill")
                }
                .buttonStyle(ShellPrimaryButtonStyle(tint: ShellTheme.gold))
                .prefersDefaultFocus(true, in: resultsFocus)

                if let onEndNight {
                    Button(action: onEndNight) {
                        Label("End night", systemImage: "moon.zzz.fill")
                    }
                    .buttonStyle(ShellGlassButtonStyle(tint: ShellTheme.pink, fontSize: 22))
                }
            }
        } else if isNightGame, let night = room.night, let onNextGame {
            HStack(spacing: 32) {
                Button(action: onNextGame) {
                    Label(nextGameTitle(night),
                          systemImage: night.next == nil ? "crown.fill" : "forward.fill")
                }
                .buttonStyle(ShellPrimaryButtonStyle(tint: ShellTheme.pink))
                .prefersDefaultFocus(true, in: resultsFocus)

                // The same game once more, as the next game of the night.
                if let onReplayGame, night.playlist.count < 12 {
                    Button(action: onReplayGame) {
                        Label("Play it again", systemImage: "arrow.clockwise")
                    }
                    .buttonStyle(ShellGlassButtonStyle(tint: ShellTheme.gold, fontSize: 22))
                }

                if let onEndNight {
                    Button(action: onEndNight) {
                        Label("End night", systemImage: "moon.zzz.fill")
                    }
                    .buttonStyle(ShellGlassButtonStyle(tint: ShellTheme.cyan, fontSize: 22))
                }
            }
        } else {
            HStack(spacing: 32) {
                Button(action: onPlayAgain) {
                    Label("Play Again", systemImage: "arrow.clockwise")
                }
                .buttonStyle(ShellPrimaryButtonStyle(tint: ShellTheme.gold))
                .prefersDefaultFocus(true, in: resultsFocus)

                // Reported directly: "Play Again" always took everyone back to
                // the game list -- it does a real rematch now, so this is the
                // screen's only way back to it, for whoever doesn't already
                // know Menu on the remote does the same thing.
                Button(action: onBackToGames) {
                    Label("Back to Games", systemImage: "square.grid.2x2.fill")
                }
                .buttonStyle(ShellGlassButtonStyle(tint: ShellTheme.cyan, fontSize: 26))
            }
        }
    }

    private func nextGameTitle(_ night: GameNight) -> String {
        if let next = night.nextGame {
            return "Next game: \(next.displayName)"
        }
        if night.next != nil {
            return "Next game"
        }
        return "Crown the champion"
    }

    // MARK: Reveal

    /// Steps the reveal once per run. `.task(id:)` cancels it if the screen
    /// goes away (Next game, Play Again, Menu), which ends the sequence early.
    private func runReveal() async {
        for next in 1...5 {
            if next == 5 && !isNightGame { return }
            let delay: UInt64
            switch next {
            case 1: delay = 400_000_000
            case 5: delay = 2_400_000_000
            default: delay = 750_000_000
            }
            try? await Task.sleep(nanoseconds: delay)
            if Task.isCancelled { return }
            withAnimation(.spring(response: 0.6, dampingFraction: 0.72)) {
                stage = next
            }
        }
    }
}


// MARK: - Podium

/// Top three on stepped blocks, laid out 2nd / 1st / 3rd, the whole stage
/// tipped back slightly in 3D so the block tops are visible.
private struct ResultsPodium: View {
    let entries: [TVResultsEntry]
    let stage: Int

    var body: some View {
        VStack(spacing: 0) {
            HStack(alignment: .bottom, spacing: 18) {
                column(rank: 2)
                column(rank: 1)
                column(rank: 3)
            }
            // Floor shadow the podium stands on.
            Ellipse()
                .fill(RadialGradient(colors: [Color.black.opacity(0.55), Color.black.opacity(0)],
                                     center: .center,
                                     startRadius: 10,
                                     endRadius: 380))
                .frame(width: 820, height: 60)
                .offset(y: -18)
        }
        .rotation3DEffect(.degrees(8), axis: (x: 1, y: 0, z: 0), anchor: .bottom, perspective: 0.4)
    }

    /// `place` is the podium step (1 middle, 2 left, 3 right); the number
    /// on the block is the player's real rank, so a tie shows two 1s.
    private func column(rank place: Int) -> some View {
        let index: Int = place - 1
        let player: TVResultsEntry? = index < entries.count ? entries[index] : nil
        return PodiumColumn(player: player, rank: place, label: player?.rank ?? place,
                            isRisen: stage >= Self.revealStage(for: place))
    }

    /// Third place rises first, the winner last.
    static func revealStage(for rank: Int) -> Int {
        switch rank {
        case 3: return 1
        case 2: return 2
        default: return 3
        }
    }
}

private struct PodiumColumn: View {
    let player: TVResultsEntry?
    /// Podium step: sets the block's height and colour.
    let rank: Int
    /// Number printed on the block (the player's rank; ties share it).
    let label: Int
    let isRisen: Bool

    private var blockHeight: CGFloat {
        switch rank {
        case 1: return 230
        case 2: return 165
        default: return 115
        }
    }

    private var width: CGFloat { rank == 1 ? 250 : 220 }
    private var tokenSize: CGFloat { rank == 1 ? 116 : 96 }

    private var lightColor: Color {
        switch rank {
        case 1: return Color(hex: "FDE68A")
        case 2: return Color(hex: "F1F5F9")
        default: return Color(hex: "FDBA74")
        }
    }

    private var darkColor: Color {
        switch rank {
        case 1: return Color(hex: "CA8A04")
        case 2: return Color(hex: "64748B")
        default: return Color(hex: "9A3412")
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            playerHeader
                .padding(.bottom, 14)
                .opacity(isRisen ? 1 : 0)
                .scaleEffect(isRisen ? 1 : 0.4, anchor: .bottom)
                .shellHop(trigger: isRisen ? 1 : 0, height: rank == 1 ? 44 : 30)

            PodiumTopShape(inset: 18)
                .fill(LinearGradient(colors: [lightColor, lightColor.opacity(0.75)],
                                     startPoint: .top,
                                     endPoint: .bottom))
                .frame(width: width, height: 28)

            frontFace
                .frame(width: width, height: isRisen ? blockHeight : 0, alignment: .top)
                .clipped()
        }
        .frame(width: width + 20)
        .animation(.spring(response: 0.7, dampingFraction: 0.72), value: isRisen)
    }

    private var frontFace: some View {
        ZStack(alignment: .top) {
            Rectangle()
                .fill(LinearGradient(colors: [lightColor, darkColor],
                                     startPoint: .top,
                                     endPoint: .bottom))
            // Side shading so the block reads as solid, not a flat card.
            Rectangle()
                .fill(LinearGradient(stops: [
                    .init(color: Color.white.opacity(0.25), location: 0.0),
                    .init(color: Color.white.opacity(0), location: 0.25),
                    .init(color: Color.black.opacity(0), location: 0.7),
                    .init(color: Color.black.opacity(0.3), location: 1.0)
                ], startPoint: .leading, endPoint: .trailing))
            Text("\(label)")
                .font(ShellTheme.display(rank == 1 ? 120 : 96, weight: .black))
                .foregroundStyle(Color.white.opacity(0.9))
                .shadow(color: darkColor.opacity(0.9), radius: 0, x: 0, y: 4)
                .shadow(color: Color.black.opacity(0.3), radius: 10, x: 0, y: 8)
                .padding(.top, 18)
        }
        .frame(width: width, height: blockHeight)
    }

    @ViewBuilder
    private var playerHeader: some View {
        VStack(spacing: 8) {
            if label == 1 {
                Image(systemName: "crown.fill")
                    .font(.system(size: 46, weight: .bold, design: .rounded))
                    .foregroundStyle(LinearGradient(colors: [Color(hex: "FEF08A"), Color(hex: "EAB308")],
                                                    startPoint: .top,
                                                    endPoint: .bottom))
                    .shadow(color: ShellTheme.gold.opacity(0.8), radius: 14)
                    .phaseAnimator(RumpusMotion.loopPhases) { content, phase in
                        content
                            .rotationEffect(.degrees(phase ? 6 : -6))
                            .offset(y: phase ? -4 : 2)
                    } animation: { _ in
                        Animation.easeInOut(duration: 1.2)
                    }
            }
            if let player {
                ShellAvatarToken(id: player.id, name: player.name, size: tokenSize, isBot: player.isBot)
                Text(player.name)
                    .font(ShellTheme.display(rank == 1 ? 32 : 26, weight: .bold))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
                if !player.scoreText.isEmpty {
                    Text(player.scoreText)
                        .font(ShellTheme.display(rank == 1 ? 28 : 24, weight: .heavy))
                        .foregroundStyle(rank == 1 ? ShellTheme.gold : ShellTheme.cyan)
                }
                if let detail = player.detail {
                    Text(detail)
                        .font(.system(size: 20, weight: .semibold, design: .rounded))
                        .foregroundStyle(ShellTheme.textSecondary)
                        .lineLimit(1)
                        .minimumScaleFactor(0.7)
                }
            } else {
                ShellGhostToken(size: tokenSize)
                Text("--")
                    .font(ShellTheme.display(26, weight: .bold))
                    .foregroundStyle(ShellTheme.textTertiary)
            }
        }
    }
}

/// The top face of a podium block, seen from slightly above: a trapezoid
/// narrowing toward the back.
private struct PodiumTopShape: Shape {
    let inset: CGFloat

    func path(in rect: CGRect) -> Path {
        var path = Path()
        path.move(to: CGPoint(x: rect.minX + inset, y: rect.minY))
        path.addLine(to: CGPoint(x: rect.maxX - inset, y: rect.minY))
        path.addLine(to: CGPoint(x: rect.maxX, y: rect.maxY))
        path.addLine(to: CGPoint(x: rect.minX, y: rect.maxY))
        path.closeSubpath()
        return path
    }
}

// MARK: - Ranking

/// Everyone from 4th place down, as cards that swing in from the right one
/// after another. Two compact columns when the room is big.
private struct ResultsRankingList: View {
    let title: String
    let entries: [TVResultsEntry]
    let isShown: Bool

    private var isCompact: Bool { entries.count > 7 }
    /// A big room shows its next fourteen places; the rest are summed up in one line.
    private static let maxShown = 14
    private var shown: [TVResultsEntry] { Array(entries.prefix(Self.maxShown)) }
    private var hidden: Int { max(0, entries.count - Self.maxShown) }

    private var columns: [GridItem] {
        if isCompact {
            return [GridItem(.flexible(), spacing: 12), GridItem(.flexible(), spacing: 12)]
        }
        return [GridItem(.flexible(), spacing: 12)]
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(title)
                .font(ShellTheme.eyebrow(20))
                .tracking(6)
                .foregroundStyle(ShellTheme.textTertiary)
                .opacity(isShown ? 1 : 0)

            LazyVGrid(columns: columns, alignment: .leading, spacing: isCompact ? 10 : 14) {
                ForEach(Array(shown.enumerated()), id: \.element.id) { index, player in
                    RankingCard(rank: player.rank, player: player, isCompact: isCompact)
                        .opacity(isShown ? 1 : 0)
                        .offset(x: isShown ? 0 : 140)
                        .rotation3DEffect(.degrees(isShown ? 0 : -40),
                                          axis: (x: 0, y: 1, z: 0),
                                          perspective: 0.5)
                        .animation(.spring(response: 0.55, dampingFraction: 0.78)
                                    .delay(Double(index) * 0.07),
                                   value: isShown)
                }
            }

            if hidden > 0 {
                Text(hidden == 1 ? "and 1 more player" : "and \(hidden) more players")
                    .font(.system(size: 22, weight: .semibold, design: .rounded))
                    .foregroundStyle(ShellTheme.textTertiary)
                    .opacity(isShown ? 1 : 0)
            }
        }
    }
}

private struct RankingCard: View {
    let rank: Int
    let player: TVResultsEntry
    let isCompact: Bool

    var body: some View {
        HStack(spacing: isCompact ? 10 : 18) {
            Text("\(rank)")
                .font(ShellTheme.display(isCompact ? 22 : 28, weight: .heavy))
                .foregroundStyle(ShellTheme.textSecondary)
                .frame(width: isCompact ? 34 : 44)

            ShellAvatarToken(id: player.id,
                             name: player.name,
                             size: isCompact ? 40 : 54,
                             isBot: player.isBot)

            VStack(alignment: .leading, spacing: 2) {
                Text(player.name)
                    .font(.system(size: isCompact ? 21 : 26, weight: .semibold, design: .rounded))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
                if let detail = player.detail {
                    Text(detail)
                        .font(.system(size: isCompact ? 15 : 18, weight: .medium, design: .rounded))
                        .foregroundStyle(ShellTheme.textTertiary)
                        .lineLimit(1)
                }
            }

            Spacer(minLength: 8)

            if !player.scoreText.isEmpty {
                Text(player.scoreText)
                    .font(ShellTheme.display(isCompact ? 21 : 26, weight: .bold))
                    .foregroundStyle(ShellTheme.cyan)
                    .lineLimit(1)
            }
        }
        .padding(.horizontal, isCompact ? 14 : 22)
        .padding(.vertical, isCompact ? 8 : 12)
        .background {
            ShellGlassSurface(cornerRadius: isCompact ? 18 : 22, tint: ShellTheme.avatarColor(for: player.id))
        }
    }
}
