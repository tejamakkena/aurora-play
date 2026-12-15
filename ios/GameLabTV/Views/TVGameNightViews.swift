import SwiftUI

// Game Night on the TV (server: games/game_night.py, which rides along in
// room_updated as Room.night). These pieces are shared by the home screen,
// the lobby and the results screen, all in the Shell 3D style.

// MARK: - Playlist

/// One playlist entry, keeping its position in the server's playlist so the
/// "current game" highlight stays right even if an id from a newer server is
/// unknown to this build (and skipped).
struct TVNightSlot: Identifiable, Equatable {
    let index: Int
    let game: GameID
    var id: Int { index }

    static func slots(from ids: [String]) -> [TVNightSlot] {
        var result: [TVNightSlot] = []
        for (offset, raw) in ids.enumerated() {
            if let game = GameID(rawValue: raw) {
                result.append(TVNightSlot(index: offset, game: game))
            }
        }
        return result
    }
}

enum TVNightTileStatus {
    case done
    case current
    case upcoming
}

/// A row of small 3D game tiles. `currentIndex` highlights the game being
/// played; earlier ones are ticked off, later ones wait. nil = a preview,
/// every tile shown as upcoming.
struct TVNightPlaylistStrip: View {
    let slots: [TVNightSlot]
    let currentIndex: Int?
    var tileSize: CGFloat = 60

    private func status(for slot: TVNightSlot) -> TVNightTileStatus {
        guard let currentIndex else { return .upcoming }
        if slot.index < currentIndex { return .done }
        if slot.index == currentIndex { return .current }
        return .upcoming
    }

    var body: some View {
        HStack(alignment: .top, spacing: 6) {
            ForEach(slots) { slot in
                TVNightGameTile(game: slot.game, status: status(for: slot), size: tileSize)
                    .frame(width: tileSize + 12)
            }
        }
    }
}

struct TVNightGameTile: View {
    let game: GameID
    let status: TVNightTileStatus
    var size: CGFloat = 60

    private var style: TVCategoryStyle { game.category.tvStyle }
    private var isCurrent: Bool { status == .current }

    private var shape: RoundedRectangle {
        RoundedRectangle(cornerRadius: size * 0.26, style: .continuous)
    }

    var body: some View {
        VStack(spacing: 8) {
            tile
                .scaleEffect(isCurrent ? 1.12 : 1.0)
                .phaseAnimator(RumpusMotion.loopPhases) { content, phase in
                    content.offset(y: (isCurrent && phase) ? -5 : 0)
                } animation: { _ in
                    Animation.easeInOut(duration: 1.0)
                }

            Text(game.displayName)
                .font(.system(size: 14, weight: isCurrent ? .bold : .medium, design: .rounded))
                .foregroundStyle(isCurrent ? Color.white : Color.white.opacity(status == .done ? 0.4 : 0.6))
                .lineLimit(1)
                .minimumScaleFactor(0.6)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(game.displayName)
    }

    private var tile: some View {
        ZStack {
            shape
                .fill(style.bottom)
                .overlay { shape.fill(Color.black.opacity(0.5)) }
                .offset(y: size * 0.08)
            shape
                .fill(LinearGradient(colors: [style.top, style.bottom],
                                     startPoint: .topLeading,
                                     endPoint: .bottomTrailing))
                .opacity(status == .upcoming ? 0.7 : (status == .done ? 0.35 : 1.0))
            shape
                .fill(LinearGradient(colors: [Color.white.opacity(0.3), Color.white.opacity(0)],
                                     startPoint: .top,
                                     endPoint: .center))
            shape
                .strokeBorder(Color.white.opacity(isCurrent ? 0.9 : 0.3), lineWidth: isCurrent ? 2.5 : 1)
            Image(systemName: status == .done ? "checkmark" : game.sfSymbol)
                .font(.system(size: size * 0.42, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white.opacity(status == .done ? 0.8 : 1.0))
                .shadow(color: Color.black.opacity(0.3), radius: 2, x: 0, y: 2)
        }
        .frame(width: size, height: size)
        .compositingGroup()
        .shadow(color: style.accent.opacity(isCurrent ? 0.8 : 0), radius: 16)
        .shadow(color: Color.black.opacity(0.35), radius: 6, x: 0, y: 6)
        // Shine over the finished, shadowed tile, so the moving band doesn't
        // force both shadows to be re-blurred every frame.
        .shellShine(isActive: isCurrent, cornerRadius: size * 0.26, period: 2.6, intensity: 0.4)
    }
}

// MARK: - Standings

/// Compact night standings: rank, player-coloured token, name, points.
struct TVNightStandingsMini: View {
    let standings: [NightStanding]
    var maxRows: Int = 4

    private var shown: [NightStanding] { Array(standings.prefix(max(0, maxRows))) }
    private var hiddenCount: Int { max(0, standings.count - shown.count) }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if standings.isEmpty {
                Text("Standings appear after the first game")
                    .font(.system(size: 20, weight: .medium, design: .rounded))
                    .foregroundStyle(ShellTheme.textTertiary)
            } else {
                ForEach(shown) { standing in
                    HStack(spacing: 14) {
                        Text("\(standing.rank)")
                            .font(ShellTheme.display(20, weight: .heavy))
                            .foregroundStyle(standing.rank == 1 ? ShellTheme.gold : ShellTheme.textSecondary)
                            .frame(width: 28)
                        ShellAvatarToken(id: standing.playerID,
                                         name: standing.name,
                                         size: 36,
                                         isBot: standing.isBot ?? false)
                        Text(standing.name)
                            .font(.system(size: 21, weight: .semibold, design: .rounded))
                            .foregroundStyle(Color.white)
                            .lineLimit(1)
                        Spacer(minLength: 8)
                        Text("\(standing.points) pts")
                            .font(ShellTheme.display(21, weight: .bold))
                            .foregroundStyle(ShellTheme.avatarColor(for: standing.playerID))
                    }
                }
                if hiddenCount > 0 {
                    Text("and \(hiddenCount) more")
                        .font(.system(size: 17, weight: .medium, design: .rounded))
                        .foregroundStyle(ShellTheme.textTertiary)
                        .padding(.leading, 42)
                }
            }
        }
    }
}

/// Full-size night standings for the results screen. Each total counts up
/// from where it stood before this game, with the points just earned
/// popping in as a "+N" badge and the bar growing to match.
struct TVNightStandingsBoard: View {
    let standings: [NightStanding]
    let totalsBefore: [String: Int]

    @State private var isRevealed: Bool = false

    /// Up to 5 full rows fit under the results header; more switch to two
    /// compact columns, capped so a 20-player room never overflows.
    private static let maxVisible: Int = 14
    private var isCompact: Bool { standings.count > 5 }
    private var visible: [NightStanding] { Array(standings.prefix(Self.maxVisible)) }
    private var hiddenCount: Int { max(0, standings.count - visible.count) }

    private var maxPoints: Int {
        max(1, standings.map { $0.points }.max() ?? 1)
    }

    private var columns: [GridItem] {
        if isCompact {
            return [GridItem(.flexible(), spacing: 16), GridItem(.flexible(), spacing: 16)]
        }
        return [GridItem(.flexible(), spacing: 16)]
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if standings.isEmpty {
                Text("No night points yet")
                    .font(.system(size: 24, weight: .medium, design: .rounded))
                    .foregroundStyle(ShellTheme.textTertiary)
            }
            LazyVGrid(columns: columns, alignment: .leading, spacing: isCompact ? 10 : 14) {
                ForEach(Array(visible.enumerated()), id: \.element.id) { index, standing in
                    TVNightStandingRow(standing: standing,
                                       before: totalsBefore[standing.playerID] ?? 0,
                                       maxPoints: maxPoints,
                                       isRevealed: isRevealed,
                                       isCompact: isCompact,
                                       delay: Double(min(index, 10)) * 0.08)
                }
            }
            if hiddenCount > 0 {
                Text("and \(hiddenCount) more")
                    .font(.system(size: 20, weight: .medium, design: .rounded))
                    .foregroundStyle(ShellTheme.textTertiary)
            }
        }
        .onAppear {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) {
                isRevealed = true
            }
        }
    }
}

private struct TVNightStandingRow: View {
    let standing: NightStanding
    let before: Int
    let maxPoints: Int
    let isRevealed: Bool
    let isCompact: Bool
    let delay: Double

    private var gained: Int { max(0, standing.points - before) }
    private var shownPoints: Int { isRevealed ? standing.points : min(before, standing.points) }
    private var color: Color { ShellTheme.avatarColor(for: standing.playerID) }

    private var fraction: CGFloat {
        let value: Double = Double(shownPoints) / Double(max(1, maxPoints))
        return CGFloat(min(1.0, max(0.0, value)))
    }

    var body: some View {
        HStack(spacing: isCompact ? 12 : 18) {
            Text("\(standing.rank)")
                .font(ShellTheme.display(isCompact ? 22 : 28, weight: .heavy))
                .foregroundStyle(standing.rank == 1 ? ShellTheme.gold : ShellTheme.textSecondary)
                .frame(width: isCompact ? 30 : 40)

            ShellAvatarToken(id: standing.playerID,
                             name: standing.name,
                             size: isCompact ? 42 : 56,
                             isBot: standing.isBot ?? false)

            VStack(alignment: .leading, spacing: 6) {
                Text(standing.name)
                    .font(.system(size: isCompact ? 21 : 26, weight: .semibold, design: .rounded))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
                if !isCompact {
                    bar
                }
            }

            Spacer(minLength: 8)

            if gained > 0 {
                Text("+\(gained)")
                    .font(ShellTheme.display(isCompact ? 18 : 22, weight: .heavy))
                    .foregroundStyle(Color.black)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 4)
                    .background { Capsule().fill(ShellTheme.mint) }
                    .scaleEffect(isRevealed ? 1.0 : 0.2)
                    .opacity(isRevealed ? 1.0 : 0.0)
                    .animation(.spring(response: 0.4, dampingFraction: 0.55).delay(delay + 0.2),
                               value: isRevealed)
            }

            Text("\(shownPoints)")
                .font(ShellTheme.display(isCompact ? 24 : 32, weight: .heavy))
                .foregroundStyle(color)
                .contentTransition(.numericText(value: Double(shownPoints)))
                .frame(minWidth: isCompact ? 44 : 60, alignment: .trailing)
                .animation(.easeOut(duration: 0.9).delay(delay), value: isRevealed)
        }
        .padding(.horizontal, isCompact ? 14 : 22)
        .padding(.vertical, isCompact ? 8 : 12)
        .background {
            ShellGlassSurface(cornerRadius: isCompact ? 18 : 24, tint: color)
        }
    }

    private var bar: some View {
        ZStack(alignment: .leading) {
            Capsule()
                .fill(Color.white.opacity(0.08))
                .frame(width: 300, height: 10)
            Capsule()
                .fill(LinearGradient(colors: [color.opacity(0.7), color],
                                     startPoint: .leading,
                                     endPoint: .trailing))
                .frame(width: max(10, 300 * fraction), height: 10)
                .shadow(color: color.opacity(0.6), radius: 6)
                .animation(.easeOut(duration: 0.9).delay(delay), value: isRevealed)
        }
    }
}

// MARK: - Home screen card

/// The home screen's Game Night entry: a glowing 3D card that lifts and
/// shines on focus. Drawn by its ButtonStyle so it reads focus from the
/// environment, like the other shell buttons.
struct TVGameNightCardStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        TVGameNightCardBody(configuration: configuration)
    }
}

private struct TVGameNightCardBody: View {
    let configuration: ButtonStyleConfiguration

    @Environment(\.isFocused) private var isFocused: Bool

    private var shape: RoundedRectangle {
        RoundedRectangle(cornerRadius: ShellTheme.cardRadius, style: .continuous)
    }

    var body: some View {
        HStack(spacing: 16) {
            ZStack {
                Circle()
                    .fill(Color.black.opacity(0.3))
                    .offset(y: 4)
                Circle()
                    .fill(LinearGradient(colors: [Color(hex: "FDE68A"), Color(hex: "F59E0B")],
                                         startPoint: .topLeading,
                                         endPoint: .bottomTrailing))
                Image(systemName: "moon.stars.fill")
                    .font(.system(size: 26, weight: .bold, design: .rounded))
                    .foregroundStyle(Color(hex: "3B1C7A"))
            }
            .frame(width: 56, height: 56)
            .rotation3DEffect(.degrees(isFocused ? 14 : 0), axis: (x: 0, y: 1, z: 0), perspective: 0.5)

            configuration.label
                .foregroundStyle(Color.white)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 18)
        .padding(.vertical, 14)
        .background {
            ZStack {
                shape
                    .fill(Color(hex: "3B1C7A"))
                    .offset(y: 7)
                shape
                    .fill(LinearGradient(colors: [Color(hex: "7C3AED"), Color(hex: "DB2777")],
                                         startPoint: .topLeading,
                                         endPoint: .bottomTrailing))
                shape
                    .fill(LinearGradient(colors: [Color.white.opacity(0.28), Color.white.opacity(0)],
                                         startPoint: .top,
                                         endPoint: .center))
                shape
                    .strokeBorder(Color.white.opacity(isFocused ? 0.9 : 0.35), lineWidth: isFocused ? 2.5 : 1.2)
            }
        }
        .compositingGroup()
        .shadow(color: ShellTheme.pink.opacity(isFocused ? 0.7 : 0.3), radius: isFocused ? 28 : 12)
        .shadow(color: Color.black.opacity(0.4), radius: 10, x: 0, y: 10)
        // Shine over the finished, shadowed card, so the moving band doesn't
        // force both shadows to be re-blurred every frame.
        .shellShine(isActive: isFocused, cornerRadius: ShellTheme.cardRadius, period: 2.6, intensity: 0.45)
        .rotation3DEffect(.degrees(isFocused ? 6 : 0), axis: (x: 1, y: 0, z: 0), perspective: 0.5)
        .scaleEffect(configuration.isPressed ? 0.97 : (isFocused ? 1.06 : 1.0))
        .animation(.spring(response: 0.3, dampingFraction: 0.66), value: isFocused)
    }
}

// MARK: - Lobby: setup

/// Shown in a Game Night room's lobby before the night starts: kids mode,
/// length, and a preview of the lineup from the server's picker
/// (OneStopAPI.pick). "Start the night" sends exactly the previewed lineup,
/// so what is on screen is what gets played; if the preview could not load
/// (offline, older server) it sends none and the server builds one.
struct TVNightSetupPanel: View {
    let playerCount: Int
    let focusNamespace: Namespace.ID
    let onStart: (_ minutes: Int, _ kids: Bool, _ playlist: [String], _ party: NightPartyPayload?,
                  _ settings: [String: [String: String]]?, _ points: String) -> Void

    @State private var kids: Bool = false
    /// nil = a plain night; otherwise index into NightPartyOptions.occasions.
    @State private var occasionIndex: Int? = nil
    @State private var styleIndex: Int = 0
    @State private var minutes: Int = 45
    /// The guest of honour, typed on the TV's on-screen keyboard.
    @State private var honoree: String = ""
    /// How to say it, when the voice gets the name wrong.
    @State private var honoreeSaid: String = ""
    /// The lineup the host sees and can change: games, rounds and scoring.
    @State private var plan = NightPlan()
    @State private var allGames: [PickedGame] = []
    @State private var isLoading: Bool = false
    @State private var choosingOccasion: Bool = false
    @State private var choosingStyle: Bool = false
    @State private var choosingPoints: Bool = false
    @State private var showBuilder: Bool = false
    @State private var choosingSaved: Bool = false
    /// Lineups saved on this TV (SavedNights).
    @State private var saved: [SavedNight] = []
    @State private var restoredParty: Bool = false

    private static let lengths: [Int] = [30, 45, 60]
    private static let maxGames: Int = 8

    /// Picker suggestions need at least a duel's worth of players.
    private var pickerPlayers: Int { max(2, playerCount) }

    private var previewKey: String { "\(pickerPlayers)-\(kids)-\(minutes)-\(occasion != nil)" }

    private var previewSlots: [TVNightSlot] {
        TVNightSlot.slots(from: plan.playlist)
    }

    var body: some View {
        ShellGlassCard(cornerRadius: ShellTheme.cardRadius, tint: ShellTheme.pink, padding: 26) {
            VStack(alignment: .leading, spacing: 16) {
                HStack(spacing: 12) {
                    Image(systemName: "moon.stars.fill")
                        .font(.system(size: 26, weight: .bold, design: .rounded))
                        .foregroundStyle(ShellTheme.gold)
                    Text("GAME NIGHT")
                        .font(ShellTheme.eyebrow(22))
                        .tracking(5)
                        .foregroundStyle(Color.white)
                    Text("a playlist, one scoreboard")
                        .font(.system(size: 19, weight: .medium, design: .rounded))
                        .foregroundStyle(ShellTheme.textTertiary)
                        .lineLimit(1)
                }

                HStack(spacing: 10) {
                    ForEach(Self.lengths, id: \.self) { length in
                        Button {
                            minutes = length
                        } label: {
                            Text("\(length) min")
                        }
                        .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.cyan, isSelected: minutes == length))
                    }
                    Spacer(minLength: 8)
                    Button {
                        kids.toggle()
                    } label: {
                        Label(kids ? "Kids learning: On" : "Kids learning: Off",
                              systemImage: kids ? "checkmark.circle.fill" : "circle")
                    }
                    .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.mint, isSelected: kids))
                }

                partyRow

                previewSection
                    .frame(height: 96, alignment: .topLeading)

                HStack(spacing: 10) {
                    Button {
                        showBuilder = true
                    } label: {
                        Label("Pick games and rounds", systemImage: "slider.horizontal.3")
                    }
                    .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.cyan, isSelected: plan.settings != nil))

                    Button {
                        choosingPoints = true
                    } label: {
                        Label("Scoring: \(plan.points.title)", systemImage: "trophy")
                    }
                    .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.gold, isSelected: plan.points != .classic))

                    Button {
                        saved = SavedNights.all()
                        choosingSaved = true
                    } label: {
                        Label("Saved lineups", systemImage: "bookmark")
                    }
                    .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.mint, isSelected: false))
                }

                Button {
                    rememberParty()
                    onStart(minutes, kids, plan.playlist, partyPayload, plan.settings, plan.points.rawValue)
                } label: {
                    Label("Start the night", systemImage: "sparkles")
                }
                .buttonStyle(ShellPrimaryButtonStyle(tint: ShellTheme.pink))
                .prefersDefaultFocus(true, in: focusNamespace)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .task(id: previewKey) {
            await loadPreview()
        }
        .fullScreenCover(isPresented: $showBuilder) {
            TVNightBuilderView(plan: $plan, allGames: allGames) { showBuilder = false }
        }
        .confirmationDialog("Saved lineups", isPresented: $choosingSaved, titleVisibility: .visible) {
            Button("Save this lineup") {
                SavedNights.save(plan)
                saved = SavedNights.all()
            }
            ForEach(saved) { night in
                Button("Play: \(night.name)") {
                    withAnimation(.easeInOut(duration: 0.3)) {
                        plan = NightPlan.restored(night, from: allGames)
                    }
                }
            }
            if !saved.isEmpty {
                Button("Forget all saved lineups", role: .destructive) {
                    SavedNights.deleteAll()
                    saved = []
                }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text(saved.isEmpty ? "Nothing saved yet. Save tonight's games, rounds and scoring to play them again."
                               : "Bring back a lineup you saved, with its rounds and scoring.")
        }
        .onAppear(perform: restoreParty)
        .confirmationDialog("How should the night score?", isPresented: $choosingPoints,
                            titleVisibility: .visible) {
            ForEach(NightPoints.allCases) { mode in
                Button("\(mode.title): \(mode.hint)") { plan.points = mode }
            }
            Button("Cancel", role: .cancel) {}
        }
        .confirmationDialog("What's the occasion?", isPresented: $choosingOccasion,
                            titleVisibility: .visible) {
            ForEach(NightPartyOptions.occasions.indices, id: \.self) { index in
                Button(NightPartyOptions.occasions[index].title) { occasionIndex = index }
            }
            Button("No party, just games") { occasionIndex = nil }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("A party night opens with a welcome screen and a spoken lineup, and puts Never Have I Ever and Guess the Song first.")
        }
        .confirmationDialog("How should the host talk?", isPresented: $choosingStyle,
                            titleVisibility: .visible) {
            ForEach(NightPartyOptions.styles.indices, id: \.self) { index in
                Button(NightPartyOptions.styles[index].title) { styleIndex = index }
            }
            Button("Cancel", role: .cancel) {}
        }
    }

    /// The last party's name and host style, ready for the next one (the occasion
    /// itself stays off, so a plain night does not turn into a party by itself).
    private func restoreParty() {
        guard !restoredParty, let last = LastParty.load() else { return }
        restoredParty = true
        honoree = last.honoree
        honoreeSaid = last.honoreeSaid
        if let index = NightPartyOptions.styles.firstIndex(where: { $0.id == last.style }) {
            styleIndex = index
        }
    }

    private func rememberParty() {
        guard let occasion else { return }
        LastParty(occasion: occasion.id, honoree: honoree, honoreeSaid: honoreeSaid,
                  style: style.id, accent: "auto").save()
    }

    private var occasion: NightPartyChoice? {
        occasionIndex.map { NightPartyOptions.occasions[$0] }
    }

    private var style: NightPartyChoice { NightPartyOptions.styles[styleIndex] }

    /// The guest of honour's name is typed here (tvOS opens its keyboard), or on the
    /// host's phone; left blank the title just reads "Birthday Party".
    private var partyPayload: NightPartyPayload? {
        guard let occasion else { return nil }
        return NightPartyPayload(occasion: occasion.id,
                                 honoree: honoree.trimmingCharacters(in: .whitespacesAndNewlines),
                                 style: style.id, humor: "mix", nhiePack: "mix", nhieRounds: 10,
                                 honoreeSaid: honoreeSaid.trimmingCharacters(in: .whitespacesAndNewlines))
    }

    /// Make the night a party: pick the occasion, then the host style, from a list.
    private var partyRow: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 10) {
                Button {
                    choosingOccasion = true
                } label: {
                    Label(occasion.map { "Party: \($0.title)" } ?? "Make it a party",
                          systemImage: occasion?.symbol ?? "party.popper")
                }
                .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.pink, isSelected: occasion != nil))

                if occasion != nil {
                    Button {
                        choosingStyle = true
                    } label: {
                        Label("Host: \(style.title)", systemImage: style.symbol)
                    }
                    .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.gold, isSelected: false))
                }
            }
            if occasion != nil {
                HStack(spacing: 14) {
                    TextField("Name of the birthday person or guest of honour", text: $honoree)
                        .font(.system(size: 24, weight: .semibold, design: .rounded))
                        .accessibilityIdentifier("honoreeField")
                    TextField("Say it as (optional)", text: $honoreeSaid)
                        .font(.system(size: 22, weight: .medium, design: .rounded))
                        .accessibilityIdentifier("honoreeSaidField")
                }
                Text("Party games first, a welcome screen, jokes about every game, and a cheer for the name above.")
                    .font(.system(size: 18, weight: .medium, design: .rounded))
                    .foregroundStyle(ShellTheme.textTertiary)
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
            }
        }
    }

    @ViewBuilder
    private var previewSection: some View {
        if isLoading && plan.games.isEmpty {
            HStack(spacing: 12) {
                ProgressView()
                    .tint(ShellTheme.cyan)
                Text("Picking games for \(pickerPlayers) players…")
                    .font(.system(size: 20, weight: .medium, design: .rounded))
                    .foregroundStyle(ShellTheme.textSecondary)
            }
        } else if previewSlots.isEmpty {
            Text("The server will pick the games when the night starts")
                .font(.system(size: 20, weight: .medium, design: .rounded))
                .foregroundStyle(ShellTheme.textTertiary)
        } else {
            TVNightPlaylistStrip(slots: previewSlots, currentIndex: nil, tileSize: 58)
                .opacity(isLoading ? 0.5 : 1.0)
        }
    }

    private func loadPreview() async {
        isLoading = true
        async let everything: [PickedGame] = OneStopAPI.pickAll(players: pickerPlayers, kids: kids)
        let picked: [PickedGame] = await OneStopAPI.pick(players: pickerPlayers, kids: kids, minutes: minutes,
                                                          party: occasion != nil)
        let all: [PickedGame] = await everything
        if Task.isCancelled { return }
        withAnimation(.easeInOut(duration: 0.3)) {
            plan.games = Self.lineup(from: picked, totalMinutes: minutes)
            plan.picks = [:]
            allGames = all
        }
        isLoading = false
    }

    /// The picker's best-first list trimmed to roughly the night's length.
    static func lineup(from picked: [PickedGame], totalMinutes: Int) -> [PickedGame] {
        var result: [PickedGame] = []
        var spent: Int = 0
        for game in picked {
            if spent >= totalMinutes || result.count >= maxGames { break }
            if game.game == nil { continue }
            result.append(game)
            spent += max(1, game.minutes)
        }
        return result
    }
}

// MARK: - Game Night builder (host picks any games and rounds)

/// A game option the host is changing on the TV (the choices show in a dialog).
struct NightOptionEdit: Identifiable {
    let pick: PickedGame
    let option: PickedOption
    var id: String { pick.id + "." + option.key }
}

/// Full-screen editor for the night's lineup: reorder, remove, change the
/// rounds of each game, and add any other game. The TV has no keyboard, so
/// every choice is a button or a list.
struct TVNightBuilderView: View {
    @Binding var plan: NightPlan
    let allGames: [PickedGame]
    let onDone: () -> Void

    @State private var editing: NightOptionEdit? = nil

    private var addable: [PickedGame] {
        allGames.filter { $0.game != nil && !plan.contains($0.id) }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                HStack {
                    Text("YOUR GAME NIGHT")
                        .font(ShellTheme.eyebrow(26))
                        .tracking(6)
                        .foregroundStyle(Color.white)
                    Spacer()
                    Text("About \(plan.totalMinutes) minutes")
                        .font(.system(size: 24, weight: .semibold, design: .rounded))
                        .foregroundStyle(ShellTheme.textSecondary)
                }

                ForEach(Array(plan.games.enumerated()), id: \.element.id) { index, pick in
                    if let game = pick.game {
                        row(index: index, pick: pick, game: game)
                    }
                }

                if !addable.isEmpty && plan.games.count < NightPlan.maxGames {
                    Text("ADD A GAME")
                        .font(ShellTheme.eyebrow(20))
                        .tracking(5)
                        .foregroundStyle(ShellTheme.textTertiary)
                        .padding(.top, 8)
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 300), spacing: 14)], alignment: .leading, spacing: 14) {
                        ForEach(addable) { pick in
                            if let game = pick.game {
                                Button {
                                    _ = plan.add(pick)
                                } label: {
                                    Label(pick.fits == false ? "\(game.displayName) (\(pick.minPlayers)+)" : game.displayName,
                                          systemImage: game.sfSymbol)
                                }
                                .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.mint, isSelected: false))
                            }
                        }
                    }
                }

                Button(action: onDone) {
                    Label("Done", systemImage: "checkmark")
                }
                .buttonStyle(ShellPrimaryButtonStyle(tint: ShellTheme.pink))
                .padding(.top, 8)
            }
            .padding(60)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .background(Color.black.opacity(0.92).ignoresSafeArea())
        .confirmationDialog(editing?.option.label ?? "", isPresented: editDialogShown,
                            titleVisibility: .visible, presenting: editing) { edit in
            ForEach(edit.option.choices) { choice in
                Button(choice.label) { plan.set(choice.value, for: edit.option, in: edit.pick) }
            }
            Button("Cancel", role: .cancel) {}
        }
    }

    private var editDialogShown: Binding<Bool> {
        Binding(get: { editing != nil }, set: { if !$0 { editing = nil } })
    }

    private func row(index: Int, pick: PickedGame, game: GameID) -> some View {
        HStack(spacing: 14) {
            Text("\(index + 1)")
                .font(.system(size: 22, weight: .heavy, design: .rounded))
                .foregroundStyle(Color.black)
                .frame(width: 40, height: 40)
                .background(Circle().fill(ShellTheme.gold))
            VStack(alignment: .leading, spacing: 10) {
                Label(game.displayName, systemImage: game.sfSymbol)
                    .font(.system(size: 28, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                HStack(spacing: 10) {
                    ForEach(pick.options ?? []) { option in
                        Button {
                            editing = NightOptionEdit(pick: pick, option: option)
                        } label: {
                            Text(plan.caption(of: option, in: pick))
                        }
                        .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.cyan,
                                                          isSelected: plan.isChanged(option, in: pick)))
                    }
                }
            }
            Spacer(minLength: 12)
            Button {
                plan.move(pick.id, by: -1)
            } label: {
                Image(systemName: "chevron.up")
            }
            .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.textSecondary, isSelected: false))
            .disabled(index == 0)
            Button {
                plan.move(pick.id, by: 1)
            } label: {
                Image(systemName: "chevron.down")
            }
            .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.textSecondary, isSelected: false))
            .disabled(index == plan.games.count - 1)
            if plan.games.count > 1 {
                Button {
                    plan.remove(pick.id)
                } label: {
                    Image(systemName: "xmark")
                }
                .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.pink, isSelected: false))
            }
        }
    }
}

// MARK: - Lobby: night in progress

/// Shown in the lobby while a night runs: where we are in the playlist and
/// the scoreboard so far.
struct TVNightLobbyPanel: View {
    let night: GameNight
    /// Set once the party has begun: a button that makes the TV cheer for the guest of honour.
    var onCheer: (() -> Void)? = nil

    private var slots: [TVNightSlot] { TVNightSlot.slots(from: night.playlist) }

    private var cheerTitle: String {
        let name = night.party?.honoree.trimmingCharacters(in: .whitespaces) ?? ""
        return name.isEmpty ? "Cheer!" : "Cheer for \(name)"
    }

    private var progressText: String {
        let total: Int = night.playlist.count
        let number: Int = min(total, night.index + 1)
        if night.multiplier == 2 { return "Game \(number) of \(total), double points" }
        return "Game \(number) of \(total)"
    }

    var body: some View {
        ShellGlassCard(cornerRadius: ShellTheme.cardRadius, tint: ShellTheme.pink, padding: 26) {
            VStack(alignment: .leading, spacing: 16) {
                HStack(spacing: 12) {
                    Image(systemName: "moon.stars.fill")
                        .font(.system(size: 26, weight: .bold, design: .rounded))
                        .foregroundStyle(ShellTheme.gold)
                    Text("GAME NIGHT")
                        .font(ShellTheme.eyebrow(22))
                        .tracking(5)
                        .foregroundStyle(Color.white)
                    Spacer(minLength: 8)
                    Text(progressText)
                        .font(ShellTheme.display(22, weight: .bold))
                        .foregroundStyle(ShellTheme.cyan)
                }

                TVNightPlaylistStrip(slots: slots, currentIndex: night.index, tileSize: 58)
                    .frame(height: 96, alignment: .topLeading)

                TVNightStandingsMini(standings: night.standings, maxRows: 4)

                if let onCheer {
                    Button(action: onCheer) {
                        Label(cheerTitle, systemImage: "megaphone.fill")
                    }
                    .buttonStyle(ShellPillButtonStyle(accent: ShellTheme.pink, isSelected: false))
                    .accessibilityIdentifier("cheerButton")
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}
