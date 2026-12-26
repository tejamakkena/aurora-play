import SwiftUI

// MARK: - Drawing a kolam
//
// One curve for each arc, coloured by the thread it belongs to; one thread
// alone turns gold. A knot you can tap shows the colours of the two threads
// beside it, which is the whole game in one picture: two colours can join, one
// colour can split. After a tap the threads visibly let go and tie up the
// other way, and a ring runs out from the knot and its twin. The browser draws
// the same shapes (static/play/js/games/kolam.js).

/// The curves, for a pattern whose dots are 100 apart.
enum KolamCurves {
    static let step: CGFloat = 100
    private static let rim: CGFloat = 42
    private static let near: CGFloat = 30
    private static let off: CGFloat = 20
    private static let bend: CGFloat = 27
    private static let out: [CGPoint] = [CGPoint(x: 0, y: -1), CGPoint(x: 1, y: 0),
                                         CGPoint(x: 0, y: 1), CGPoint(x: -1, y: 0)]

    static func centre(_ dot: Int, _ n: Int) -> CGPoint {
        CGPoint(x: (CGFloat(dot % n) + 0.5) * step, y: (CGFloat(dot / n) + 0.5) * step)
    }

    /// The middle of a knot.
    static func middle(_ pair: (Int, Int), _ n: Int) -> CGPoint {
        let a = centre(pair.0, n)
        let b = centre(pair.1, n)
        return CGPoint(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2)
    }

    /// Where an arc meets one side of its dot, and the point that bends it.
    private static func meet(_ dot: Int, _ side: Int, arriving: Bool,
                             _ n: Int, _ knot: KolamKnot?) -> (point: CGPoint, control: CGPoint) {
        let c = centre(dot, n)
        let o = out[side]
        let t = CGPoint(x: -o.y, y: o.x)
        let s: CGFloat = arriving ? 1 : -1
        let reach: CGFloat
        switch knot {
        case .none:         reach = rim
        case .some(.apart): reach = near
        default:            reach = step / 2
        }
        var p = CGPoint(x: c.x + o.x * reach, y: c.y + o.y * reach)
        var way = t
        if knot == .along {
            p = CGPoint(x: p.x - s * t.x * off, y: p.y - s * t.y * off)
            way = CGPoint(x: s * o.x, y: s * o.y)
        } else if knot == .cross {
            let slant: CGFloat = 0.7071
            way = CGPoint(x: (t.x + s * o.x) * slant, y: (t.y + s * o.y) * slant)
        }
        return (p, CGPoint(x: p.x - s * way.x * bend, y: p.y - s * way.y * bend))
    }

    /// The knot on each side of each dot; nil on the rim.
    private static func around(_ n: Int, _ knots: [KolamKnot]) -> [KolamKnot?] {
        var at = [KolamKnot?](repeating: nil, count: n * n * 4)
        for (pair, knot) in zip(KolamPattern.sides(n), knots) {
            let east: Bool = pair.1 == pair.0 + 1
            at[pair.0 * 4 + (east ? 1 : 2)] = knot
            at[pair.1 * 4 + (east ? 3 : 0)] = knot
        }
        return at
    }

    private static func between(_ a: CGPoint, _ b: CGPoint, _ t: CGFloat) -> CGPoint {
        CGPoint(x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t)
    }

    /// Every arc in one path for each colour, in dot units. With `t` under 1
    /// the threads are part of the way from how they `were`.
    static func paths(n: Int, knots: [KolamKnot], colours: [Int],
                      were: [KolamKnot] = [], t: CGFloat = 1) -> [Int: Path] {
        let at = around(n, knots)
        let was = were.count == knots.count ? around(n, were) : at
        func end(_ dot: Int, _ side: Int, arriving: Bool) -> (point: CGPoint, control: CGPoint) {
            let i: Int = dot * 4 + side
            let new = meet(dot, side, arriving: arriving, n, at[i])
            guard t < 1, was[i] != at[i] else { return new }
            let old = meet(dot, side, arriving: arriving, n, was[i])
            return (between(old.point, new.point, t), between(old.control, new.control, t))
        }
        var paths: [Int: Path] = [:]
        for arc in 0..<min(n * n * 4, colours.count) {
            let dot: Int = arc / 4
            let from: Int = arc % 4
            let to: Int = (arc + 1) % 4
            let a = end(dot, from, arriving: false)
            let b = end(dot, to, arriving: true)
            var path: Path = paths[colours[arc]] ?? Path()
            path.move(to: a.point)
            path.addCurve(to: b.point, control1: a.control, control2: b.control)
            paths[colours[arc]] = path
        }
        return paths
    }
}

/// What was just tapped. `id` changes with every tap, so tapping the same
/// letter twice shows twice.
struct KolamHit: Equatable {
    let letter: String
    let id: Int
}

struct KolamView: View {
    let n: Int
    let knots: [KolamKnot]
    let colours: [Int]
    var letters: [KolamLetter] = []
    /// The letters this phone may tap; the TV has none and lights them all.
    var mine: Set<String> = []
    var lightAll: Bool = false
    /// Off when one person plays: the knots themselves are the buttons.
    var showsLetters: Bool = true
    /// The knot to point at, for a lesson or a hint.
    var hint: String? = nil
    var hit: KolamHit? = nil
    /// The pattern was joined, so the knots go and it is only a drawing.
    var finished: Bool = false
    var onTurn: ((String) -> Void)? = nil

    /// How the threads were before the last tap, and how many times they have
    /// moved: the drawing runs from one whole number to the next.
    @State private var were: [KolamKnot] = []
    @State private var moves: Int = 0

    static let gold = Color(red: 1.0, green: 0.85, blue: 0.30)
    private static let palette: [Color] = [
        Color(red: 1.00, green: 0.48, blue: 0.72), Color(red: 0.31, green: 0.82, blue: 0.77),
        Color(red: 1.00, green: 0.71, blue: 0.33), Color(red: 0.54, green: 0.71, blue: 1.00),
        Color(red: 0.73, green: 0.95, blue: 0.42), Color(red: 0.85, green: 0.65, blue: 1.00),
        Color(red: 1.00, green: 0.54, blue: 0.45), Color(red: 0.96, green: 0.95, blue: 1.00),
    ]
    static let floor = Color(red: 0.14, green: 0.07, blue: 0.25)

    private var threads: Int { Set(colours).count }
    private var isOne: Bool { threads == 1 }

    static func ink(_ colour: Int, one: Bool) -> Color {
        one ? gold : palette[colour % palette.count]
    }

    var body: some View {
        GeometryReader { geo in
            let side: CGFloat = min(geo.size.width, geo.size.height)
            let scale: CGFloat = side / (CGFloat(n) * KolamCurves.step + 24)
            ZStack(alignment: .topLeading) {
                RoundedRectangle(cornerRadius: side * 0.07, style: .continuous)
                    .fill(KolamView.floor)
                    .overlay {
                        RoundedRectangle(cornerRadius: side * 0.07, style: .continuous)
                            .strokeBorder(isOne ? KolamView.gold : Color.white.opacity(0.10),
                                          lineWidth: isOne ? 4 : 2)
                    }
                    .shadow(color: isOne ? KolamView.gold.opacity(0.5) : Color.clear, radius: side * 0.05)
                KolamThreads(n: n, knots: knots, colours: colours, were: were, moves: moves,
                             at: CGFloat(moves))
                if let hit, let letter = letters.first(where: { $0.letter == hit.letter }) {
                    ForEach(letter.at, id: \.self) { knot in
                        KolamRing(size: 48 * scale)
                            .position(place(knot, scale: scale))
                    }
                    .id(hit.id)
                }
                if !finished {
                    ForEach(letters) { letter in
                        ForEach(letter.at, id: \.self) { knot in
                            badge(letter, knot, scale: scale)
                                .position(place(knot, scale: scale))
                        }
                    }
                }
            }
            .frame(width: side, height: side)
            .frame(width: geo.size.width, height: geo.size.height)
        }
        .aspectRatio(1, contentMode: .fit)
        .onChange(of: knots) { old, _ in
            were = old
            if RumpusMotion.reduce {
                moves += 1
            } else {
                withAnimation(.easeInOut(duration: 0.35)) { moves += 1 }
            }
        }
        .accessibilityElement(children: .contain)
        .accessibilityLabel(isOne ? "The pattern is one thread" : "The pattern is \(threads) separate threads")
    }

    private func place(_ knot: Int, scale: CGFloat) -> CGPoint {
        let pairs = KolamPattern.sides(n)
        guard pairs.indices.contains(knot) else { return .zero }
        let middle = KolamCurves.middle(pairs[knot], n)
        return CGPoint(x: (middle.x + 12) * scale, y: (middle.y + 12) * scale)
    }

    @ViewBuilder
    private func badge(_ letter: KolamLetter, _ knot: Int, scale: CGFloat) -> some View {
        let own: Bool = lightAll || mine.contains(letter.letter)
        let beside = KolamPattern.beside(n, knot, knots, colours)
        let face = KolamKnotFace(beside: beside, one: isOne, letter: showsLetters ? letter.letter : nil,
                                 own: own, scale: scale)
            .background {
                if hint == letter.letter { KolamPulse(size: 42 * scale) }
            }

        if let onTurn, mine.contains(letter.letter) {
            face
                .padding(15 * scale)                 // a finger is bigger than a knot
                .contentShape(Circle())
                .onTapGesture { onTurn(letter.letter) }
                .accessibilityElement()
                .accessibilityLabel((letter.at.count > 1 ? "Knot \(letter.letter) and its twin, " : "Knot \(letter.letter), ")
                                    + (beside.twoColours ? "between two threads" : "one thread on both sides"))
                .accessibilityAddTraits(.isButton)
                .accessibilityAction { onTurn(letter.letter) }
                // With letters shown, the big buttons below say the same. A
                // knot and its twin are one button, not two.
                .accessibilityHidden(showsLetters || knot != letter.at.first)
        } else {
            face.accessibilityHidden(true)
        }
    }
}

/// The threads and dots. `at` runs from one move to the next while a knot is
/// being tied the other way.
private struct KolamThreads: View, Animatable {
    let n: Int
    let knots: [KolamKnot]
    let colours: [Int]
    let were: [KolamKnot]
    let moves: Int
    var at: CGFloat

    var animatableData: CGFloat {
        get { at }
        set { at = newValue }
    }

    var body: some View {
        let t: CGFloat = min(1, max(0, 1 - (CGFloat(moves) - at)))
        let isOne: Bool = Set(colours).count == 1
        Canvas { context, size in
            let scale: CGFloat = size.width / (CGFloat(n) * KolamCurves.step + 24)
            context.scaleBy(x: scale, y: scale)
            context.translateBy(x: 12, y: 12)
            let style = StrokeStyle(lineWidth: 9.5, lineCap: .round, lineJoin: .round)
            let paths = KolamCurves.paths(n: n, knots: knots, colours: colours, were: were, t: t)
            for colour in paths.keys.sorted() {
                guard let path = paths[colour] else { continue }
                context.stroke(path, with: .color(KolamView.ink(colour, one: isOne)), style: style)
            }
            for dot in 0..<(n * n) {
                let c = KolamCurves.centre(dot, n)
                context.fill(Path(ellipseIn: CGRect(x: c.x - 7, y: c.y - 7, width: 14, height: 14)),
                             with: .color(.white))
            }
        }
    }
}

/// A knot: two halves in the colours of the threads beside it. Yours are big
/// with a white edge; somebody else's are a ring round their letter.
private struct KolamKnotFace: View {
    let beside: KolamBeside
    let one: Bool
    let letter: String?
    let own: Bool
    let scale: CGFloat

    var body: some View {
        ZStack {
            Circle().fill(own ? Color.white : KolamView.floor)
                .frame(width: (own ? 42 : 36) * scale, height: (own ? 42 : 36) * scale)
            ZStack {
                KolamHalf().fill(KolamView.ink(beside.first, one: one))
                KolamHalf().fill(KolamView.ink(beside.second, one: one))
                    .rotationEffect(.degrees(180))
            }
            .frame(width: (own ? 34 : 32) * scale, height: (own ? 34 : 32) * scale)
            .rotationEffect(.degrees(Double(beside.degrees)))
            if !own {
                Circle().fill(KolamView.floor)
                    .frame(width: 24 * scale, height: 24 * scale)
            }
            if let letter {
                Text(letter)
                    .font(.system(size: (own ? 21 : 16) * scale, weight: .black, design: .rounded))
                    .foregroundStyle(own ? KolamView.floor : Color(red: 0.91, green: 0.87, blue: 1.0))
            }
        }
    }
}

/// The east half of a disc.
private struct KolamHalf: Shape {
    func path(in rect: CGRect) -> Path {
        var path = Path()
        path.addArc(center: CGPoint(x: rect.midX, y: rect.midY), radius: rect.width / 2,
                    startAngle: .degrees(-90), endAngle: .degrees(90), clockwise: false)
        path.closeSubpath()
        return path
    }
}

/// Runs out once from a knot that was tapped.
private struct KolamRing: View {
    let size: CGFloat
    @State private var gone = false

    var body: some View {
        Circle()
            .stroke(Color.white, lineWidth: size * 0.1)
            .frame(width: size, height: size)
            .scaleEffect(gone ? 2.2 : 0.8)
            .opacity(gone ? 0 : 0.9)
            .allowsHitTesting(false)
            .accessibilityHidden(true)
            .onAppear {
                guard !RumpusMotion.reduce else { gone = true; return }
                withAnimation(.easeOut(duration: 0.7)) { gone = true }
            }
    }
}

/// A gold ring that breathes: "this one".
private struct KolamPulse: View {
    let size: CGFloat

    var body: some View {
        Circle()
            .stroke(KolamView.gold, lineWidth: size * 0.12)
            .frame(width: size, height: size)
            .phaseAnimator(RumpusMotion.loopPhases) { ring, wide in
                ring.scaleEffect(wide ? 1.65 : 1.22)
                    .opacity(wide ? 0.35 : 1)
            } animation: { _ in .easeInOut(duration: 0.7) }
            .allowsHitTesting(false)
            .accessibilityHidden(true)
    }
}
