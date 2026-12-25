import SwiftUI

// MARK: - Shared Kolam for one: screens

private let kolamColors: [Color] = [PhonePlayDesign.pink, PhonePlayDesign.orange]

struct KolamSoloRootView: View {
    @ObservedObject var game: KolamSoloViewModel
    let onExit: () -> Void

    private var title: String {
        guard game.stage != .menu else { return "Kolam" }
        guard let level = game.level else { return "Today" }
        return KolamLevels.lessons.contains(level) ? "Lesson \(level) of \(KolamLevels.lessons.upperBound)" : "Level \(level)"
    }

    var body: some View {
        ZStack {
            RumpusStage()
            VStack(spacing: 0) {
                if game.stage == .menu {
                    PhonePlayTopBar(title: title, backTitle: "Games", onBack: onExit)
                    KolamMenuView(game: game)
                } else {
                    PhonePlayTopBar(title: title, backTitle: "Levels", onBack: game.toMenu)
                    KolamPlayView(game: game)
                }
            }
        }
        .environment(\.sceneRumpo, .paint)
        .animation(PhonePlayDesign.smooth, value: game.stage)
    }
}

/// Three stars, the won ones lit.
struct KolamStars: View {
    let won: Int
    let size: CGFloat

    var body: some View {
        HStack(spacing: size * 0.12) {
            ForEach(1...3, id: \.self) { star in
                Image(systemName: star <= won ? "star.fill" : "star")
                    .font(.system(size: size, weight: .black))
                    .foregroundStyle(star <= won ? RumpusLook.accent : Color.white.opacity(0.35))
            }
        }
        .accessibilityElement()
        .accessibilityLabel("\(won) of 3 stars")
    }
}

// MARK: The levels

private struct KolamMenuView: View {
    @ObservedObject var game: KolamSoloViewModel

    private var next: Int? { KolamLevelStore.next(game.levelStars) }
    private let columns = [GridItem](repeating: GridItem(.flexible(), spacing: 10), count: 5)

    var body: some View {
        ScrollView {
            VStack(spacing: 20) {
                today
                ForEach(KolamSet.all) { set in
                    VStack(alignment: .leading, spacing: 10) {
                        HStack(alignment: .firstTextBaseline) {
                            RumpusSectionTitle(text: set.title)
                            Text("\(won(set)) of \(set.levels.count * 3) stars")
                                .font(.scaled(size: 13, weight: .bold, design: .rounded))
                                .foregroundStyle(PhonePlayDesign.text2)
                                .lineLimit(1)
                        }
                        LazyVGrid(columns: columns, spacing: 10) {
                            ForEach(Array(set.levels), id: \.self) { tile($0) }
                        }
                    }
                }
            }
            .padding(.horizontal, 20)
            .padding(.top, 10)
            .padding(.bottom, 30)
        }
        .rumpusPinned {
            if let next {
                PhonePlayBigButton(title: KolamLevels.lessons.contains(next) ? "Learn to play: lesson \(next)" : "Play level \(next)",
                                   symbol: "play.fill", colors: kolamColors) { game.play(.level(next)) }
            }
        }
    }

    private func won(_ set: KolamSet) -> Int {
        set.levels.reduce(0) { $0 + game.levelStars[$1 - 1] }
    }

    private var today: some View {
        Button {
            PhonePlayHaptics.tap()
            game.play(.today)
        } label: {
            HStack(spacing: 14) {
                Image(systemName: "calendar")
                    .font(.scaled(size: 24, weight: .bold, design: .rounded))
                VStack(alignment: .leading, spacing: 3) {
                    Text("Today's pattern")
                        .font(.scaled(size: 18, weight: .black, design: .rounded))
                    Text(todayLine)
                        .font(.scaled(size: 13, weight: .semibold, design: .rounded))
                        .foregroundStyle(PhonePlayDesign.text2)
                        .multilineTextAlignment(.leading)
                }
                Spacer(minLength: 4)
                if let stars = game.todayStars {
                    KolamStars(won: stars, size: 15)
                } else {
                    Image(systemName: "chevron.right")
                        .font(.scaled(size: 15, weight: .bold, design: .rounded))
                }
            }
            .foregroundStyle(Color.white)
            .phonePlaySurfaceCard()
        }
        .buttonStyle(PhonePlayPressStyle())
    }

    private var todayLine: String {
        if let next, KolamLevels.lessons.contains(next) { return "Play the five lessons first. They take a minute." }
        if game.streak > 1 { return "\(game.streak) days in a row. Harder towards Sunday." }
        return "A new one every day, harder towards Sunday."
    }

    private func tile(_ level: Int) -> some View {
        let open: Bool = game.isOpen(level)
        let stars: Int = game.levelStars[level - 1]
        return Button {
            PhonePlayHaptics.tap()
            game.play(.level(level))
        } label: {
            VStack(spacing: 4) {
                if open {
                    Text("\(level)")
                        .font(.scaled(size: 22, weight: .black, design: .rounded))
                        .lineLimit(1)
                        .minimumScaleFactor(0.5)
                    KolamStars(won: stars, size: 9)
                } else {
                    Image(systemName: "lock.fill")
                        .font(.scaled(size: 16, weight: .bold, design: .rounded))
                }
            }
            .foregroundStyle(Color.white.opacity(open ? 1 : 0.4))
            .frame(maxWidth: .infinity, minHeight: 58)
            .background { RumpusPanel(radius: PhonePlayDesign.chipRadius, lit: level == next) }
        }
        .buttonStyle(PhonePlayPressStyle())
        .disabled(!open)
        .accessibilityLabel(open ? "Level \(level), \(stars) of 3 stars" : "Level \(level), locked")
    }
}

// MARK: One pattern

private struct KolamPlayView: View {
    @ObservedObject var game: KolamSoloViewModel

    private var joined: Bool { game.stage == .joined }

    var body: some View {
        ScrollView {
            VStack(spacing: 14) {
                Text(game.line)
                    .font(.scaled(size: 21, weight: .black, design: .rounded))
                    .foregroundStyle(joined ? RumpusLook.accent : Color.white)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    // Three lines' room, so the pattern never jumps under a finger.
                    .frame(maxWidth: .infinity, minHeight: 80)
                counts
                KolamView(n: game.puzzle.n, knots: game.knots, colours: game.colours,
                          letters: game.puzzle.letters, mine: Set(game.letters), showsLetters: false,
                          hint: game.hint, hit: game.hit, finished: joined,
                          onTurn: joined ? nil : { game.tap($0) })
                    .id(patternID)
                    .frame(maxWidth: 460)
                if joined {
                    KolamStars(won: game.stars, size: 40)
                        .transition(.scale.combined(with: .opacity))
                    if game.stars < 3 {
                        Text("Joined in \(game.tapped.count). It can be done in \(game.best)"
                             + (game.hints > 0 ? ", with no hints." : "."))
                            .font(.scaled(size: 16, weight: .semibold, design: .rounded))
                            .foregroundStyle(PhonePlayDesign.text2)
                            .multilineTextAlignment(.center)
                    }
                    again
                } else if game.showsTools {
                    tools
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 10)
        }
        .rumpusPinned { if joined { onward } }
    }

    /// A new pattern is a new drawing, not the last one moving.
    private var patternID: Int { game.level ?? 0 }

    @ViewBuilder
    private var counts: some View {
        HStack(spacing: 10) {
            KolamChip(value: game.threads, word: game.threads == 1 ? "thread" : "threads")
            if game.showsTaps {
                KolamChip(value: game.tapped.count,
                          word: (game.tapped.count == 1 ? "tap" : "taps") + ", best is \(game.best)")
            }
        }
    }

    private var tools: some View {
        HStack(spacing: 10) {
            tool("Undo", "arrow.uturn.backward", on: game.canGoBack, action: game.undo)
            tool("Hint", "lightbulb.fill", on: game.hint == nil, action: game.showHint)
            tool("Start again", "arrow.counterclockwise", on: game.canGoBack, action: game.startAgain)
        }
    }

    private func tool(_ title: String, _ symbol: String, on: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            VStack(spacing: 5) {
                Image(systemName: symbol)
                    .font(.scaled(size: 19, weight: .bold, design: .rounded))
                Text(title)
                    .font(.scaled(size: 13, weight: .heavy, design: .rounded))
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
            }
            .foregroundStyle(Color.white.opacity(on ? 1 : 0.4))
            .frame(maxWidth: .infinity, minHeight: 60)
            .background { RumpusPanel(radius: PhonePlayDesign.buttonRadius) }
        }
        .buttonStyle(PhonePlayPressStyle())
        .disabled(!on)
    }

    private var again: some View {
        HStack(spacing: 24) {
            if !KolamLevels.lessons.contains(game.level ?? 0) {
                Button {
                    PhonePlayHaptics.tap()
                    game.play(game.pattern)
                } label: {
                    Label(game.stars < 3 ? "Try for 3 stars" : "Play it again", systemImage: "arrow.counterclockwise")
                }
            }
            if game.level == nil {
                ShareLink(item: game.shareText) { Label("Share", systemImage: "square.and.arrow.up") }
            }
        }
        .font(.scaled(size: 16, weight: .heavy, design: .rounded))
        .foregroundStyle(Color.white)
        .padding(.vertical, 6)
    }

    @ViewBuilder
    private var onward: some View {
        if let next = game.nextLevel {
            PhonePlayBigButton(title: KolamLevels.lessons.contains(next) ? "Next lesson" : "Play level \(next)",
                               symbol: "arrow.right", colors: kolamColors) { game.play(.level(next)) }
        } else {
            PhonePlayBigButton(title: "See the levels", symbol: "square.grid.3x3.fill",
                               colors: kolamColors, action: game.toMenu)
        }
    }
}
