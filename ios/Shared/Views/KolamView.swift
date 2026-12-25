import SwiftUI

// MARK: - Drawing a kolam
//
// One curve for each arc, coloured by the thread it belongs to; one thread
// alone turns gold. The browser draws the same shapes
// (static/play/js/games/kolam.js).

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

    /// Every arc in one path for each colour, in dot units.
    static func paths(n: Int, knots: [KolamKnot], colours: [Int]) -> [Int: Path] {
        var at = [KolamKnot?](repeating: nil, count: n * n * 4)
        for (pair, knot) in zip(KolamPattern.sides(n), knots) {
            let east: Bool = pair.1 == pair.0 + 1
            at[pair.0 * 4 + (east ? 1 : 2)] = knot
            at[pair.1 * 4 + (east ? 3 : 0)] = knot
        }
        var paths: [Int: Path] = [:]
        for arc in 0..<min(n * n * 4, colours.count) {
            let dot: Int = arc / 4
            let from: Int = arc % 4
            let to: Int = (arc + 1) % 4
            let a = meet(dot, from, arriving: false, n, at[dot * 4 + from])
            let b = meet(dot, to, arriving: true, n, at[dot * 4 + to])
            var path: Path = paths[colours[arc]] ?? Path()
            path.move(to: a.point)
            path.addCurve(to: b.point, control1: a.control, control2: b.control)
            paths[colours[arc]] = path
        }
        return paths
    }
}

struct KolamView: View {
    let n: Int
    let knots: [KolamKnot]
    let colours: [Int]
    var letters: [KolamLetter] = []
    /// The letters this phone may turn; the TV has none and lights them all.
    var mine: Set<String> = []
    var lightAll: Bool = false
    var onTurn: ((String) -> Void)? = nil

    static let gold = Color(red: 1.0, green: 0.85, blue: 0.30)
    private static let palette: [Color] = [
        Color(red: 1.00, green: 0.48, blue: 0.72), Color(red: 0.31, green: 0.82, blue: 0.77),
        Color(red: 1.00, green: 0.71, blue: 0.33), Color(red: 0.54, green: 0.71, blue: 1.00),
        Color(red: 0.73, green: 0.95, blue: 0.42), Color(red: 0.85, green: 0.65, blue: 1.00),
        Color(red: 1.00, green: 0.54, blue: 0.45), Color(red: 0.96, green: 0.95, blue: 1.00),
    ]
    private static let floor = Color(red: 0.14, green: 0.07, blue: 0.25)

    private var threads: Int { Set(colours).count }
    private var isOne: Bool { threads == 1 }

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
                drawing
                    .id(knots)                       // a turn fades into the next picture
                    .transition(.opacity)
                ForEach(letters) { letter in
                    ForEach(letter.at, id: \.self) { knot in
                        badge(letter, scale: scale)
                            .position(place(knot, scale: scale))
                    }
                }
            }
            .frame(width: side, height: side)
            .frame(width: geo.size.width, height: geo.size.height)
            .animation(.easeOut(duration: 0.25), value: knots)
        }
        .aspectRatio(1, contentMode: .fit)
        .accessibilityElement(children: .contain)
        .accessibilityLabel(isOne ? "The pattern is one thread" : "The pattern is \(threads) separate threads")
    }

    private var drawing: some View {
        Canvas { context, size in
            let scale: CGFloat = size.width / (CGFloat(n) * KolamCurves.step + 24)
            context.scaleBy(x: scale, y: scale)
            context.translateBy(x: 12, y: 12)
            let style = StrokeStyle(lineWidth: 9.5, lineCap: .round, lineJoin: .round)
            let paths = KolamCurves.paths(n: n, knots: knots, colours: colours)
            for colour in paths.keys.sorted() {
                guard let path = paths[colour] else { continue }
                let ink: Color = isOne ? KolamView.gold : KolamView.palette[colour % KolamView.palette.count]
                context.stroke(path, with: .color(ink), style: style)
            }
            for dot in 0..<(n * n) {
                let c = KolamCurves.centre(dot, n)
                context.fill(Path(ellipseIn: CGRect(x: c.x - 7, y: c.y - 7, width: 14, height: 14)),
                             with: .color(.white))
            }
        }
    }

    private func place(_ knot: Int, scale: CGFloat) -> CGPoint {
        let pairs = KolamPattern.sides(n)
        guard pairs.indices.contains(knot) else { return .zero }
        let middle = KolamCurves.middle(pairs[knot], n)
        return CGPoint(x: (middle.x + 12) * scale, y: (middle.y + 12) * scale)
    }

    @ViewBuilder
    private func badge(_ letter: KolamLetter, scale: CGFloat) -> some View {
        let own: Bool = lightAll || mine.contains(letter.letter)
        let face = ZStack {
            Circle().fill(own ? KolamView.gold : Color(red: 0.23, green: 0.16, blue: 0.40))
            Circle().strokeBorder(own ? Color.white : Color(red: 0.61, green: 0.53, blue: 0.88),
                                  lineWidth: 2.5 * scale)
            Text(letter.letter)
                .font(.system(size: 20 * scale, weight: .black, design: .rounded))
                .foregroundStyle(own ? KolamView.floor : Color(red: 0.91, green: 0.87, blue: 1.0))
        }
        .frame(width: 32 * scale, height: 32 * scale)

        if let onTurn, mine.contains(letter.letter) {
            face
                .padding(16 * scale)                 // a finger is bigger than a knot
                .contentShape(Circle())
                .onTapGesture { onTurn(letter.letter) }
                .accessibilityHidden(true)           // the big buttons below say the same
        } else {
            face.accessibilityHidden(true)
        }
    }
}
