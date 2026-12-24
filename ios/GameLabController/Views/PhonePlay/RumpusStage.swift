import SwiftUI

// MARK: - The room every phone screen is in
//
// The phone's half of what TVBoardKit does for the TV: one purple party room
// behind every game, Rumpo playing this game beside its title, a yellow ring
// for the clock, and lit purple cards for whatever is chosen. Screens say
// which Rumpo once, with `.environment(\.sceneRumpo, ...)`.

/// Party lights along the top, fading into the dark the cards sit on.
/// `glow` adds a wash of a role's or a team's colour.
struct RumpusStage: View {
    var glow: Color = .clear

    var body: some View {
        ZStack(alignment: .top) {
            RumpusLook.night
            LinearGradient(colors: [RumpusLook.sceneTop.opacity(0.55), Color.clear],
                           startPoint: .top, endPoint: .bottom)
                .frame(height: 320)
            RumpoView(art: .garland, contentMode: .fill)
                .frame(height: 230)
                .frame(minWidth: 0, maxWidth: .infinity)
                .clipped()
                .mask {
                    LinearGradient(colors: [Color.black.opacity(0.8), Color.clear],
                                   startPoint: .top, endPoint: .bottom)
                }
            LinearGradient(colors: [glow.opacity(0.22), Color.clear],
                           startPoint: .top, endPoint: .bottom)
                .frame(height: 420)
        }
        .ignoresSafeArea()
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

/// The strip at the top of every TV-game controller: this game's Rumpo, the
/// name, what is happening now, and room for a score or a clock. He jumps
/// whenever the line under the title changes, so a new turn or round is felt
/// as well as read.
struct RumpusGameHeader<Trailing: View>: View {
    let title: String
    var subtitle: String? = nil
    @ViewBuilder let trailing: () -> Trailing

    @Environment(\.sceneRumpo) private var rumpo
    @State private var cheers: Int = 0

    var body: some View {
        HStack(alignment: .center, spacing: 10) {
            if let rumpo {
                // Taller than the row, so he stands up out of the card
                // without pushing the game down.
                Color.clear
                    .frame(width: 62, height: 46)
                    .overlay(alignment: .bottom) {
                        RumpoView(art: rumpo, cheers: cheers)
                            .frame(width: 80, height: 74, alignment: .bottom)
                            .offset(y: 8)
                    }
            }
            VStack(alignment: .leading, spacing: 1) {
                Text(title)
                    .font(.scaled(size: 21, weight: .black, design: .rounded))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                    .minimumScaleFactor(0.65)
                if let subtitle {
                    Text(subtitle)
                        .font(.scaled(size: 14, weight: .bold, design: .rounded))
                        .foregroundStyle(PhonePlayDesign.text2)
                        .lineLimit(2)
                        .minimumScaleFactor(0.8)
                        .contentTransition(.opacity)
                }
            }
            .animation(.easeOut(duration: 0.2), value: subtitle)
            Spacer(minLength: 8)
            trailing()
        }
        .padding(.leading, 12)
        .padding(.trailing, 14)
        .padding(.vertical, 12)
        .background { RumpusPanel() }
        .padding(.horizontal, 12)
        .padding(.top, 20)
        .onChange(of: subtitle) { _, _ in cheers += 1 }
    }
}

/// The purple card things sit on. `lit` is the chosen one: brighter, with a
/// yellow edge.
struct RumpusPanel: View {
    var radius: CGFloat = PhonePlayDesign.cardRadius
    var lit: Bool = false

    var body: some View {
        let shape = RoundedRectangle(cornerRadius: radius, style: .continuous)
        shape
            .fill(LinearGradient(colors: lit ? [RumpusLook.sceneGlow.opacity(0.95), RumpusLook.sceneTop]
                                             : [RumpusLook.sceneTop.opacity(0.62), RumpusLook.sceneBottom.opacity(0.95)],
                                 startPoint: .top, endPoint: .bottom))
            .overlay {
                shape.strokeBorder(lit ? RumpusLook.accent : Color.white.opacity(0.12),
                                   lineWidth: lit ? 2.5 : 1)
            }
    }
}

/// What a big button is for. One yellow button per screen answers "what
/// now?"; `no` takes something back or gives something up; `quiet` is
/// anything else.
enum RumpusButtonKind {
    case go, no, quiet

    /// Older call sites describe a button by its colours.
    init(tint: Color?) {
        if tint == PhonePlayDesign.surface2 {
            self = .quiet
        } else if tint == PhonePlayDesign.red {
            self = .no
        } else {
            self = .go
        }
    }
}

/// The face of every full-width button on the phone.
struct RumpusButtonLabel: View {
    let title: String
    var symbol: String? = nil
    var kind: RumpusButtonKind = .go
    var enabled: Bool = true
    /// A game piece's own colours (the red and green buttons of a bomb).
    var paint: [Color]? = nil

    private var ink: Color {
        guard enabled else { return Color.white.opacity(0.45) }
        return kind == .go && paint == nil ? RumpusLook.ink : Color.white
    }

    var body: some View {
        HStack(spacing: 10) {
            if let symbol {
                Image(systemName: symbol)
                    .font(.scaled(size: 18, weight: .black, design: .rounded))
            }
            Text(title)
                .font(.scaled(size: 20, weight: .black, design: .rounded))
                .lineLimit(2)
                .minimumScaleFactor(0.6)
                .multilineTextAlignment(.center)
        }
        .foregroundStyle(ink)
        .frame(maxWidth: .infinity, minHeight: 58)
        .padding(.horizontal, 18)
        .background { face }
        .shadow(color: glow, radius: 16, y: 6)
        .contentShape(Capsule())
    }

    private var glow: Color {
        guard enabled else { return .clear }
        if let first = paint?.first { return first.opacity(0.35) }
        return kind == .go ? RumpusLook.accent.opacity(0.35) : .clear
    }

    @ViewBuilder
    private var face: some View {
        if !enabled {
            Capsule().fill(Color.white.opacity(0.1))
        } else if let paint {
            Capsule().fill(PhonePlayDesign.gradient(paint))
        } else {
            switch kind {
            case .go:
                Capsule().fill(RumpusLook.accent)
                    .overlay(RumpusSheen().clipShape(Capsule()))
            case .no:
                Capsule().fill(PhonePlayDesign.gradient([PhonePlayDesign.red, PhonePlayDesign.red.opacity(0.75)]))
            case .quiet:
                Capsule().fill(PhonePlayDesign.surface2)
                    .overlay(Capsule().strokeBorder(Color.white.opacity(0.16), lineWidth: 1))
            }
        }
    }
}

// MARK: - Starting a one-phone game

/// The top of a one-phone game's setup screen: Rumpo playing it, its name,
/// and one line on what happens. Tap him and he jumps.
struct RumpusGameIntro: View {
    let title: String
    let line: String

    @Environment(\.sceneRumpo) private var rumpo
    @State private var cheers: Int = 0
    @State private var shown = false

    var body: some View {
        VStack(spacing: 8) {
            if let rumpo {
                RumpoView(art: rumpo, cheers: cheers)
                    .frame(height: 190)
                    .contentShape(Rectangle())
                    .scaleEffect(shown ? 1 : 0.7, anchor: .bottom)
                    .overlay {
                        // RumpoView lets taps through, so this catches them.
                        Color.clear.contentShape(Rectangle())
                            .onTapGesture {
                                PhonePlayHaptics.thump()
                                cheers += 1
                            }
                    }
                    .accessibilityHidden(true)
            }
            Text(title)
                .font(.scaled(size: 34, weight: .black, design: .rounded))
                .foregroundStyle(Color.white)
                .multilineTextAlignment(.center)
                .lineLimit(2)
                .minimumScaleFactor(0.7)
            Text(line)
                .font(.scaled(size: 16, weight: .semibold, design: .rounded))
                .foregroundStyle(PhonePlayDesign.text2)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity)
        .onAppear {
            guard !RumpusMotion.reduce else { shown = true; return }
            withAnimation(.spring(response: 0.5, dampingFraction: 0.6)) { shown = true }
        }
    }
}

extension View {
    /// Keeps the button that starts a game on screen while the settings
    /// above it scroll.
    func rumpusPinned<Bottom: View>(@ViewBuilder _ bottom: () -> Bottom) -> some View {
        let bar = bottom()
        return safeAreaInset(edge: .bottom, spacing: 0) {
            bar
                .padding(.horizontal, 22)
                .padding(.top, 18)
                .padding(.bottom, 12)
                .background {
                    LinearGradient(colors: [RumpusLook.night.opacity(0), RumpusLook.night.opacity(0.94)],
                                   startPoint: .top, endPoint: UnitPoint(x: 0.5, y: 0.45))
                        .ignoresSafeArea()
                        .allowsHitTesting(false)
                }
        }
    }
}
