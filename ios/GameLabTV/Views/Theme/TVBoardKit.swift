import SwiftUI

// What every game board shares, in the look of the game list: one purple party
// room, Rumpo playing this board's game beside its title, yellow for the clock,
// the leader and the winner, and nothing else in yellow.
//
// Rumpo moves by himself (Core Animation, see RumpoView) and jumps when a round
// or phase changes, so a board is never still while the room is thinking.

// MARK: - Which game this board is

private struct BoardGameKey: EnvironmentKey {
    static let defaultValue: GameID? = nil
}

extension EnvironmentValues {
    /// Set once by TVGameBoardView, so titles and winners know which Rumpo
    /// to show without every board passing it along.
    var boardGame: GameID? {
        get { self[BoardGameKey.self] }
        set { self[BoardGameKey.self] = newValue }
    }
}

// MARK: - Backdrop

/// The room behind every board: party lights along the top, then a purple
/// that darkens towards the bottom so words stay easy to read.
struct TVBoardStage: View {
    var body: some View {
        ZStack(alignment: .top) {
            RumpusLook.night
            RumpoView(art: .garland)
                .overlay {
                    LinearGradient(stops: [.init(color: RumpusLook.night.opacity(0.15), location: 0),
                                           .init(color: RumpusLook.night.opacity(0.35), location: 0.4),
                                           .init(color: RumpusLook.night, location: 0.84),
                                           .init(color: RumpusLook.night, location: 1)],
                                   startPoint: .top, endPoint: .bottom)
                }
        }
        .ignoresSafeArea()
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

// MARK: - Title

/// Rumpo, the game's name, and what is happening right now.
struct TVBoardTitle: View {
    let title: String
    var detail: String? = nil
    /// Any number that goes up when something happens; he jumps with it.
    var pulse: Int = 0
    var rumpoHeight: CGFloat = 132

    @Environment(\.boardGame) private var game
    @State private var cheers: Int = 0

    private var detailText: String? {
        guard let detail, let first = detail.first else { return nil }
        return first.uppercased() + detail.dropFirst()
    }

    var body: some View {
        HStack(spacing: 20) {
            if let game {
                // Taller than the row, so he stands up out of the header
                // without pushing the board down.
                Color.clear
                    .frame(width: rumpoHeight * 0.92, height: 84)
                    .overlay(alignment: .bottom) {
                        RumpoView(art: game.rumpo, cheers: cheers)
                            .frame(width: rumpoHeight * 1.15, height: rumpoHeight, alignment: .bottom)
                    }
            }
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                    .font(ShellTheme.display(46, weight: .black))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
                if let detailText {
                    // A long player name in "X's turn" must truncate, never
                    // wrap mid-word.
                    Text(detailText)
                        .font(ShellTheme.display(25, weight: .bold))
                        .foregroundStyle(Color.white.opacity(0.75))
                        .lineLimit(1)
                        .truncationMode(.tail)
                        .contentTransition(.opacity)
                }
            }
            .animation(.easeOut(duration: 0.25), value: detail)
        }
        .onChange(of: detail) { _, _ in cheers += 1 }
        .onChange(of: pulse) { _, _ in cheers += 1 }
        .accessibilityElement(children: .combine)
    }
}

/// "Round 2 of 8".
struct TVRoundPill: View {
    let round: Int
    let total: Int

    var body: some View {
        TVRoundPillText(text: total > 0 ? "Round \(round) of \(total)" : "Round \(round)")
    }
}

/// The same quiet pill for any other count, such as "Module 1 of 3".
struct TVRoundPillText: View {
    let text: String

    var body: some View {
        Text(text)
            .font(ShellTheme.display(26, weight: .bold))
            .foregroundStyle(Color.white)
            .contentTransition(.numericText())
            .animation(.default, value: text)
            .padding(.horizontal, 24)
            .padding(.vertical, 13)
            .background { Capsule().fill(RumpusLook.sceneBottom.opacity(0.85)) }
            .overlay { Capsule().strokeBorder(Color.white.opacity(0.14), lineWidth: 1) }
    }
}

// MARK: - Clock

/// Seconds left inside a yellow ring that drains, and turns red and beats for
/// the last five. The full ring is the most seconds this phase has shown.
struct TVBoardClock: View {
    let secondsLeft: Int
    var size: CGFloat = 92

    @State private var full: Int = 0

    private var urgent: Bool { secondsLeft <= 5 }

    private var share: CGFloat {
        guard full > 0 else { return 1 }
        return min(1, max(0, CGFloat(secondsLeft) / CGFloat(full)))
    }

    var body: some View {
        let tint: Color = urgent ? TVTheme.red : RumpusLook.accent
        ZStack {
            Circle().fill(RumpusLook.sceneBottom.opacity(0.85))
            Circle()
                .stroke(Color.white.opacity(0.12), lineWidth: size * 0.09)
                .padding(size * 0.045)
            Circle()
                .trim(from: 0, to: share)
                .stroke(tint, style: StrokeStyle(lineWidth: size * 0.09, lineCap: .round))
                .rotationEffect(.degrees(-90))
                .padding(size * 0.045)
                .animation(.linear(duration: 1), value: share)
            Text("\(secondsLeft)")
                .font(ShellTheme.display(size * 0.4, weight: .black))
                .monospacedDigit()
                .foregroundStyle(urgent ? TVTheme.red : Color.white)
                .contentTransition(.numericText(countsDown: true))
                .animation(.default, value: secondsLeft)
                .minimumScaleFactor(0.5)
                .lineLimit(1)
                .padding(size * 0.16)
        }
        .frame(width: size, height: size)
        .scaleEffect(urgent && secondsLeft % 2 == 1 ? 1.1 : 1)
        .animation(.spring(response: 0.3, dampingFraction: 0.5), value: secondsLeft)
        .onChange(of: secondsLeft, initial: true) { old, new in
            // More time than a moment ago means a new phase began.
            if full == 0 || new > old || new > full { full = new }
        }
        .accessibilityLabel("\(secondsLeft) seconds left")
    }
}

// MARK: - Panels

/// The purple card every row, tile and note sits on. `lit` is the one that
/// matters now: brighter, with a yellow edge.
struct TVPanelSurface: View {
    var radius: CGFloat = ShellTheme.buttonRadius
    var lit: Bool = false

    var body: some View {
        let shape = RoundedRectangle(cornerRadius: radius, style: .continuous)
        shape
            .fill(LinearGradient(colors: lit ? [RumpusLook.sceneGlow, RumpusLook.sceneTop]
                                             : [RumpusLook.sceneTop.opacity(0.72), RumpusLook.sceneBottom.opacity(0.92)],
                                 startPoint: .top, endPoint: .bottom))
            .overlay {
                shape.strokeBorder(lit ? RumpusLook.accent : Color.white.opacity(0.13),
                                   lineWidth: lit ? 4 : 1)
            }
    }
}

extension View {
    func tvPanel(radius: CGFloat = ShellTheme.buttonRadius, lit: Bool = false) -> some View {
        background { TVPanelSurface(radius: radius, lit: lit) }
    }
}

/// One fact in a yellow capsule: the word to draw, the points just won.
struct TVAccentPill: View {
    let text: String
    var symbol: String? = nil
    var size: CGFloat = 28

    var body: some View {
        HStack(spacing: 10) {
            if let symbol { Image(systemName: symbol) }
            Text(text).lineLimit(1).minimumScaleFactor(0.6)
        }
        .font(ShellTheme.display(size, weight: .black))
        .foregroundStyle(RumpusLook.ink)
        .padding(.horizontal, size * 0.85)
        .padding(.vertical, size * 0.4)
        .background { Capsule().fill(RumpusLook.accent) }
    }
}

// MARK: - Players

/// One player: their token, name and score. Hops when the score goes up; the
/// leader has the yellow edge.
struct TVScorePod: View {
    let id: String
    let name: String
    let score: Int
    var leads: Bool = false
    /// Shows a tick: they have answered, voted or bid.
    var done: Bool = false

    @State private var hop: Int = 0

    var body: some View {
        HStack(spacing: 12) {
            ShellAvatarToken(id: id, name: name, size: 46, isHost: leads, isReady: done)
            Text(name)
                .font(ShellTheme.display(24, weight: .bold))
                .foregroundStyle(Color.white)
                .lineLimit(1)
                .truncationMode(.tail)
                .frame(maxWidth: 150)
                .fixedSize(horizontal: true, vertical: false)
            TVPopNumber(value: score, size: 28, color: leads ? RumpusLook.accent : Color.white)
        }
        .padding(.leading, 12)
        .padding(.trailing, 20)
        .padding(.vertical, 9)
        .background { Capsule().fill(RumpusLook.sceneBottom.opacity(0.88)) }
        .overlay {
            Capsule().strokeBorder(leads ? RumpusLook.accent : Color.white.opacity(0.13),
                                   lineWidth: leads ? 3 : 1)
        }
        .shellHop(trigger: hop, height: 26)
        .onChange(of: score) { old, new in
            if new > old { hop += 1 }
        }
    }
}

/// Everyone, one token each, lighting up as they answer on their phones.
struct TVWaitingRow: View {
    let players: [(id: String, name: String)]
    let done: Set<String>
    /// Finishes "3 of 6 ...", such as "answered".
    let verb: String

    private var count: Int { players.filter { done.contains($0.id) }.count }

    var body: some View {
        let size: CGFloat = players.count <= 8 ? 84 : (players.count <= 14 ? 64 : 48)
        VStack(spacing: 20) {
            HStack(spacing: players.count <= 8 ? 26 : 14) {
                ForEach(Array(players.prefix(22).enumerated()), id: \.element.id) { index, player in
                    TVWaitingToken(id: player.id, name: player.name, size: size, done: done.contains(player.id))
                        .tvStaggeredAppear(index: index, step: 0.05)
                }
            }
            HStack(alignment: .firstTextBaseline, spacing: 12) {
                TVPopNumber(value: count, size: 44, color: RumpusLook.accent)
                Text("of \(players.count) \(verb)")
                    .font(ShellTheme.display(28, weight: .bold))
                    .foregroundStyle(Color.white.opacity(0.75))
            }
        }
    }
}

private struct TVWaitingToken: View {
    let id: String
    let name: String
    let size: CGFloat
    let done: Bool

    @State private var hop: Int = 0

    var body: some View {
        VStack(spacing: 10) {
            ShellAvatarToken(id: id, name: name, size: size, isReady: done)
                .opacity(done ? 1 : 0.45)
                .shellHop(trigger: hop, height: 34)
            if size >= 64 {
                Text(name)
                    .font(ShellTheme.display(20, weight: .bold))
                    .foregroundStyle(Color.white.opacity(done ? 1 : 0.6))
                    .lineLimit(1)
                    .frame(maxWidth: size + 44)
            }
        }
        .animation(.easeOut(duration: 0.25), value: done)
        .onChange(of: done) { _, now in
            if now { hop += 1 }
        }
    }
}

// MARK: - Big moments

/// Rumpo beside a big line: a win, a loss, "game over".
struct TVRumpoMoment: View {
    let art: RumpoArt
    let headline: String
    var detail: String? = nil
    var color: Color = RumpusLook.accent
    var celebrate: Bool = false

    @State private var shown = false
    @State private var cheers: Int = 0

    var body: some View {
        VStack(spacing: 14) {
            RumpoView(art: art, cheers: cheers)
                .frame(width: 380, height: 300)
            Text(headline)
                .font(ShellTheme.display(84, weight: .black))
                .foregroundStyle(color)
                .lineLimit(1)
                .minimumScaleFactor(0.4)
            if let detail {
                Text(detail)
                    .font(ShellTheme.display(30, weight: .bold))
                    .foregroundStyle(Color.white.opacity(0.8))
                    .multilineTextAlignment(.center)
            }
        }
        .scaleEffect(shown ? 1 : 0.6)
        .opacity(shown ? 1 : 0)
        .background {
            if celebrate {
                TVConfettiBurst(trigger: 1, fireOnAppear: true, origin: UnitPoint(x: 0.5, y: 0.5))
                    .frame(width: 1600, height: 1000)
            }
        }
        .onAppear {
            withAnimation(.spring(response: 0.6, dampingFraction: 0.65)) { shown = true }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { cheers += 1 }
        }
    }
}
