import SwiftUI

// MARK: - Phone Play root and home
//
// This is the app's home screen (ControllerScreen.join). Top to bottom:
// today's pick with its one yellow button, "Play on TV" (opens the join
// sheet), the last games played, the party games with Road Trip Quiz
// (Travel Mode) as a wide card, today's five short habits, the rope levels, and the arcade.

struct PhonePlayRootView: View {
    @EnvironmentObject var vm: ControllerRootViewModel
    @ObservedObject var play: PhonePlayViewModel

    var body: some View {
        ZStack {
            PhonePlayDesign.bg.ignoresSafeArea()
            content
                .transition(.asymmetric(insertion: .move(edge: .trailing).combined(with: .opacity),
                                        removal: .opacity))
        }
        .animation(PhonePlayDesign.smooth, value: play.active)
    }

    @ViewBuilder
    private var content: some View {
        if play.active == .headsUp, let game = play.headsUp {
            HeadsUpRootView(game: game, onExit: play.closeGame)
        } else if play.active == .guessSong, let game = play.guessSong {
            GuessSongRootView(game: game, onExit: play.closeGame)
        } else if play.active == .spy, let game = play.spy {
            SpyRootView(game: game, onExit: play.closeGame)
        } else if play.active == .alteredMemory, let game = play.alteredMemory {
            AlteredMemoryRootView(game: game, onExit: play.closeGame,
                                  onSolo: { play.open(.shelfOfDay) })
        } else if play.active == .shelfOfDay, let game = play.shelfOfDay {
            ShelfDailyRootView(game: game, onExit: play.closeGame)
        } else if play.active == .kolamOfDay, let game = play.kolamOfDay {
            KolamSoloRootView(game: game, onExit: play.closeGame)
        } else if play.active == .ropes, let game = play.ropes {
            RopeSoloRootView(game: game, onExit: play.closeGame)
        } else if play.active == .mafia, let game = play.mafia {
            MafiaRootView(game: game, onExit: play.closeGame)
        } else if play.active == .daily, let game = play.daily {
            DailyRootView(game: game, onExit: play.closeGame)
        } else if play.active == .truthOrDare, let game = play.truthOrDare {
            TruthDareRootView(game: game, onExit: play.closeGame)
        } else if play.active == .wouldYouRather, let game = play.wouldYouRather {
            WouldRatherRootView(game: game, onExit: play.closeGame)
        } else if play.active == .hotPotato, let game = play.hotPotato {
            HotPotatoRootView(game: game, onExit: play.closeGame)
        } else if play.active == .pointAt, let game = play.pointAt {
            PointAtRootView(game: game, onExit: play.closeGame)
        } else if play.active == .wordOfDay, let game = play.wordOfDay {
            WordDayRootView(game: game, onExit: play.closeGame)
        } else if play.active == .arcade, let game = play.arcade {
            PocketArcadeRootView(game: game, onExit: play.closeGame)
        } else if play.active == .mindGym, let game = play.mindGym {
            NeuroPulseRootView(game: game, onExit: play.closeGame)
        } else {
            PhonePlayHomeView(play: play,
                              resumableRoomCode: vm.resumableRoomCode,
                              onPlayOnTV: vm.openJoinSheet,
                              onResumeTV: vm.resumeTVGame,
                              onDismissResume: { vm.forgetResumableRoom() },
                              onRoadTrip: vm.startTravel)
        }
    }
}

struct PhonePlayHomeView: View {
    @ObservedObject var play: PhonePlayViewModel
    /// Non-nil when the phone was seated in a TV room when the app last
    /// went away: shows the "Back to your TV game" banner.
    let resumableRoomCode: String?
    let onPlayOnTV: () -> Void
    let onResumeTV: () -> Void
    let onDismissResume: () -> Void
    /// Opens Road Trip Quiz (Travel Mode).
    let onRoadTrip: () -> Void

    @State private var appeared: Bool = false
    @State private var today = PhoneTodayState(mindGymPulse: nil, mindGymStep: nil, mindGymStreak: 0,
                                               quickCorrect: nil, quickStreak: 0, wordSeen: false)
    @State private var recents: [PhoneRecentItem] = []
    @State private var groupSize: PhoneGroupSize? = PhoneGroupSize.saved
    @State private var ropeStars: [Int] = RopeLevelStore.stars
    @State private var showStats = false
    /// How far "pick another" has moved on from today's pick.
    @State private var pickOffset: Int = 0

    private let partyGames: [PhonePlayGame] = PhonePlayGame.allCases
        .filter { !$0.isSolo && $0.isGridCard }

    /// Two columns on an iPhone, more on a wider screen.
    private let columns: [GridItem] = [GridItem(.adaptive(minimum: 150), spacing: 14)]
    private let arcadeColumns: [GridItem] = [
        GridItem(.flexible(), spacing: 10),
        GridItem(.flexible(), spacing: 10),
        GridItem(.flexible(), spacing: 10),
    ]

    var body: some View {
        ScrollView {
            VStack(spacing: 0) {
                PhoneHomeHero(game: todaysPick,
                              appeared: appeared,
                              onStats: { showStats = true },
                              onPlay: { play.open(todaysPick) },
                              onAnother: pickAnother)

                VStack(spacing: 28) {
                    VStack(spacing: 14) {
                        if let code = resumableRoomCode {
                            PhoneHomeResumeBanner(code: code, onResume: onResumeTV, onDismiss: onDismissResume)
                                .transition(.move(edge: .top).combined(with: .opacity))
                        }
                        PhoneHomeTVEntry(appeared: appeared, action: onPlayOnTV)
                    }

                    if !recents.isEmpty {
                        PhoneContinueRow(items: recents, onOpen: play.openRecent)
                    }

                    partySection

                    PhoneTodayCard(state: today,
                                   onMindGym: { play.open(.mindGym) },
                                   onQuick: { play.open(.daily) },
                                   onWord: { play.open(.wordOfDay) },
                                   onShelf: { play.open(.shelfOfDay) },
                                   onKolam: { play.open(.kolamOfDay) },
                                   onMindScore: play.openMindScore)
                        .rumpusScrollPop()

                    RopeHomeCard(stars: ropeStars) { play.open(.ropes) }
                        .rumpusScrollPop()

                    arcadeSection

                    Text("Phone games work offline. No TV or Wi-Fi needed.")
                        .font(.scaled(size: 13, weight: .semibold, design: .rounded))
                        .foregroundStyle(PhonePlayDesign.text2)
                }
                .padding(.horizontal, 20)
                .padding(.top, 24)
                .padding(.bottom, 34)
                .animation(PhonePlayDesign.smooth, value: resumableRoomCode)
            }
        }
        .scrollIndicators(.hidden)
        // Keeps the clock readable once cards scroll up behind it.
        .overlay(alignment: .top) {
            Color.clear
                .frame(height: 0)
                .background(
                    LinearGradient(colors: [PhonePlayDesign.bg.opacity(0.7), PhonePlayDesign.bg.opacity(0)],
                                   startPoint: .top, endPoint: .bottom)
                        .ignoresSafeArea(edges: .top)
                )
                .allowsHitTesting(false)
        }
        .sheet(isPresented: $showStats) {
            PhoneStatsSheet(today: today)
        }
        .onAppear {
            today = PhoneTodayState.load()
            ropeStars = RopeLevelStore.stars
            recents = PhonePlayRecents.ids.compactMap(PhoneRecentItem.from)
            withAnimation(PhonePlayDesign.pop) {
                appeared = true
            }
        }
    }

    // MARK: Sections

    private var partySection: some View {
        VStack(spacing: 14) {
            RumpusSectionTitle(text: "Party games")
            PhoneGroupSizePicker(size: $groupSize)

            LazyVGrid(columns: columns, spacing: 14) {
                ForEach(Array(sortedPartyGames.enumerated()), id: \.element.id) { pair in
                    let note: String? = groupSize?.note(for: pair.element)
                    PhonePlayGameCard(info: PhonePlayCardInfo(game: pair.element),
                                      badge: note ?? badge(for: pair.element),
                                      badgeIsLoud: note == nil,
                                      index: pair.offset,
                                      appeared: appeared) {
                        play.open(pair.element)
                    }
                    .opacity(note == nil ? 1 : 0.45)
                    .rumpusScrollPop()
                }
            }

            // Travel Mode, as a party game: one phone reads riddles
            // and quiz questions aloud for the whole car.
            PhoneWideArtCard(art: .roadTrip,
                             eyebrow: "Hands-free",
                             title: "Road Trip Quiz",
                             detail: "Riddles and quizzes, read aloud",
                             action: onRoadTrip)
                .rumpusScrollPop()
        }
    }

    private var arcadeSection: some View {
        VStack(spacing: 14) {
            RumpusSectionTitle(text: "Arcade")
            LazyVGrid(columns: arcadeColumns, spacing: 10) {
                ForEach(PocketArcadeGame.allCases) { game in
                    PhoneArcadeTile(game: game, best: arcadeBadge(for: game)) {
                        play.openArcade(game)
                    }
                    .rumpusScrollPop()
                }
            }
        }
    }

    // MARK: Today's pick

    /// The games worth offering to this group, in home-grid order.
    private var pickable: [PhonePlayGame] {
        guard let size = groupSize else { return partyGames }
        let fitting = partyGames.filter { size.fits($0) }
        return fitting.isEmpty ? partyGames : fitting
    }

    /// A different game each day, the same one all day.
    private var todaysPick: PhonePlayGame {
        let day = Calendar.current.ordinality(of: .day, in: .era, for: Date()) ?? 0
        return pickable[(day + pickOffset) % pickable.count]
    }

    private func pickAnother() {
        PhonePlayHaptics.tap()
        withAnimation(RumpusMotion.reduce ? nil : PhonePlayDesign.pop) { pickOffset += 1 }
    }

    /// The party games, the ones that suit the chosen group size first.
    private var sortedPartyGames: [PhonePlayGame] {
        guard let size = groupSize else { return partyGames }
        return partyGames.filter { size.fits($0) } + partyGames.filter { !size.fits($0) }
    }

    /// The best score so far, once there is one.
    private func arcadeBadge(for game: PocketArcadeGame) -> String? {
        switch game {
        case .lights:
            let best = PocketArcadeStore.bestLights
            return best > 0 ? "Best \(best)" : nil
        case .rush:
            let best = PocketArcadeStore.bestRush
            return best > 0 ? "Best " + PocketArcadeStore.rushText(best) : nil
        case .twenty48:
            let best = PocketArcadeStore.bestTiles
            return best > 0 ? "Best \(best)" : nil
        }
    }

    private func badge(for game: PhonePlayGame) -> String? {
        game == .alteredMemory ? "New" : nil
    }
}

// MARK: - Cards

/// What a party game card shows.
struct PhonePlayCardInfo {
    let title: String
    let blurb: String
    let symbol: String
    let art: RumpoArt?
    let players: String
    /// About how long a sitting takes ("5 min").
    let minutes: String

    init(game: PhonePlayGame) {
        title = game.title
        blurb = game.blurb
        symbol = game.symbol
        art = game.art
        players = game.players
        minutes = game.minutes
    }
}

/// One party game: Rumpo playing it, its name, and who it is for.
private struct PhonePlayGameCard: View {
    let info: PhonePlayCardInfo
    let badge: String?
    let badgeIsLoud: Bool
    let index: Int
    let appeared: Bool
    let action: () -> Void

    var body: some View {
        Button {
            PhonePlayHaptics.tap()
            action()
        } label: {
            VStack(alignment: .leading, spacing: 0) {
                picture
                    .frame(maxWidth: .infinity)
                    .frame(height: 138)
                VStack(alignment: .leading, spacing: 3) {
                    Text(info.title)
                        .font(.scaled(size: 19, weight: .black, design: .rounded))
                        .foregroundStyle(Color.white)
                        .lineLimit(2)
                        .minimumScaleFactor(0.7)
                        .multilineTextAlignment(.leading)
                    Text("\(info.minutes)  \u{00B7}  \(info.players)")
                        .font(.scaled(size: 12, weight: .bold, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.78))
                        .lineLimit(1)
                        .minimumScaleFactor(0.7)
                }
                .frame(maxWidth: .infinity, minHeight: 66, alignment: .topLeading)
                .padding(.horizontal, 14)
                .padding(.top, 6)
                .padding(.bottom, 10)
            }
            .background(RumpusScene())
            .overlay(alignment: .topLeading) {
                if let badge {
                    RumpusTag(text: badge, loud: badgeIsLoud)
                        .padding(10)
                }
            }
            .contentShape(RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous))
        }
        .buttonStyle(PhonePlayPressStyle())
        .accessibilityLabel([info.title, badge, info.minutes, info.players].compactMap { $0 }.joined(separator: ", "))
        .accessibilityHint(info.blurb)
        .scaleEffect(appeared ? 1 : 0.85)
        .opacity(appeared ? 1 : 0)
        .animation(PhonePlayDesign.pop.delay(Double(index) * 0.05), value: appeared)
    }

    @ViewBuilder
    private var picture: some View {
        if let art = info.art {
            RumpoView(art: art)
                .padding(.top, 8)
        } else {
            Image(systemName: info.symbol)
                .font(.scaled(size: 44, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white)
        }
    }
}

/// A full-width card with its picture on the right: Play on TV, Road Trip.
struct PhoneWideArtCard: View {
    let art: RumpoArt
    var eyebrow: String? = nil
    let title: String
    let detail: String
    let action: () -> Void

    var body: some View {
        Button {
            PhonePlayHaptics.tap()
            action()
        } label: {
            HStack(spacing: 4) {
                VStack(alignment: .leading, spacing: 5) {
                    if let eyebrow {
                        Text(eyebrow.uppercased())
                            .font(.scaled(size: 11, weight: .heavy, design: .rounded))
                            .tracking(1.4)
                            .foregroundStyle(RumpusLook.accent)
                    }
                    Text(title)
                        .font(.scaled(size: 24, weight: .black, design: .rounded))
                        .foregroundStyle(Color.white)
                        .lineLimit(2)
                        .minimumScaleFactor(0.7)
                    Text(detail)
                        .font(.scaled(size: 13, weight: .bold, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.78))
                        .lineLimit(2)
                        .minimumScaleFactor(0.8)
                }
                .multilineTextAlignment(.leading)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.vertical, 18)

                RumpoView(art: art)
                    .frame(width: 138, height: 124)
            }
            .padding(.leading, 18)
            .padding(.trailing, 8)
            .background(RumpusScene())
            .contentShape(RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous))
        }
        .buttonStyle(PhonePlayPressStyle())
        .accessibilityLabel("\(title). \(detail)")
    }
}

/// One arcade game: its toy, its name, and your best once there is one.
private struct PhoneArcadeTile: View {
    let game: PocketArcadeGame
    let best: String?
    let action: () -> Void

    var body: some View {
        Button {
            PhonePlayHaptics.tap()
            action()
        } label: {
            VStack(spacing: 6) {
                RumpoView(art: game.art)
                    .frame(height: 74)
                Text(game.title)
                    .font(.scaled(size: 14, weight: .black, design: .rounded))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
                Text(best ?? "2 min")
                    .font(.scaled(size: 12, weight: .bold, design: .rounded))
                    .foregroundStyle(best == nil ? Color.white.opacity(0.78) : RumpusLook.accent)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
            }
            .frame(maxWidth: .infinity)
            .padding(.horizontal, 8)
            .padding(.top, 10)
            .padding(.bottom, 12)
            .background(RumpusScene(radius: PhonePlayDesign.buttonRadius))
        }
        .buttonStyle(PhonePlayPressStyle())
        .accessibilityLabel("\(game.title), \(best ?? "2 min")")
        .accessibilityHint(game.blurb)
    }
}
