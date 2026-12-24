import SwiftUI

/// A small shared visual kit for the TV boards: design tokens, purple cards,
/// particle bursts, big text, a popping score counter, a 3D card flip and the
/// winner banner. The backdrop, titles, clock and score pods are in
/// TVBoardKit.swift.
///
/// Everything here is plain SwiftUI available on tvOS 17 (no MeshGradient,
/// no SceneKit), drawn mostly through Canvas so a burst of a hundred particles
/// costs one layer, not a hundred views.

// MARK: - Tokens

enum TVTheme {
    // MARK: Shared palette
    //
    // One palette for the whole product: these all forward to `ShellTheme`,
    // whose hexes are the same ones `PhonePlayDesign` uses on the phone. A
    // board reaches for a name here instead of a raw SwiftUI colour, so
    // "red" means the same red on the TV and in your hand.

    static let bg = RumpusLook.night
    static let surface = RumpusLook.sceneBottom
    static let surface2 = RumpusLook.sceneTop

    static let green = ShellTheme.green
    /// Bright blue for game pieces (PhonePlayDesign.ice), not the shell lilac.
    static let cyan = Color(hex: "38D6F5")
    static let yellow = ShellTheme.yellow
    static let purple = ShellTheme.purple
    static let orange = ShellTheme.orange
    static let red = ShellTheme.red
    static let pink = ShellTheme.pink
    static let blue = ShellTheme.blue
    static let indigo = ShellTheme.indigo
    static let violet = ShellTheme.violet

    static let gold = ShellTheme.gold
    static let danger = ShellTheme.red
    static let success = ShellTheme.green
    static let textSecondary = ShellTheme.textSecondary
    static let textTertiary = ShellTheme.textTertiary
    static let text2 = ShellTheme.text2
    static let text3 = ShellTheme.text3

    static let cardRadius: CGFloat = ShellTheme.cardRadius
    static let buttonRadius: CGFloat = ShellTheme.buttonRadius

    static let confetti: [Color] = ShellTheme.confettiColors

    /// Phone Play's diagonal wash, spelled the same way here.
    static func gradient(_ colors: [Color]) -> LinearGradient {
        LinearGradient(colors: colors, startPoint: .topLeading, endPoint: .bottomTrailing)
    }

    /// Rounded display face used for every big number and title.
    static func display(_ size: CGFloat, _ weight: Font.Weight = .heavy) -> Font {
        Font.system(size: size, weight: weight, design: .rounded)
    }
}

// MARK: - Glass card

/// The shared purple card; pass `glow` to make it the highlighted one
/// (current player, winning answer...), or `tint` for a hint of a team colour.
struct TVGlassCard<Content: View>: View {
    private let cornerRadius: CGFloat
    private let tint: Color
    private let glow: Color?
    private let padding: CGFloat
    private let content: Content

    init(cornerRadius: CGFloat = ShellTheme.cardRadius, tint: Color = .white, glow: Color? = nil,
         padding: CGFloat = 28, @ViewBuilder content: () -> Content) {
        self.cornerRadius = cornerRadius
        self.tint = tint
        self.glow = glow
        self.padding = padding
        self.content = content()
    }

    private var shape: RoundedRectangle {
        RoundedRectangle(cornerRadius: cornerRadius, style: .continuous)
    }

    var body: some View {
        content
            .padding(padding)
            .background(cardFill)
            .overlay(cardBorder)
            .shadow(color: shadowColor, radius: glow == nil ? 18 : 30, x: 0, y: glow == nil ? 12 : 0)
    }

    private var shadowColor: Color {
        if let glow { return glow.opacity(0.45) }
        return Color.black.opacity(0.35)
    }

    private var cardFill: some View {
        // Painted, not a system Material: a Material re-blurs whatever is
        // behind it every frame.
        shape.fill(LinearGradient(colors: glow == nil
                                    ? [RumpusLook.sceneTop.opacity(0.8), RumpusLook.sceneBottom.opacity(0.95)]
                                    : [RumpusLook.sceneGlow, RumpusLook.sceneTop],
                                  startPoint: .top, endPoint: .bottom))
            .overlay {
                shape.fill(LinearGradient(colors: [tint.opacity(0.16), tint.opacity(0)],
                                          startPoint: .topLeading, endPoint: .center))
            }
    }

    private var cardBorder: some View {
        shape.strokeBorder(glow ?? Color.white.opacity(0.14), lineWidth: glow == nil ? 1.5 : 4)
    }
}

// MARK: - Big text

/// Big, flat and heavy: the size carries it, not a neon glow.
struct TVGlowText: View {
    let text: String
    var size: CGFloat = 64
    var weight: Font.Weight = .black
    var color: Color = RumpusLook.accent

    var body: some View {
        Text(text)
            .font(TVTheme.display(size, weight))
            .foregroundStyle(color)
            .shadow(color: RumpusLook.night.opacity(0.6), radius: 0, x: 0, y: max(2, size * 0.05))
    }
}

// MARK: - Popping number

/// An integer that rolls to its new value and pops when it changes -- for
/// scores, pots and submission counts.
struct TVPopNumber: View {
    let value: Int
    var size: CGFloat = 48
    var color: Color = .white
    var glow: Bool = false

    @State private var pop: CGFloat = 1

    var body: some View {
        Text("\(value)")
            .font(TVTheme.display(size, .black))
            .monospacedDigit()
            .foregroundStyle(color)
            .contentTransition(.numericText())
            .animation(.spring(response: 0.4, dampingFraction: 0.75), value: value)
            .scaleEffect(pop)
            .shadow(color: color.opacity(glow ? 0.6 : 0), radius: size * 0.22)
            .onChange(of: value) { oldValue, newValue in
                guard oldValue != newValue else { return }
                withAnimation(.spring(response: 0.16, dampingFraction: 0.5)) { pop = 1.32 }
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.18) {
                    withAnimation(.spring(response: 0.45, dampingFraction: 0.6)) { pop = 1 }
                }
            }
    }
}

// MARK: - Staggered entrance

/// Rises, un-tilts and fades a view in, `index * step` seconds after it
/// first appears. Re-keying the view (`.id`) replays it.
struct TVStaggeredAppear: ViewModifier {
    let index: Int
    var step: Double = 0.08

    @State private var shown = false

    func body(content: Content) -> some View {
        content
            .opacity(shown ? 1 : 0)
            .offset(y: shown ? 0 : 46)
            .scaleEffect(shown ? 1 : 0.88)
            .rotation3DEffect(.degrees(shown ? 0 : 38), axis: (x: 1, y: 0, z: 0),
                              anchor: .bottom, perspective: 0.6)
            .onAppear {
                withAnimation(.spring(response: 0.6, dampingFraction: 0.72)
                    .delay(Double(index) * step)) {
                    shown = true
                }
            }
    }
}

extension View {
    func tvStaggeredAppear(index: Int, step: Double = 0.08) -> some View {
        modifier(TVStaggeredAppear(index: index, step: step))
    }
}

// MARK: - 3D card flip

/// Shows `front` or `back` of a card with a real Y-axis flip. The face
/// switch happens per animation frame (at 90 degrees), not at the end of the
/// animation, so neither face is ever seen mirrored.
struct TVFlipCard<Front: View, Back: View>: View {
    let isFaceUp: Bool
    private let front: Front
    private let back: Back

    init(isFaceUp: Bool, @ViewBuilder front: () -> Front, @ViewBuilder back: () -> Back) {
        self.isFaceUp = isFaceUp
        self.front = front()
        self.back = back()
    }

    var body: some View {
        let angle: Double = isFaceUp ? 0 : 180
        ZStack {
            back
                .rotation3DEffect(.degrees(180), axis: (x: 0, y: 1, z: 0))
                .modifier(TVFlipFaceVisibility(angle: angle, isFront: false))
            front
                .modifier(TVFlipFaceVisibility(angle: angle, isFront: true))
        }
        .rotation3DEffect(.degrees(angle), axis: (x: 0, y: 1, z: 0), perspective: 0.45)
    }
}

private struct TVFlipFaceVisibility: ViewModifier, Animatable {
    var angle: Double
    let isFront: Bool

    var animatableData: Double {
        get { angle }
        set { angle = newValue }
    }

    func body(content: Content) -> some View {
        let frontShowing: Bool = angle < 90
        return content.opacity(frontShowing == isFront ? 1 : 0)
    }
}

// MARK: - Hero letter

/// The round's letter on a chunky yellow tile that sways gently in 3D and
/// spins in when the letter changes. Used by NPAT, Atlas and Antakshari.
struct TVHeroLetter: View {
    let letter: String
    var tileSize: CGFloat = 260

    @State private var spin: Double = 0

    var body: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 30.0, paused: RumpusMotion.reduce)) { timeline in
            let t: Double = timeline.date.timeIntervalSinceReferenceDate
            tile
                .rotation3DEffect(.degrees(9 * sin(t * 0.9)), axis: (x: 0, y: 1, z: 0),
                                  perspective: 0.5)
                .rotation3DEffect(.degrees(5 * cos(t * 0.7)), axis: (x: 1, y: 0, z: 0),
                                  perspective: 0.5)
        }
        // The spin lives outside the per-frame sway so its spring animation
        // is never overwritten by the timeline's own redraws.
        .rotation3DEffect(.degrees(spin), axis: (x: 0, y: 1, z: 0), perspective: 0.5)
        .frame(width: tileSize * 1.2, height: tileSize * 1.2)
        .onChange(of: letter) { _, _ in
            withAnimation(.spring(response: 0.9, dampingFraction: 0.7)) { spin += 360 }
        }
    }

    private var tile: some View {
        let shape = RoundedRectangle(cornerRadius: tileSize * 0.24, style: .continuous)
        return ZStack {
            shape.fill(Color(hex: "C98A12")).offset(y: tileSize * 0.055)
            shape.fill(RumpusLook.accent)
            shape.fill(LinearGradient(colors: [Color.white.opacity(0.35), Color.white.opacity(0)],
                                      startPoint: .top, endPoint: .center))
            Text(letter.isEmpty ? "?" : letter)
                .font(TVTheme.display(tileSize * 0.68, .black))
                .foregroundStyle(RumpusLook.ink)
        }
        .frame(width: tileSize, height: tileSize)
    }
}

// MARK: - Particle bursts

/// Confetti thrown up from `origin` (a unit point in this view's bounds)
/// every time `trigger` changes, and once on appear when `fireOnAppear`.
struct TVConfettiBurst: View {
    let trigger: Int
    var fireOnAppear: Bool = false
    var origin: UnitPoint = UnitPoint(x: 0.5, y: 0.45)
    var colors: [Color] = TVTheme.confetti
    var count: Int = 110
    var duration: Double = 2.8

    var body: some View {
        TVBurstLayer(trigger: trigger, fireOnAppear: fireOnAppear, duration: duration) { ctx, size, elapsed, seed in
            TVBurstPainter.confetti(&ctx, size: size, elapsed: elapsed, seed: seed,
                                    origin: CGPoint(x: size.width * origin.x, y: size.height * origin.y),
                                    colors: colors, count: count, duration: duration)
        }
    }
}

/// A small spark shower plus a shockwave ring at `origin` (in points, in
/// this view's own coordinate space) every time `trigger` changes.
struct TVParticleBurst: View {
    let trigger: Int
    let origin: CGPoint
    var color: Color = .white
    var count: Int = 18
    var reach: CGFloat = 140
    var duration: Double = 0.75

    var body: some View {
        TVBurstLayer(trigger: trigger, fireOnAppear: false, duration: duration) { ctx, _, elapsed, seed in
            TVBurstPainter.sparks(&ctx, elapsed: elapsed, seed: seed, origin: origin,
                                  color: color, count: count, reach: reach, duration: duration)
        }
    }
}

/// Runs a short-lived TimelineView only while a burst is in flight, so an
/// idle burst layer costs nothing.
private struct TVBurstLayer: View {
    let trigger: Int
    let fireOnAppear: Bool
    let duration: Double
    let paint: (inout GraphicsContext, CGSize, Double, Int) -> Void

    @State private var firedAt: Date = .distantPast
    @State private var running = false

    var body: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 60.0, paused: !running)) { timeline in
            Canvas { ctx, size in
                let elapsed: Double = timeline.date.timeIntervalSince(firedAt)
                if elapsed >= 0 && elapsed < duration {
                    paint(&ctx, size, elapsed, trigger)
                }
            }
        }
        .allowsHitTesting(false)
        .onAppear { if fireOnAppear { fire() } }
        .onChange(of: trigger) { _, _ in fire() }
    }

    private func fire() {
        let now = Date()
        firedAt = now
        running = true
        DispatchQueue.main.asyncAfter(deadline: .now() + duration + 0.1) {
            if firedAt == now { running = false }
        }
    }
}

enum TVBurstPainter {
    /// Deterministic 0..<1 noise, so a burst needs no stored particles.
    static func noise(_ seed: Int, _ i: Int, _ k: Int) -> Double {
        let v: Double = sin(Double(seed % 997) * 12.9898 + Double(i) * 78.233 + Double(k) * 37.719) * 43758.5453
        return v - v.rounded(.down)
    }

    static func confetti(_ ctx: inout GraphicsContext, size: CGSize, elapsed: Double, seed: Int,
                         origin: CGPoint, colors: [Color], count: Int, duration: Double) {
        guard !colors.isEmpty else { return }
        let t: Double = elapsed
        let drag: Double = 1.6
        let travel: Double = (1 - exp(-drag * t)) / drag
        let fade: Double = max(0, min(1, (duration - t) / (duration * 0.35)))
        for i in 0..<max(count, 0) {
            let angle: Double = -Double.pi / 2 + (noise(seed, i, 1) - 0.5) * 2.6
            let speed: Double = 700 + noise(seed, i, 2) * 1100
            let x: Double = Double(origin.x) + cos(angle) * speed * travel
            let y: Double = Double(origin.y) + sin(angle) * speed * travel + 420 * t * t
            let w: Double = 12 + noise(seed, i, 3) * 12
            let flutter: Double = abs(cos(t * (5 + noise(seed, i, 4) * 7) + noise(seed, i, 5) * 6))
            let h: Double = max(1.5, w * 0.55 * flutter)
            let rot: Double = noise(seed, i, 6) * 6.28 + t * (3 + noise(seed, i, 7) * 6)

            var piece = ctx
            piece.translateBy(x: CGFloat(x), y: CGFloat(y))
            piece.rotate(by: Angle(radians: rot))
            piece.opacity = fade
            let rect = CGRect(x: -w / 2, y: -h / 2, width: w, height: h)
            piece.fill(Path(roundedRect: rect, cornerRadius: 2),
                       with: .color(colors[i % colors.count]))
        }
    }

    static func sparks(_ ctx: inout GraphicsContext, elapsed: Double, seed: Int, origin: CGPoint,
                       color: Color, count: Int, reach: CGFloat, duration: Double) {
        let p: Double = max(0, min(1, elapsed / max(duration, 0.01)))
        let ease: Double = 1 - (1 - p) * (1 - p) * (1 - p)
        let fade: Double = 1 - p

        // Shockwave ring.
        let ring: CGFloat = reach * 0.75 * CGFloat(ease)
        ctx.stroke(Path(ellipseIn: CGRect(x: origin.x - ring, y: origin.y - ring,
                                          width: ring * 2, height: ring * 2)),
                   with: .color(color.opacity(0.7 * fade)), lineWidth: CGFloat(2 + 6 * fade))

        // Core flash.
        if p < 0.3 {
            let core: CGFloat = reach * 0.35
            ctx.fill(Path(ellipseIn: CGRect(x: origin.x - core, y: origin.y - core,
                                            width: core * 2, height: core * 2)),
                     with: .radialGradient(Gradient(colors: [Color.white.opacity(0.9 * (1 - p / 0.3)),
                                                             color.opacity(0)]),
                                           center: origin, startRadius: 0, endRadius: core))
        }

        // Streaks.
        var layer = ctx
        layer.blendMode = .plusLighter
        for i in 0..<max(count, 0) {
            let angle: Double = Double(i) / Double(max(count, 1)) * 2 * Double.pi + noise(seed, i, 1) * 0.6
            let dist: Double = Double(reach) * (0.55 + 0.6 * noise(seed, i, 2))
            let head: Double = dist * ease
            let tail: Double = dist * max(0, ease - 0.18)
            let dx: Double = cos(angle), dy: Double = sin(angle)
            var streak = Path()
            streak.move(to: CGPoint(x: Double(origin.x) + dx * tail, y: Double(origin.y) + dy * tail))
            streak.addLine(to: CGPoint(x: Double(origin.x) + dx * head, y: Double(origin.y) + dy * head))
            let tint: Color = i % 3 == 0 ? Color.white : color
            layer.stroke(streak, with: .color(tint.opacity(fade)),
                         style: StrokeStyle(lineWidth: CGFloat(1.5 + 3.5 * fade), lineCap: .round))
        }
    }
}

// MARK: - Winner banner

/// The end-of-game card: Rumpo in his crown, the winner's name and a confetti
/// shower. Sized to its content, so it can sit in an overlay or a ZStack
/// without pushing the board's layout around.
struct TVWinnerBanner: View {
    let title: String
    let headline: String
    var detail: String? = nil
    var celebrate: Bool = true

    @State private var appeared = false
    @State private var cheers: Int = 0

    var body: some View {
        card
            .scaleEffect(appeared ? 1 : 0.55)
            .rotation3DEffect(.degrees(appeared ? 0 : 75), axis: (x: 1, y: 0, z: 0),
                              anchor: .center, perspective: 0.6)
            .opacity(appeared ? 1 : 0)
            .background(confetti)
            .onAppear {
                withAnimation(.spring(response: 0.7, dampingFraction: 0.68)) { appeared = true }
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { cheers += 1 }
            }
    }

    @ViewBuilder private var confetti: some View {
        if celebrate {
            TVConfettiBurst(trigger: 1, fireOnAppear: true, origin: UnitPoint(x: 0.5, y: 0.55))
                .frame(width: 1600, height: 1000)
        }
    }

    private var card: some View {
        VStack(spacing: 6) {
            // He stands half out of the card.
            Color.clear
                .frame(width: 300, height: 170)
                .overlay(alignment: .bottom) {
                    RumpoView(art: .crown, cheers: cheers)
                        .frame(width: 320, height: 280, alignment: .bottom)
                }
            Text(title)
                .font(ShellTheme.display(30, weight: .bold))
                .foregroundStyle(Color.white.opacity(0.8))
            Text(headline)
                .font(ShellTheme.display(88, weight: .black))
                .foregroundStyle(RumpusLook.accent)
                .lineLimit(1)
                .minimumScaleFactor(0.5)
            if let detail {
                Text(detail)
                    .font(ShellTheme.display(28, weight: .bold))
                    .foregroundStyle(Color.white.opacity(0.8))
            }
        }
        .padding(.horizontal, 90)
        .padding(.top, 10)
        .padding(.bottom, 44)
        .background {
            // Solid, so the board underneath never shows through the name.
            let shape = RoundedRectangle(cornerRadius: ShellTheme.cardRadius, style: .continuous)
            shape.fill(RumpusLook.sceneBottom)
                .overlay { TVPanelSurface(radius: ShellTheme.cardRadius, lit: true) }
                .shadow(color: Color.black.opacity(0.6), radius: 50, y: 24)
        }
    }
}
