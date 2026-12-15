import SwiftUI

// MARK: - Game Night on the phone
//
// Server: games/game_night.py + start_night / next_game / end_night in
// games/native_hub/socket_events.py. The night rides along in room_updated
// as Room.night. The host's phone plans and steers it; every phone sees the
// running scoreboard.

// MARK: Planner (host only, lobby, no night yet)

struct GameNightPlannerCard: View {
    let room: Room

    @State private var expanded = false
    @State private var kids = false
    @State private var minutes = 45
    /// The host's plan: games in order, rounds for each, and how it scores.
    @State private var plan = NightPlan()
    /// Every game, for the "Add a game" menu.
    @State private var allGames: [PickedGame] = []
    @State private var loading = false
    @State private var reloadToken = 0
    @State private var starting = false
    @State private var partyOn = false
    @State private var party = NightPartySettings()
    /// Lineups saved on this phone (SavedNights).
    @State private var saved: [SavedNight] = []
    @State private var restoredParty = false

    private static let minuteOptions = [30, 45, 60]

    private var playerCount: Int { max(1, room.players.count) }
    private var totalMinutes: Int { plan.totalMinutes }
    private var loadKey: String { "\(expanded)-\(kids)-\(minutes)-\(playerCount)-\(reloadToken)-\(partyOn)" }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            header

            if expanded {
                VStack(alignment: .leading, spacing: 14) {
                    Toggle(isOn: $kids) {
                        VStack(alignment: .leading, spacing: 2) {
                            Label("Kids learning mode", systemImage: "figure.and.child.holdinghands")
                                .font(.scaled(size: 15, weight: .bold, design: .rounded))
                                .foregroundStyle(Color.white.opacity(0.85))
                            Text("Only quizzes, puzzles, words and brain games, with kid-level questions")
                                .font(.system(.caption, design: .rounded))
                                .foregroundStyle(Color.white.opacity(0.55))
                        }
                    }
                    .tint(PhonePlayDesign.pink)

                    HStack(spacing: 8) {
                        Image(systemName: "clock.fill").foregroundStyle(Color.white.opacity(0.5))
                        ForEach(Self.minuteOptions, id: \.self) { m in
                            OneStopChip(title: "\(m) min", selected: minutes == m, tint: PhonePlayDesign.orange) {
                                minutes = m
                            }
                        }
                    }

                    playlistPreview

                    scoringPicker

                    Toggle(isOn: $partyOn) {
                        VStack(alignment: .leading, spacing: 2) {
                            Label("Make it a party", systemImage: "party.popper.fill")
                                .font(.scaled(size: 15, weight: .bold, design: .rounded))
                                .foregroundStyle(Color.white.opacity(0.85))
                            Text("A welcome screen on the TV, a spoken welcome and a lineup announcement")
                                .font(.system(.caption, design: .rounded))
                                .foregroundStyle(Color.white.opacity(0.55))
                        }
                    }
                    .tint(PhonePlayDesign.pink)

                    if partyOn {
                        NightPartyForm(settings: $party,
                                       hasNeverHaveIEver: plan.contains(GameID.neverHaveIEver.rawValue),
                                       hasGuessTheSong: plan.contains(GameID.guessTheSong.rawValue))
                    }

                    OneStopPrimaryButton(title: starting ? "Starting..." : "Start Game Night",
                                         systemImage: "sparkles",
                                         colors: OneStopTheme.nightGradient,
                                         enabled: !starting && !loading) {
                        start()
                    }
                }
                .transition(.opacity.combined(with: .move(edge: .top)))
            }
        }
        .oneStopCard(tint: PhonePlayDesign.purple)
        .animation(.spring(response: 0.4, dampingFraction: 0.85), value: expanded)
        .task(id: loadKey) { await loadPlaylist() }
        .onAppear(perform: restoreLastParty)
    }

    private var header: some View {
        Button {
            PhonePlayHaptics.tap()
            expanded.toggle()
        } label: {
            HStack(spacing: 12) {
                Image(systemName: "moon.stars.fill")
                    .font(.system(.title2, design: .rounded))
                    .foregroundStyle(LinearGradient(colors: OneStopTheme.nightGradient,
                                                    startPoint: .topLeading, endPoint: .bottomTrailing))
                    .symbolEffect(.bounce, value: expanded)
                VStack(alignment: .leading, spacing: 2) {
                    Text("Game Night")
                        .font(.scaled(size: 17, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white)
                    Text("A playlist of games with one big scoreboard")
                        .font(.system(.caption, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.55))
                }
                Spacer()
                Image(systemName: "chevron.down")
                    .font(.scaled(size: 15, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.5))
                    .rotationEffect(.degrees(expanded ? 180 : 0))
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }

    @ViewBuilder
    private var playlistPreview: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("TONIGHT'S PLAYLIST")
                    .font(.scaled(size: 12, weight: .heavy, design: .rounded))
                    .tracking(2)
                    .foregroundStyle(Color.white.opacity(0.5))
                Spacer()
                if loading {
                    ProgressView().scaleEffect(0.7).tint(.white.opacity(0.6))
                } else {
                    savedMenu
                    Button {
                        PhonePlayHaptics.tap()
                        reloadToken += 1
                    } label: {
                        Label("Shuffle", systemImage: "shuffle")
                            .font(.system(.caption, design: .rounded, weight: .semibold))
                            .foregroundStyle(PhonePlayDesign.orange)
                    }
                    .buttonStyle(.plain)
                }
            }

            if plan.games.isEmpty && !loading {
                Text("Add the games you want, or tap Shuffle and the TV will pick a balanced mix for \(playerCount) player\(playerCount == 1 ? "" : "s").")
                    .font(.system(.footnote, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.55))
            } else {
                ForEach(Array(plan.games.enumerated()), id: \.element.id) { index, pick in
                    if let game = pick.game {
                        playlistRow(index: index, pick: pick, game: game)
                    }
                }
                if totalMinutes > 0 {
                    Text("About \(totalMinutes) minutes, \(plan.games.count) game\(plan.games.count == 1 ? "" : "s")")
                        .font(.system(.caption, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.45))
                }
            }

            addGameMenu
        }
    }

    private func playlistRow(index: Int, pick: PickedGame, game: GameID) -> some View {
        HStack(spacing: 10) {
            Text("\(index + 1)")
                .font(.system(.caption, design: .rounded, weight: .heavy))
                .foregroundStyle(Color.black)
                .frame(width: 22, height: 22)
                .background(Circle().fill(PhonePlayDesign.orange))
            Image(systemName: game.sfSymbol)
                .foregroundStyle(Color.white.opacity(0.85))
                .frame(width: 24)
            VStack(alignment: .leading, spacing: 4) {
                Text(game.displayName)
                    .font(.scaled(size: 15, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                Text("\(plan.minutes(for: pick)) min")
                    .font(.system(.caption2, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.45))
                optionMenus(for: pick)
            }
            Spacer(minLength: 4)
            Button {
                PhonePlayHaptics.tap()
                withAnimation(.spring(response: 0.35, dampingFraction: 0.8)) {
                    plan.move(pick.id, by: -1)
                }
            } label: {
                Image(systemName: "chevron.up")
                    .foregroundStyle(Color.white.opacity(index == 0 ? 0.15 : 0.5))
            }
            .buttonStyle(.plain)
            .disabled(index == 0)
            .accessibilityLabel("Move \(game.displayName) up")
            Button {
                PhonePlayHaptics.tap()
                withAnimation(.spring(response: 0.35, dampingFraction: 0.8)) {
                    plan.move(pick.id, by: 1)
                }
            } label: {
                Image(systemName: "chevron.down")
                    .foregroundStyle(Color.white.opacity(index == plan.games.count - 1 ? 0.15 : 0.5))
            }
            .buttonStyle(.plain)
            .disabled(index == plan.games.count - 1)
            .accessibilityLabel("Move \(game.displayName) down")
            if plan.games.count > 1 {
                Button {
                    PhonePlayHaptics.tap()
                    withAnimation(.spring(response: 0.35, dampingFraction: 0.8)) {
                        plan.remove(pick.id)
                    }
                } label: {
                    Image(systemName: "xmark.circle.fill")
                        .foregroundStyle(Color.white.opacity(0.3))
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Remove \(game.displayName)")
            }
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous).fill(Color.white.opacity(0.05)))
        .transition(.asymmetric(insertion: .scale(scale: 0.9).combined(with: .opacity),
                                removal: .opacity))
    }

    /// One button per option the game has (rounds, time limit, decks, chips...),
    /// each opening that option's choices.
    @ViewBuilder
    private func optionMenus(for pick: PickedGame) -> some View {
        if let options = pick.options, !options.isEmpty {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 6) {
                    ForEach(options) { option in
                        Menu {
                            ForEach(option.choices) { choice in
                                Button {
                                    plan.set(choice.value, for: option, in: pick)
                                } label: {
                                    if choice.value == plan.value(of: option, in: pick) {
                                        Label(choice.label, systemImage: "checkmark")
                                    } else {
                                        Text(choice.label)
                                    }
                                }
                            }
                        } label: {
                            let changed = plan.isChanged(option, in: pick)
                            Text(plan.caption(of: option, in: pick))
                                .font(.system(.caption, design: .rounded, weight: .heavy))
                                .foregroundStyle(changed ? PhonePlayDesign.cyan : Color.white.opacity(0.6))
                                .padding(.horizontal, 10)
                                .padding(.vertical, 5)
                                .background(Capsule().fill((changed ? PhonePlayDesign.cyan : Color.white).opacity(0.14)))
                        }
                        .accessibilityLabel("\(option.label), \(plan.caption(of: option, in: pick))")
                    }
                }
            }
        }
    }

    /// Save this lineup, or bring back one saved before ("Our usual Friday").
    private var savedMenu: some View {
        Menu {
            Button {
                PhonePlayHaptics.tap()
                SavedNights.save(plan)
                saved = SavedNights.all()
            } label: {
                Label("Save this lineup", systemImage: "square.and.arrow.down")
            }
            .disabled(plan.games.isEmpty)
            if !saved.isEmpty {
                Section("Saved lineups") {
                    ForEach(saved) { night in
                        Button {
                            PhonePlayHaptics.tap()
                            withAnimation(.spring(response: 0.4, dampingFraction: 0.85)) {
                                plan = NightPlan.restored(night, from: allGames)
                            }
                        } label: {
                            Text(night.name)
                        }
                        .disabled(allGames.isEmpty)
                    }
                }
                Menu("Delete a saved lineup") {
                    ForEach(saved) { night in
                        Button(role: .destructive) {
                            SavedNights.delete(night.id)
                            saved = SavedNights.all()
                        } label: {
                            Text(night.name)
                        }
                    }
                }
            }
        } label: {
            Label("Saved", systemImage: "bookmark")
                .font(.system(.caption, design: .rounded, weight: .semibold))
                .foregroundStyle(PhonePlayDesign.cyan)
        }
        .padding(.trailing, 10)
        .onAppear { saved = SavedNights.all() }
    }

    /// Any game can join the night, even one that suits a different group size.
    @ViewBuilder
    private var addGameMenu: some View {
        let addable = allGames.filter { $0.game != nil && !plan.contains($0.id) }
        if !addable.isEmpty && plan.games.count < NightPlan.maxGames {
            Menu {
                ForEach(addable) { pick in
                    if let game = pick.game {
                        Button {
                            withAnimation(.spring(response: 0.35, dampingFraction: 0.8)) {
                                _ = plan.add(pick)
                            }
                        } label: {
                            if pick.fits == false {
                                Text("\(game.displayName) (\(pick.minPlayers) to \(pick.maxPlayers) players)")
                            } else {
                                Label(game.displayName, systemImage: game.sfSymbol)
                            }
                        }
                    }
                }
            } label: {
                Label("Add a game", systemImage: "plus.circle.fill")
                    .font(.scaled(size: 15, weight: .bold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.orange)
            }
        }
    }

    private var scoringPicker: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("SCORING")
                .font(.scaled(size: 12, weight: .heavy, design: .rounded))
                .tracking(2)
                .foregroundStyle(Color.white.opacity(0.5))
            HStack(spacing: 8) {
                ForEach(NightPoints.allCases) { mode in
                    OneStopChip(title: mode.title, selected: plan.points == mode, tint: PhonePlayDesign.cyan) {
                        plan.points = mode
                    }
                }
            }
            Text(plan.points.hint)
                .font(.system(.caption, design: .rounded))
                .foregroundStyle(Color.white.opacity(0.55))
        }
    }

    /// Mirrors games/game_night.build_playlist closely enough for a preview:
    /// best-fit games first, about `minutes` long, at most 8. Only ids this
    /// build knows are kept (an unknown id would not decode on the phones).
    private func loadPlaylist() async {
        guard expanded else { loading = false; return }
        loading = true
        async let everything = OneStopAPI.pickAll(players: playerCount, kids: kids)
        let picks = await OneStopAPI.pick(players: playerCount, kids: kids, minutes: nil, party: partyOn)
        let all = await everything
        guard !Task.isCancelled else { return }
        var out: [PickedGame] = []
        var spent = 0
        for pick in picks {
            if spent >= minutes || out.count >= 8 { break }
            guard pick.game != nil, !out.contains(where: { $0.id == pick.id }) else { continue }
            out.append(pick)
            spent += pick.minutes
        }
        withAnimation(.spring(response: 0.4, dampingFraction: 0.85)) {
            plan.games = out
            plan.picks = [:]
            allGames = all
        }
        loading = false
    }

    /// Bring back the last party's occasion, name and host style.
    private func restoreLastParty() {
        guard !restoredParty, let last = LastParty.load() else { return }
        restoredParty = true
        party.occasion = last.occasion
        party.honoree = last.honoree
        party.honoreeSaid = last.honoreeSaid
        party.style = last.style
        party.accent = last.accent
    }

    private func start() {
        starting = true
        if partyOn {
            LastParty(occasion: party.occasion, honoree: party.honoree, honoreeSaid: party.honoreeSaid,
                      style: party.style, accent: party.accent).save()
        }
        let ids = plan.playlist
        OneStopEvents.startNight(StartNightPayload(roomCode: room.code,
                                                   playlist: ids.isEmpty ? nil : ids,
                                                   minutes: minutes,
                                                   kids: kids,
                                                   party: partyOn ? party.payload : nil,
                                                   settings: plan.settings,
                                                   points: plan.points.rawValue))
        // room_updated swaps this card for the running scoreboard; re-enable
        // the button in case the server refused (e.g. no games fit).
        Task {
            try? await Task.sleep(nanoseconds: 4_000_000_000)
            starting = false
        }
    }
}

// MARK: Running night (lobby, everyone)

struct GameNightStatusCard: View {
    let room: Room
    let night: GameNight
    let isHost: Bool
    /// This phone's seat (ControllerRootViewModel.playerID), which is the
    /// device id for the first phone on a device and a seat of its own for
    /// a second phone sharing that id.
    var myID: String = AppConstants.deviceID

    @State private var confirmEnd = false

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 10) {
                Image(systemName: night.finished ? "crown.fill" : "moon.stars.fill")
                    .font(.system(.title2, design: .rounded))
                    .foregroundStyle(LinearGradient(colors: OneStopTheme.nightGradient,
                                                    startPoint: .topLeading, endPoint: .bottomTrailing))
                    .symbolEffect(.pulse, isActive: !night.finished)
                VStack(alignment: .leading, spacing: 2) {
                    Text(night.finished ? "Game Night is over" : "Game Night")
                        .font(.scaled(size: 17, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white)
                    Text(subtitle)
                        .font(.system(.caption, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.55))
                }
                Spacer()
            }

            if let party = night.party, !party.welcomed, !night.finished {
                NightBeginPartyRow(room: room, party: party, isHost: isHost)
            }

            if night.finished {
                if let champ = night.champion {
                    NightChampionBanner(standing: champ)
                }
            } else {
                NightPlaylistStrip(night: night)
                upNext
            }

            if !night.standings.isEmpty {
                NightStandingsList(standings: night.standings,
                                   limit: night.finished ? 8 : 5, myID: myID)
            }

            if isHost, let party = night.party, party.welcomed, !night.finished {
                OneStopSecondaryButton(title: cheerTitle(party), systemImage: "megaphone.fill",
                                       tint: PhonePlayDesign.pink) {
                    OneStopEvents.cheer(roomCode: room.code)
                }
            }

            if isHost {
                if night.finished {
                    OneStopSecondaryButton(title: "Close Game Night", systemImage: "xmark.circle", tint: PhonePlayDesign.pink) {
                        OneStopEvents.endNight(roomCode: room.code)
                    }
                } else {
                    HStack(spacing: 10) {
                        OneStopSecondaryButton(title: night.next == nil ? "Finish night" : "Skip game",
                                               systemImage: "forward.fill", tint: PhonePlayDesign.orange) {
                            OneStopEvents.nextGame(roomCode: room.code)
                        }
                        OneStopSecondaryButton(title: "End night", systemImage: "stop.fill", tint: PhonePlayDesign.pink) {
                            confirmEnd = true
                        }
                    }
                }
            }
        }
        .oneStopCard(tint: PhonePlayDesign.purple)
        .confirmationDialog("End Game Night now?", isPresented: $confirmEnd, titleVisibility: .visible) {
            Button("End night", role: .destructive) { OneStopEvents.endNight(roomCode: room.code) }
            Button("Keep playing", role: .cancel) {}
        } message: {
            Text("The scoreboard is cleared for everyone.")
        }
    }

    /// "Cheer for Venkat" (the guest of honour), or just "Cheer!".
    private func cheerTitle(_ party: NightParty) -> String {
        let name = party.honoree.trimmingCharacters(in: .whitespaces)
        return name.isEmpty ? "Cheer!" : "Cheer for \(name)"
    }

    private var subtitle: String {
        if night.finished {
            let n = night.gamesPlayed
            return n == 1 ? "1 game played" : "\(n) games played"
        }
        let base = "Game \(min(night.index + 1, night.playlist.count)) of \(night.playlist.count)"
        return night.multiplier == 2 ? base + ", double points" : base
    }

    @ViewBuilder
    private var upNext: some View {
        let current = night.current.flatMap { GameID(rawValue: $0) }
        VStack(alignment: .leading, spacing: 8) {
            if let current {
                NightGameRow(label: "UP NOW", game: current, highlight: true)
            }
            if let next = night.nextGame {
                NightGameRow(label: "THEN", game: next, highlight: false)
            } else if current != nil {
                Text("Last game of the night")
                    .font(.system(.caption, design: .rounded, weight: .semibold))
                    .foregroundStyle(PhonePlayDesign.orange)
            }
        }
    }
}

// MARK: Between games (results screen)

/// Shown on the phone's results screen while a Game Night is on: the
/// running standings, and for the host the Next game / End night controls
/// (they replace Play Again, which would replay the same game).
struct GameNightResultsPanel: View {
    let room: Room
    let night: GameNight
    let isHost: Bool
    var myID: String = AppConstants.deviceID

    @State private var confirmEnd = false
    @State private var sent = false

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 8) {
                Image(systemName: night.finished ? "crown.fill" : "moon.stars.fill")
                    .foregroundStyle(LinearGradient(colors: OneStopTheme.nightGradient,
                                                    startPoint: .topLeading, endPoint: .bottomTrailing))
                Text(night.finished ? "Game Night champion" : "Game Night standings")
                    .font(.scaled(size: 15, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white)
                Spacer()
                Text("\(night.gamesPlayed)/\(night.playlist.count)")
                    .font(.system(.caption, design: .rounded).monospacedDigit())
                    .foregroundStyle(Color.white.opacity(0.5))
            }

            if night.finished, let champ = night.champion {
                NightChampionBanner(standing: champ)
            }
            if !night.standings.isEmpty {
                NightStandingsList(standings: night.standings,
                                   limit: night.finished ? 5 : 3, myID: myID)
            }

            if isHost {
                if night.finished {
                    OneStopPrimaryButton(title: "Close Game Night", systemImage: "checkmark.circle.fill",
                                         colors: OneStopTheme.nightGradient) {
                        OneStopEvents.endNight(roomCode: room.code)
                    }
                } else {
                    OneStopPrimaryButton(title: nextTitle, systemImage: "forward.fill",
                                         colors: OneStopTheme.nightGradient, enabled: !sent) {
                        sent = true
                        OneStopEvents.nextGame(roomCode: room.code)
                        Task {
                            try? await Task.sleep(nanoseconds: 3_000_000_000)
                            sent = false
                        }
                    }
                    Button {
                        PhonePlayHaptics.tap()
                        confirmEnd = true
                    } label: {
                        Text("End night early")
                            .font(.system(.footnote, design: .rounded, weight: .semibold))
                            .foregroundStyle(Color.white.opacity(0.55))
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.plain)
                }
            } else if !night.finished {
                HStack(spacing: 8) {
                    ProgressView().scaleEffect(0.8).tint(.white.opacity(0.5))
                    Text(waitingText)
                        .font(.system(.footnote, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.6))
                }
            }
        }
        .oneStopCard(tint: PhonePlayDesign.purple, padding: 14)
        .confirmationDialog("End Game Night now?", isPresented: $confirmEnd, titleVisibility: .visible) {
            Button("End night", role: .destructive) { OneStopEvents.endNight(roomCode: room.code) }
            Button("Keep playing", role: .cancel) {}
        }
    }

    private var waitingText: String {
        if let next = night.nextGame { return "Next up: \(next.displayName)" }
        return "Waiting for the host"
    }

    private var nextTitle: String {
        if let next = night.nextGame { return "Next game: \(next.displayName)" }
        return night.next == nil ? "Crown the champion" : "Next game"
    }
}

// MARK: - Pieces

struct NightGameRow: View {
    let label: String
    let game: GameID
    let highlight: Bool

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: game.sfSymbol)
                .font(.system(.title3, design: .rounded))
                .foregroundStyle(Color.white)
                .frame(width: 40, height: 40)
                .background(
                    RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
                        .fill(highlight
                              ? AnyShapeStyle(LinearGradient(colors: OneStopTheme.nightGradient,
                                                             startPoint: .topLeading, endPoint: .bottomTrailing))
                              : AnyShapeStyle(Color.white.opacity(0.08)))
                )
            VStack(alignment: .leading, spacing: 2) {
                Text(label)
                    .font(.scaled(size: 11, weight: .heavy, design: .rounded))
                    .tracking(1.5)
                    .foregroundStyle(Color.white.opacity(0.5))
                Text(game.displayName)
                    .font(.scaled(size: 15, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white)
            }
            Spacer()
        }
    }
}

/// One dot per playlist game: done, current, upcoming.
struct NightPlaylistStrip: View {
    let night: GameNight

    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            strip.padding(.vertical, 4).padding(.horizontal, 2)
        }
    }

    private var strip: some View {
        HStack(spacing: 6) {
            ForEach(Array(night.playlist.enumerated()), id: \.offset) { i, gid in
                let done = i < night.index
                let current = i == night.index
                Image(systemName: GameID(rawValue: gid)?.sfSymbol ?? "questionmark")
                    .font(.system(.caption, design: .rounded, weight: .bold))
                    .foregroundStyle(current ? Color.black : Color.white.opacity(done ? 0.4 : 0.8))
                    .frame(width: 30, height: 30)
                    .background(
                        Circle().fill(current ? PhonePlayDesign.orange : Color.white.opacity(done ? 0.04 : 0.1))
                    )
                    .overlay(
                        Circle().strokeBorder(PhonePlayDesign.orange.opacity(current ? 0 : (done ? 0 : 0.3)), lineWidth: 1)
                    )
                    .scaleEffect(current ? 1.12 : 1)
            }
        }
        .animation(.spring(response: 0.4, dampingFraction: 0.7), value: night.index)
    }
}

struct NightStandingsList: View {
    let standings: [NightStanding]
    var limit: Int = 5
    var myID: String = AppConstants.deviceID

    var body: some View {
        VStack(spacing: 6) {
            ForEach(Array(standings.prefix(limit))) { row in
                let me = row.playerID == myID
                HStack(spacing: 10) {
                    Text("\(row.rank)")
                        .font(.system(.caption, design: .rounded, weight: .heavy))
                        .foregroundStyle(row.rank <= 3 ? Color.black : Color.white.opacity(0.7))
                        .frame(width: 24, height: 24)
                        .background(Circle().fill(Self.rankColor(row.rank)))
                    Text(row.name)
                        .font(.system(.subheadline, design: .rounded, weight: me ? .bold : .regular))
                        .foregroundStyle(me ? PhonePlayDesign.cyan : Color.white)
                        .lineLimit(1)
                    if row.isBot ?? false {
                        Text("BOT").font(.system(.caption2, design: .rounded)).foregroundStyle(PhonePlayDesign.orange)
                    }
                    if me {
                        Text("YOU").font(.scaled(size: 11, weight: .heavy, design: .rounded)).foregroundStyle(PhonePlayDesign.cyan)
                    }
                    Spacer()
                    Text("\(row.points) pts")
                        .font(.system(.subheadline, design: .rounded, weight: .bold).monospacedDigit())
                        .foregroundStyle(Color.white)
                        .contentTransition(.numericText())
                }
                .padding(.horizontal, 12)
                .padding(.vertical, 7)
                .background(
                    RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
                        .fill(me ? PhonePlayDesign.cyan.opacity(0.12) : Color.white.opacity(0.04))
                )
            }
            if standings.count > limit {
                Text("+ \(standings.count - limit) more")
                    .font(.system(.caption2, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.4))
            }
        }
        .animation(.spring(response: 0.45, dampingFraction: 0.8), value: standings)
    }

    static func rankColor(_ rank: Int) -> Color {
        switch rank {
        case 1: return PhonePlayDesign.yellow
        case 2: return Color(white: 0.8)
        case 3: return PhonePlayDesign.orange
        default: return Color.white.opacity(0.1)
        }
    }
}

struct NightChampionBanner: View {
    let standing: NightStanding

    @State private var glow = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        HStack(spacing: 14) {
            Image(systemName: "crown.fill")
                .font(.scaled(size: 30, weight: .bold, design: .rounded))
                .foregroundStyle(PhonePlayDesign.yellow)
                .shadow(color: PhonePlayDesign.yellow.opacity(glow ? 0.8 : 0.2), radius: glow ? 12 : 4)
                .symbolEffect(.bounce, value: glow)
            VStack(alignment: .leading, spacing: 2) {
                Text("CHAMPION")
                    .font(.scaled(size: 11, weight: .heavy, design: .rounded))
                    .tracking(2)
                    .foregroundStyle(PhonePlayDesign.yellow.opacity(0.8))
                Text(standing.name)
                    .font(.scaled(size: 22, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                Text("\(standing.points) night points")
                    .font(.system(.caption, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.6))
            }
            Spacer()
        }
        .padding(14)
        .background(
            RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                .fill(LinearGradient(colors: [PhonePlayDesign.yellow.opacity(0.25), PhonePlayDesign.orange.opacity(0.12)],
                                     startPoint: .topLeading, endPoint: .bottomTrailing))
        )
        .onAppear {
            guard !reduceMotion else { return }
            withAnimation(.easeInOut(duration: 1.2).repeatForeverUnlessReduced(autoreverses: true)) { glow = true }
        }
    }
}
