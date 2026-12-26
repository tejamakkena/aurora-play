import SwiftUI

// MARK: - Knot Alone for one: screens

private let ropeColors: [Color] = [PhonePlayDesign.purple, PhonePlayDesign.pink]

struct RopeSoloRootView: View {
    @ObservedObject var game: RopeSoloViewModel
    let onExit: () -> Void

    var body: some View {
        ZStack {
            RumpusStage()
            VStack(spacing: 0) {
                if game.stage == .menu {
                    PhonePlayTopBar(title: "Knot Alone", backTitle: "Games", onBack: onExit)
                    RopeMenuView(game: game)
                } else if game.isToday {
                    PhonePlayTopBar(title: "Today's rope", backTitle: "Games", onBack: onExit)
                    RopePlayView(game: game)
                } else {
                    PhonePlayTopBar(title: "Level \(game.level)", backTitle: "Levels", onBack: game.toMenu)
                    RopePlayView(game: game)
                }
            }
        }
        .environment(\.sceneRumpo, .quiz)
        .animation(PhonePlayDesign.smooth, value: game.stage)
    }
}

// MARK: The levels

private struct RopeMenuView: View {
    @ObservedObject var game: RopeSoloViewModel

    private var next: Int? { RopeLevelStore.next(game.levelStars) }
    private let columns = [GridItem](repeating: GridItem(.flexible(), spacing: 10), count: 5)

    var body: some View {
        ScrollView {
            VStack(spacing: 20) {
                ForEach(RopeLevels.sets) { set in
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
                PhonePlayBigButton(title: "Play level \(next)", symbol: "play.fill", colors: ropeColors) { game.play(next) }
            }
        }
    }

    private func won(_ set: RopeSet) -> Int {
        set.levels.reduce(0) { $0 + game.levelStars[$1 - 1] }
    }

    private func tile(_ level: Int) -> some View {
        let open: Bool = game.isOpen(level)
        let stars: Int = game.levelStars[level - 1]
        return Button {
            PhonePlayHaptics.tap()
            game.play(level)
        } label: {
            VStack(spacing: 4) {
                if open {
                    Text("\(level)")
                        .font(.scaled(size: 22, weight: .black, design: .rounded))
                        .lineLimit(1)
                        .minimumScaleFactor(0.5)
                    RopeStars(won: stars, size: 9)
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

// MARK: One level

private struct RopePlayView: View {
    @ObservedObject var game: RopeSoloViewModel

    private var free: Bool { game.stage == .free }

    var body: some View {
        // No scrolling here: it would take the finger off the rope. The board
        // gives way instead.
        VStack(spacing: 14) {
            Text(game.line)
                .font(.scaled(size: 21, weight: .black, design: .rounded))
                .foregroundStyle(free ? RumpusLook.accent : Color.white)
                .multilineTextAlignment(.center)
                .minimumScaleFactor(0.7)
                // Two lines' room, so the board never jumps under a finger.
                .frame(maxWidth: .infinity, minHeight: 58)
            if game.showsTools {
                RopeChip(value: game.pulls,
                         word: (game.pulls == 1 ? "pull" : "pulls") + ", best is \(game.best)")
            }
            RopeTrayView(tray: game.tray, label: "\(game.left) of \(game.ropes) ropes are still in the knot")
                .frame(maxWidth: 560)
            // The same room for both, so that freeing it doesn't move it.
            Group {
                if free { done } else if game.showsTools { tools } else { Color.clear }
            }
            .frame(minHeight: 96, alignment: .top)
            .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .dynamicTypeSize(...DynamicTypeSize.accessibility1)
        .rumpusPinned { if free { onward } }
    }

    private var tools: some View {
        HStack(spacing: 10) {
            tool("Undo", "arrow.uturn.backward", on: game.canUndo, action: game.undo)
            tool("Show me", "lightbulb.fill", on: !game.isShowing, action: game.showMe)
            tool("Start again", "arrow.counterclockwise", on: game.canUndo || game.wasShown, action: game.startAgain)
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

    private var done: some View {
        VStack(spacing: 8) {
            RopeStars(won: game.stars, size: 36)
                .transition(.scale.combined(with: .opacity))
            if game.stars < 3 {
                Button(action: game.startAgain) {
                    Label("Try for 3 stars: \(game.best) \(game.best == 1 ? "pull" : "pulls")",
                          systemImage: "arrow.counterclockwise")
                        .font(.scaled(size: 16, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white)
                        .padding(.vertical, 8)
                }
            } else if game.isToday {
                Text(game.streak > 1 ? "\(game.streak) days in a row. A new one tomorrow."
                                     : "A new one tomorrow.")
                    .font(.scaled(size: 16, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white)
                    .padding(.vertical, 8)
            }
        }
        .frame(maxWidth: .infinity)
    }

    @ViewBuilder
    private var onward: some View {
        if !game.isToday, let next = game.nextLevel {
            PhonePlayBigButton(title: "Play level \(next)", symbol: "arrow.right", colors: ropeColors) { game.play(next) }
        } else {
            PhonePlayBigButton(title: "See the levels", symbol: "square.grid.3x3.fill",
                               colors: ropeColors, action: game.toMenu)
        }
    }
}

// MARK: The home screen

/// The way in from the home screen: a real knot, and how far you are.
struct RopeHomeCard: View {
    let stars: [Int]
    let action: () -> Void

    private static let ropes: [RopeLine] = RopeLevels.board(38)?.lines ?? []

    private var detail: String {
        let freed: Int = stars.filter { $0 > 0 }.count
        if freed == 0 { return "Drag the ropes free. \(stars.count) levels, no clock" }
        return freed == stars.count ? "All \(freed) levels cleared" : "\(freed) of \(stars.count) levels cleared"
    }

    var body: some View {
        Button {
            PhonePlayHaptics.tap()
            action()
        } label: {
            HStack(spacing: 12) {
                VStack(alignment: .leading, spacing: 5) {
                    Text("NEW")
                        .font(.scaled(size: 11, weight: .heavy, design: .rounded))
                        .tracking(1.4)
                        .foregroundStyle(RumpusLook.accent)
                    Text("Knot Alone")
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
                RopeView(ropes: RopeHomeCard.ropes, inks: RopeInk.solo)
                    .frame(width: 104, height: 131)
                    .rotationEffect(.degrees(4))
            }
            .padding(.leading, 18)
            .padding(.trailing, 16)
            .padding(.vertical, 14)
            .background(RumpusScene())
            .contentShape(RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous))
        }
        .buttonStyle(PhonePlayPressStyle())
        .accessibilityLabel("Knot Alone. \(detail)")
    }
}

// MARK: Stars and counts

/// One to three stars, won or still to win.
struct RopeStars: View {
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

/// A count and its word: "3 pulls".
struct RopeChip: View {
    let value: Int
    let word: String

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 7) {
            Text("\(value)")
                .font(.scaled(size: 22, weight: .black, design: .rounded))
                .contentTransition(.numericText())
            Text(word)
                .font(.scaled(size: 14, weight: .bold, design: .rounded))
                .opacity(0.85)
        }
        .foregroundStyle(Color.white)
        .padding(.horizontal, 16)
        .padding(.vertical, 7)
        .background(Capsule().fill(Color.black.opacity(0.22)))
        .accessibilityElement(children: .combine)
    }
}
