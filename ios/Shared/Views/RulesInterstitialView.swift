import SwiftUI

/// The design tokens this file is allowed to use.
///
/// `Shared/` compiles into BOTH targets, so it can reference neither
/// `PhonePlayDesign` (phone) nor `ShellTheme` (TV). The purples and the
/// yellow come from `RumpusLook`; the few hexes left are the same numbers
/// those two kits carry for the same role.
private enum RulesDesign {
    static let bg = RumpusLook.night
    static let surface = Color(hex: "24144F")
    static let surface2 = Color(hex: "36216F")
    static let text2 = Color(hex: "CFC5EC")
    static let text3 = Color(hex: "A093C9")
    static let green = Color(hex: "2FE07A")
    static let cyan = Color(hex: "B9A5FF")
    static let indigo = Color(hex: "6C5CFF")
    static let pink = Color(hex: "FF5FC8")
    /// The TV's accent pair: yellow for what to press, purple behind it.
    static let tvAccent = RumpusLook.accent
    static let tvViolet = RumpusLook.sceneTop

    static let cardRadius: CGFloat = 24
    static let buttonRadius: CGFloat = 18
    static let chipRadius: CGFloat = 14
}

/// How-to-play interstitial shown once, right after Start Game is pressed.
///
/// The TV presents the `.tv` layout (full screen, large type); the phone
/// controller presents the same data as a compact `.card`. Both read the
/// same `GameRules` decoded from the server's `game_started` payload -- the
/// backend is the single source of truth and neither app keeps its own
/// copy of the text.
///
/// The primary action begins the game for real: the server holds the engine
/// (no clocks, nothing dealt) until the host taps it. Pass a non-nil
/// `onPrimary` for the host's Begin button; pass nil for everyone else and
/// the interstitial shows a "waiting for host" indicator instead. The room
/// lifts the gate on `game_begun`, which is when both clients dismiss this.
struct RulesInterstitialView: View {
    enum Layout {
        case tv
        case card
    }

    let rules: GameRules
    let layout: Layout
    let primaryTitle: String
    let onPrimary: (() -> Void)?

    @FocusState private var startFocused: Bool
    /// Drives the TV layout's entrance (panel tilt-in, staggered rules).
    @State private var rulesShown: Bool = false

    var body: some View {
        switch layout {
        case .tv:
            tvBody
        case .card:
            cardBody
        }
    }

    // MARK: - TV layout

    // The TV layout is a glass panel floating over a dimmed, softly lit
    // backdrop: rules arrive one by one as numbered 3D chips, and the Begin
    // button lifts and glows on focus. Everything here is plain SwiftUI that
    // exists on both iOS 17 and tvOS 17 -- this file compiles into the phone
    // app too -- so it cannot use the TV-only ShellTheme kit.

    private var tvBody: some View {
        ZStack {
            tvBackdrop
            // The Begin button sits OUTSIDE the scroll view so it is always
            // on screen and focusable; the rules scroll above it. tvOS only
            // scrolls by moving focus, so each rule row is focusable (see
            // TVRuleRow) -- swiping down walks the rules, then lands on Begin.
            VStack(alignment: .leading, spacing: 0) {
                HStack(alignment: .top, spacing: 56) {
                    tvSummary
                        .frame(width: 440, alignment: .leading)
                    // Only the rules scroll. tvOS scrolls by moving focus, so
                    // each row is focusable (see TVRuleRow). The scroll view
                    // is clipped so a long list can never draw over the
                    // Begin button below it.
                    ScrollView {
                        tvRules
                            .padding(.horizontal, 12)
                            .padding(.vertical, 8)
                    }
                    .clipped()
                }
                .padding(.horizontal, 56)
                .padding(.top, 48)
                .padding(.bottom, 20)
                .frame(maxHeight: .infinity)

                tvFooter
                    .padding(.horizontal, 56)
                    .padding(.top, 18)
                    .padding(.bottom, 36)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .zIndex(1)
            }
            .background { tvPanel }
            .frame(maxWidth: 1500)
            .padding(.horizontal, 90)
            .padding(.vertical, 50)
            // 2D entrance only: a 3D transform on the focus container
            // confuses the tvOS focus engine.
            .scaleEffect(rulesShown ? 1.0 : 0.94)
            .opacity(rulesShown ? 1.0 : 0.0)
        }
        .defaultFocus($startFocused, true)
        #if os(tvOS)
        // Play/Pause begins from anywhere on the screen.
        .onPlayPauseCommand { onPrimary?() }
        #endif
        .onAppear {
            withAnimation(.spring(response: 0.55, dampingFraction: 0.8)) {
                rulesShown = true
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) {
                startFocused = true
            }
        }
    }

    @ViewBuilder
    private var tvFooter: some View {
        if let onPrimary {
            HStack(spacing: 28) {
                Button(action: onPrimary) {
                    HStack(spacing: 14) {
                        Image(systemName: "play.fill")
                        Text(primaryTitle)
                    }
                    .font(.scaled(size: 34, weight: .bold, design: .rounded))
                    .frame(width: 380)
                    .padding(.vertical, 18)
                    .background {
                        RoundedRectangle(cornerRadius: RulesDesign.buttonRadius, style: .continuous)
                            .fill(LinearGradient(colors: startFocused
                                                    ? [Color.white, RulesDesign.tvAccent]
                                                    : [RulesDesign.tvAccent, RulesDesign.tvAccent],
                                                 startPoint: .top,
                                                 endPoint: .bottom))
                    }
                    .foregroundStyle(RumpusLook.ink)
                    .compositingGroup()
                    .shadow(color: RulesDesign.tvAccent.opacity(startFocused ? 0.75 : 0.25),
                            radius: startFocused ? 34 : 12)
                    .scaleEffect(startFocused ? 1.05 : 1.0)
                    .animation(.spring(response: 0.3, dampingFraction: 0.65), value: startFocused)
                }
                .buttonStyle(.plain)
                .focused($startFocused)

                Text("or press Play/Pause")
                    .font(.scaled(size: 28, weight: .medium, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.55))
                Spacer(minLength: 0)
            }
        } else {
            HStack(spacing: 16) {
                ProgressView()
                    .tint(RulesDesign.tvAccent)
                    .scaleEffect(1.4)
                Text("Waiting for host to begin...")
                    .font(.scaled(size: 30, weight: .medium, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.7))
            }
            .phaseAnimator(RumpusMotion.loopPhases) { content, phase in
                content.opacity(phase ? 1.0 : 0.55)
            } animation: { _ in
                Animation.easeInOut(duration: 1.2)
            }
        }
    }

    private var tvBackdrop: some View {
        ZStack {
            RumpusLook.night.opacity(0.86)
            RadialGradient(colors: [RulesDesign.tvViolet.opacity(0.6), Color.clear],
                           center: .topLeading,
                           startRadius: 0,
                           endRadius: 900)
            RadialGradient(colors: [RumpusLook.sceneGlow.opacity(0.25), Color.clear],
                           center: .bottomTrailing,
                           startRadius: 0,
                           endRadius: 800)
        }
        .ignoresSafeArea()
    }

    private var tvPanel: some View {
        ZStack {
            RoundedRectangle(cornerRadius: RulesDesign.cardRadius, style: .continuous)
                .fill(RulesDesign.surface.opacity(0.9))
            RoundedRectangle(cornerRadius: RulesDesign.cardRadius, style: .continuous)
                .fill(LinearGradient(colors: [Color.white.opacity(0.1), Color.white.opacity(0.01)],
                                     startPoint: .topLeading,
                                     endPoint: .bottomTrailing))
            RoundedRectangle(cornerRadius: RulesDesign.cardRadius, style: .continuous)
                .strokeBorder(LinearGradient(colors: [Color.white.opacity(0.4),
                                                      Color.white.opacity(0.05),
                                                      RulesDesign.tvAccent.opacity(0.35)],
                                             startPoint: .topLeading,
                                             endPoint: .bottomTrailing),
                              lineWidth: 1.5)
        }
        .compositingGroup()
        .shadow(color: Color.black.opacity(0.5), radius: 40, x: 0, y: 28)
    }

    /// Rumpo already playing the game these rules are for. He jumps when
    /// the last rule has landed.
    @ViewBuilder
    private var tvBadge: some View {
        if let game = GameID(rawValue: rules.gameID) {
            RumpoView(art: game.rumpo, cheers: rulesShown ? 1 : 0)
                .frame(width: 280, height: 260)
        }
    }

    /// Left column: what the game is. Fixed, readable sizes (a TV is read
    /// from the sofa) and no glow or gradient on the text, which softens it.
    private var tvSummary: some View {
        VStack(alignment: .leading, spacing: 22) {
            tvBadge
            Text("HOW TO PLAY")
                .font(.scaled(size: 24, weight: .semibold, design: .rounded))
                .foregroundStyle(Color.white.opacity(0.6))
                .tracking(5)
            Text(rules.title)
                .font(.scaled(size: 56, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white)
                .lineLimit(3)
                .minimumScaleFactor(0.6)
            Text(rules.objective)
                .font(.scaled(size: 30, weight: .semibold, design: .rounded))
                .foregroundStyle(RulesDesign.tvAccent)
                .fixedSize(horizontal: false, vertical: true)
            HStack(alignment: .top, spacing: 12) {
                Image(systemName: "gamecontroller.fill")
                    .font(.scaled(size: 26))
                    .foregroundStyle(RulesDesign.tvAccent.opacity(0.8))
                Text(rules.controls)
                    .font(.scaled(size: 26, weight: .regular, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.8))
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, 18)
            .padding(.vertical, 14)
            .background {
                RoundedRectangle(cornerRadius: RulesDesign.chipRadius, style: .continuous)
                    .fill(Color.white.opacity(0.07))
            }
            Spacer(minLength: 0)
        }
    }

    /// Right column: the numbered rules.
    private var tvRules: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(Array(rules.rules.enumerated()), id: \.offset) { index, rule in
                TVRuleRow(number: index + 1, text: rule, accent: RulesDesign.tvAccent) {
                    tvRuleNumber(index + 1)
                }
                .opacity(rulesShown ? 1 : 0)
                .offset(x: rulesShown ? 0 : 60)
                .animation(.spring(response: 0.5, dampingFraction: 0.8)
                            .delay(0.15 + Double(index) * 0.09),
                           value: rulesShown)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func tvRuleNumber(_ number: Int) -> some View {
        Text("\(number)")
            .font(.scaled(size: 26, weight: .bold, design: .rounded))
            .foregroundStyle(Color.white)
            .frame(width: 48, height: 48)
            .background {
                ZStack {
                    Circle()
                        .fill(Color.black.opacity(0.4))
                        .offset(y: 4)
                    Circle()
                        .fill(LinearGradient(colors: [RumpusLook.sceneGlow, RulesDesign.tvViolet],
                                             startPoint: .top,
                                             endPoint: .bottom))
                    Circle()
                        .strokeBorder(Color.white.opacity(0.3), lineWidth: 1.5)
                }
            }
    }

    // MARK: - Phone card layout

    // Rumpo on his purple stage, the rules under him, one yellow button.
    private var cardBody: some View {
        ZStack {
            RulesDesign.bg.opacity(0.92).ignoresSafeArea()
            // Centred when the rules are short, scrollable when long.
            GeometryReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 16) {
                        VStack(spacing: 4) {
                            if let game = GameID(rawValue: rules.gameID) {
                                RumpoView(art: game.rumpo, cheers: rulesShown ? 1 : 0)
                                    .frame(height: 150)
                            }
                            Text("How to play")
                                .font(.scaled(size: 15, weight: .heavy, design: .rounded))
                                .foregroundStyle(RulesDesign.text2)
                            Text(rules.title)
                                .font(.scaled(size: 32, weight: .black, design: .rounded))
                                .foregroundStyle(Color.white)
                                .multilineTextAlignment(.center)
                                .lineLimit(2)
                                .minimumScaleFactor(0.7)
                        }
                        .frame(maxWidth: .infinity)

                        Text(rules.objective)
                            .font(.scaled(size: 16, weight: .bold, design: .rounded))
                            .foregroundStyle(RulesDesign.cyan)
                            .fixedSize(horizontal: false, vertical: true)
    
                        VStack(alignment: .leading, spacing: 10) {
                            ForEach(Array(rules.rules.enumerated()), id: \.offset) { index, rule in
                                HStack(alignment: .top, spacing: 12) {
                                    Text("\(index + 1)")
                                        .font(.scaled(size: 14, weight: .heavy, design: .rounded))
                                        .foregroundStyle(Color.white)
                                        .frame(width: 28, height: 28)
                                        .background(Circle().fill(RumpusLook.sceneGlow))
                                    Text(rule)
                                        .font(.scaled(size: 15, weight: .semibold, design: .rounded))
                                        .foregroundStyle(Color.white.opacity(0.92))
                                        .fixedSize(horizontal: false, vertical: true)
                                        .padding(.top, 4)
                                    Spacer(minLength: 0)
                                }
                                .opacity(rulesShown ? 1 : 0)
                                .offset(x: rulesShown ? 0 : 24)
                                .animation(.spring(response: 0.38, dampingFraction: 0.68)
                                            .delay(0.1 + Double(index) * 0.06),
                                           value: rulesShown)
                            }
                        }
    
                        HStack(spacing: 10) {
                            Image(systemName: "hand.tap.fill")
                                .font(.scaled(size: 15, weight: .bold, design: .rounded))
                                .foregroundStyle(RulesDesign.pink)
                            Text(rules.controls)
                                .font(.scaled(size: 14, weight: .semibold, design: .rounded))
                                .foregroundStyle(RulesDesign.text2)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        .padding(.horizontal, 14)
                        .padding(.vertical, 12)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(
                            RoundedRectangle(cornerRadius: RulesDesign.chipRadius, style: .continuous)
                                .fill(RulesDesign.surface2)
                        )
    
                        if let onPrimary {
                            Button(action: onPrimary) {
                                HStack(spacing: 10) {
                                    Image(systemName: "play.fill")
                                        .font(.scaled(size: 18, weight: .bold, design: .rounded))
                                    Text(primaryTitle)
                                        .font(.scaled(size: 20, weight: .heavy, design: .rounded))
                                }
                                .foregroundStyle(RumpusLook.ink)
                                .frame(maxWidth: .infinity)
                                .padding(.vertical, 18)
                                .background(Capsule().fill(RumpusLook.accent))
                                .shadow(color: RumpusLook.accent.opacity(0.35), radius: 14, y: 6)
                            }
                            .buttonStyle(RulesCardPressStyle())
                            .padding(.top, 4)
                        } else {
                            HStack(spacing: 10) {
                                ProgressView()
                                    .tint(RulesDesign.cyan)
                                Text("Waiting for host to begin...")
                                    .font(.scaled(size: 15, weight: .bold, design: .rounded))
                                    .foregroundStyle(RulesDesign.text2)
                            }
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 16)
                            .background(
                                RoundedRectangle(cornerRadius: RulesDesign.buttonRadius, style: .continuous)
                                    .fill(RulesDesign.surface2)
                            )
                            .phaseAnimator(RumpusMotion.loopPhases) { content, phase in
                                content.opacity(phase ? 1.0 : 0.6)
                            } animation: { _ in
                                Animation.easeInOut(duration: 1.2)
                            }
                        }
                    }
                    .padding(22)
                    .background { RumpusScene(radius: RulesDesign.cardRadius, glow: 260) }
                    .overlay(
                        RoundedRectangle(cornerRadius: RulesDesign.cardRadius, style: .continuous)
                            .strokeBorder(Color.white.opacity(0.08), lineWidth: 1)
                    )
                    .shadow(color: Color.black.opacity(0.4), radius: 24, y: 12)
                    .padding(.horizontal, 20)
                    .padding(.vertical, 24)
                    .scaleEffect(rulesShown ? 1 : 0.9)
                    .opacity(rulesShown ? 1 : 0)
                    .frame(maxWidth: .infinity, minHeight: proxy.size.height)
                }
                .scrollBounceBehavior(.basedOnSize)
            }
        }
        .onAppear {
            withAnimation(.spring(response: 0.38, dampingFraction: 0.68)) {
                rulesShown = true
            }
        }
    }
}

/// Squash-and-spring press for the phone card's Begin button (the phone's
/// PhonePlayPressStyle is not available to this shared file).
private struct RulesCardPressStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.95 : 1)
            .brightness(configuration.isPressed ? -0.04 : 0)
            .animation(.spring(response: 0.25, dampingFraction: 0.6), value: configuration.isPressed)
    }
}

/// One numbered rule on the TV. Focusable so the Siri Remote can scroll
/// the rules (tvOS scroll views only move with focus); the focused row
/// lifts and gets a soft highlight.
private struct TVRuleRow<Badge: View>: View {
    let number: Int
    let text: String
    let accent: Color
    @ViewBuilder let badge: () -> Badge

    @FocusState private var focused: Bool

    var body: some View {
        HStack(alignment: .top, spacing: 20) {
            badge()
            Text(text)
                .font(.scaled(size: 32, weight: .medium, design: .rounded))
                .foregroundStyle(Color.white.opacity(focused ? 1.0 : 0.92))
                .padding(.top, 4)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 8)
        .background {
            RoundedRectangle(cornerRadius: RulesDesign.buttonRadius, style: .continuous)
                .fill(Color.white.opacity(focused ? 0.1 : 0))
        }
        .overlay {
            RoundedRectangle(cornerRadius: RulesDesign.buttonRadius, style: .continuous)
                .strokeBorder(accent.opacity(focused ? 0.6 : 0), lineWidth: 2)
        }
        .scaleEffect(focused ? 1.02 : 1.0)
        .animation(.easeOut(duration: 0.15), value: focused)
        .focusable()
        .focused($focused)
    }
}
