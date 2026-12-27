import SwiftUI

// MARK: - A picture of the ropes
//
// The TV and the home screen's card draw the ropes flat: braided, lit from the
// top left, each with a shadow on whatever it lies across, so that an old Apple
// TV has no trouble with it. The tray people put their fingers on is the 3D one
// (RopeTray.swift, and static/play/js/ropes in the browser). Everything is in
// the tray's own units, 100 across.

/// A colour that can be mixed.
struct RopeInk: Equatable {
    let r: Double
    let g: Double
    let b: Double

    init(_ hex: UInt32) {
        r = Double(hex >> 16 & 255) / 255
        g = Double(hex >> 8 & 255) / 255
        b = Double(hex & 255) / 255
    }

    private init(r: Double, g: Double, b: Double) {
        self.r = r
        self.g = g
        self.b = b
    }

    func mixed(_ to: RopeInk, _ t: Double) -> RopeInk {
        RopeInk(r: r + (to.r - r) * t, g: g + (to.g - g) * t, b: b + (to.b - b) * t)
    }
    func dark(_ t: Double) -> Color { mixed(RopeInk(0x12042e), t).color }
    func pale(_ t: Double) -> Color { mixed(RopeInk(0xffffff), t).color }
    var color: Color { Color(red: r, green: g, blue: b) }
    /// As a web page writes it.
    var css: String {
        String(format: "#%02x%02x%02x", Int((r * 255).rounded()), Int((g * 255).rounded()), Int((b * 255).rounded()))
    }

    /// Everybody's colour, in the order people first hold a rope, with its name.
    static let people: [(name: String, ink: RopeInk)] = [
        ("red", RopeInk(0xf2453d)), ("blue", RopeInk(0x2f8df5)), ("yellow", RopeInk(0xffc21a)),
        ("green", RopeInk(0x33c052)), ("pink", RopeInk(0xff6fb5)), ("orange", RopeInk(0xff8420)),
        ("white", RopeInk(0xf3efe6)), ("teal", RopeInk(0x22c7c9)),
    ]
    /// Eight ropes for one person.
    static let solo: [RopeInk] = people.map(\.ink)

    /// A person's second rope is paler, so that their own don't run together.
    static func room(_ ropes: [RopeLine]) -> [RopeInk] {
        var before: [String: Int] = [:]
        return ropes.map { rope in
            let ink = people[rope.colour % people.count].ink
            let count = before[rope.owner, default: 0]
            before[rope.owner] = count + 1
            return count % 2 == 1 ? ink.mixed(RopeInk(0xffffff), 0.45) : ink
        }
    }
}

/// A rope made smooth, and how far along it each place is.
struct RopeCurve {
    var at: [CGPoint] = []
    var up: [CGFloat] = []
    var along: [CGFloat] = []

    init(at: [CGPoint], up: [CGFloat], along: [CGFloat]) {
        self.at = at
        self.up = up
        self.along = along
    }

    /// `keep`: how much of it has not wound in yet, from its screw.
    init(_ points: [RopePoint], keep: Double = 1, fromStart: Bool = true) {
        guard points.count > 1 else { return }
        for k in 0..<(points.count - 1) {
            let a = points[max(0, k - 1)]
            let b = points[k]
            let c = points[k + 1]
            let d = points[min(points.count - 1, k + 2)]
            for part in 0..<3 {
                let t = Double(part) / 3
                let t2: Double = t * t
                let t3: Double = t2 * t
                let wa: Double = -0.5 * t3 + t2 - 0.5 * t
                let wb: Double = 1.5 * t3 - 2.5 * t2 + 1
                let wc: Double = -1.5 * t3 + 2 * t2 + 0.5 * t
                let wd: Double = 0.5 * t3 - 0.5 * t2
                let x: Double = a.x * wa + b.x * wb + c.x * wc + d.x * wd
                let y: Double = a.y * wa + b.y * wb + c.y * wc + d.y * wd
                let z: Double = a.z * wa + b.z * wb + c.z * wc + d.z * wd
                at.append(CGPoint(x: x, y: y))
                up.append(CGFloat(z))
            }
        }
        let last = points[points.count - 1]
        at.append(CGPoint(x: last.x, y: last.y))
        up.append(CGFloat(last.z))
        if keep < 1 {
            let count = max(2, Int(Double(at.count) * keep))
            at = Array(fromStart ? at.prefix(count) : at.suffix(count))
            up = Array(fromStart ? up.prefix(count) : up.suffix(count))
        }
        along = [0]
        for i in 1..<at.count { along.append(along[i - 1] + hypot(at[i].x - at[i - 1].x, at[i].y - at[i - 1].y)) }
    }

    /// The stretch round one place.
    func piece(_ middle: Int, _ reach: Int) -> RopeCurve {
        let part = max(0, middle - reach)..<min(at.count, middle + reach + 2)
        return RopeCurve(at: Array(at[part]), up: Array(up[part]), along: Array(along[part]))
    }

    func path(_ x: CGFloat = 0, _ y: CGFloat = 0) -> Path {
        var path = Path()
        path.addLines(at.map { CGPoint(x: $0.x + x, y: $0.y + y) })
        return path
    }
}

/// A place where one rope lies on another.
struct RopeCrossing {
    let top: Int
    let topAt: Int
    let low: Int
    let lowAt: Int
    let up: CGFloat

    static func all(_ curves: [RopeCurve]) -> [RopeCrossing] {
        var found: [RopeCrossing] = []
        for a in curves.indices {
            for b in a..<curves.count {
                pair(curves, a, b, into: &found)
            }
        }
        return found.sorted { $0.up < $1.up }
    }

    private static func pair(_ curves: [RopeCurve], _ a: Int, _ b: Int, into found: inout [RopeCrossing]) {
        let one = curves[a].at
        let two = curves[b].at
        guard one.count > 1, two.count > 1 else { return }
        for i in 0..<(one.count - 1) {
            let p = one[i]
            let dx: CGFloat = one[i + 1].x - p.x
            let dy: CGFloat = one[i + 1].y - p.y
            var j = a == b ? i + 6 : 0
            while j < two.count - 1 {
                defer { j += 1 }
                let ex: CGFloat = two[j].x - p.x
                let ey: CGFloat = two[j].y - p.y
                if abs(ex) > 4 || abs(ey) > 4 { continue }
                let fx: CGFloat = two[j + 1].x - two[j].x
                let fy: CGFloat = two[j + 1].y - two[j].y
                let det: CGFloat = dx * fy - dy * fx
                if det == 0 { continue }
                let t: CGFloat = (ex * fy - ey * fx) / det
                let u: CGFloat = (ex * dy - ey * dx) / det
                if t < 0 || t >= 1 || u < 0 || u >= 1 { continue }
                if curves[a].up[i] >= curves[b].up[j] {
                    found.append(RopeCrossing(top: a, topAt: i, low: b, lowAt: j, up: curves[a].up[i]))
                } else {
                    found.append(RopeCrossing(top: b, topAt: j, low: a, lowAt: i, up: curves[b].up[j]))
                }
            }
        }
    }
}

enum RopeArt {
    static let width: CGFloat = 4.2
    private static let night = Color(red: 11 / 255, green: 2 / 255, blue: 32 / 255)
    private static let glow = Color(red: 1, green: 226 / 255, blue: 122 / 255)

    private static func style(_ width: CGFloat, _ cap: CGLineCap = .round) -> StrokeStyle {
        StrokeStyle(lineWidth: width, lineCap: cap, lineJoin: .round)
    }

    static func tray(_ g: GraphicsContext, _ size: CGSize) {
        let colors = Gradient(colors: [RopeInk(0x7443dc).color, RopeInk(0x5b32b4).color])
        g.fill(Path(CGRect(origin: .zero, size: size)),
               with: .linearGradient(colors, startPoint: .zero, endPoint: CGPoint(x: 0, y: size.height)))
    }

    /// Its shadow on the tray.
    static func shadow(_ g: GraphicsContext, _ rope: RopeCurve) {
        g.stroke(rope.path(0.9, 1.9), with: .color(night.opacity(0.16)), style: style(width + 1.6))
        g.stroke(rope.path(0.6, 1.3), with: .color(night.opacity(0.32)), style: style(width + 0.2))
    }

    /// Round a rope that nothing crosses.
    static func light(_ g: GraphicsContext, _ rope: RopeCurve) {
        g.stroke(rope.path(), with: .color(glow.opacity(0.35)), style: style(width + 4.6))
        g.stroke(rope.path(), with: .color(glow.opacity(0.8)), style: style(width + 2))
    }

    static func rope(_ g: GraphicsContext, _ rope: RopeCurve, ink: RopeInk, free: Bool = false, cap: CGLineCap = .round) {
        let middle = rope.path()
        g.stroke(middle, with: .color(ink.dark(0.55)), style: style(width, cap))
        g.stroke(middle, with: .color(ink.color), style: style(width * 0.88, cap))
        g.stroke(rope.path(width * 0.11, width * 0.2), with: .color(ink.dark(0.6).opacity(0.4)), style: style(width * 0.42, cap))
        g.stroke(rope.path(-width * 0.07, -width * 0.13), with: .color(ink.pale(0.45).opacity(0.5)), style: style(width * 0.36, cap))
        // The strands: a groove between each two, and a shine beside it. They
        // are counted from the rope's start, so a piece drawn again fits.
        var grooves = Path()
        var shines = Path()
        let step: CGFloat = 2.5
        for i in 1..<max(1, rope.at.count) {
            let a = rope.at[i - 1]
            let run: CGFloat = max(rope.along[i] - rope.along[i - 1], 0.001)
            let tx: CGFloat = (rope.at[i].x - a.x) / run
            let ty: CGFloat = (rope.at[i].y - a.y) / run
            let turn: CGFloat = ty * 0.5 - tx * 0.87 < 0 ? -1 : 1
            var next: CGFloat = (rope.along[i - 1] / step).rounded(.up) * step
            while next < rope.along[i] {
                let far: CGFloat = next - rope.along[i - 1]
                let c = CGPoint(x: a.x + tx * far, y: a.y + ty * far)
                func at(_ u: CGFloat, _ v: CGFloat) -> CGPoint {
                    CGPoint(x: c.x + tx * u - ty * v * width, y: c.y + ty * u + tx * v * width)
                }
                grooves.move(to: at(-1.2, -0.45))
                grooves.addCurve(to: at(1.2, 0.45), control1: at(-0.85, -0.05), control2: at(0.85, 0.05))
                shines.move(to: at(0.5 * turn, -0.02 * turn))
                shines.addQuadCurve(to: at(1.55 * turn, 0.3 * turn), control: at(1.2 * turn, 0.12 * turn))
                next += step
            }
        }
        g.stroke(grooves, with: .color(ink.dark(0.72).opacity(0.75)), style: style(0.4, .butt))
        g.stroke(shines, with: .color(Color.white.opacity(free ? 0.85 : 0.5)), style: style(0.55))
    }

    /// The upper rope again where it lies on the lower one, with its shadow there.
    static func crossing(_ g: GraphicsContext, _ top: RopeCurve, over low: RopeCurve, ink: RopeInk, free: Bool) {
        var on = g
        on.clip(to: low.path().strokedPath(style(width, .butt)))
        on.stroke(top.path(0.5, 1), with: .color(night.opacity(0.28)), style: style(width + 1.8, .butt))
        on.stroke(top.path(0.3, 0.6), with: .color(night.opacity(0.35)), style: style(width + 0.6, .butt))
        rope(g, top, ink: ink, free: free, cap: .butt)
    }

    private static func circle(_ c: CGPoint, _ r: CGFloat, _ x: CGFloat = 0, _ y: CGFloat = 0) -> Path {
        Path(ellipseIn: CGRect(x: c.x - r + x, y: c.y - r + y, width: r * 2, height: r * 2))
    }

    private static func ball(_ c: CGPoint, _ r: CGFloat, _ from: Color, _ to: Color) -> GraphicsContext.Shading {
        .radialGradient(Gradient(colors: [from, to]), center: CGPoint(x: c.x - r * 0.35, y: c.y - r * 0.45),
                        startRadius: r * 0.1, endRadius: r * 1.35)
    }

    static func screw(_ g: GraphicsContext, at c: CGPoint, ink: RopeInk) {
        let r: CGFloat = 3.9
        g.fill(circle(c, r + 0.5, 0.5, 1.2), with: .color(night.opacity(0.35)))
        g.fill(circle(c, r, 0, 0.5), with: .color(ink.dark(0.45)))
        g.fill(circle(c, r), with: ball(c, r, ink.pale(0.3), ink.dark(0.12)))
        g.fill(circle(c, r * 0.76), with: ball(c, r * 0.76, RopeInk(0xf4f2fb).color, RopeInk(0x9a93b0).color))
        var slot = Path()
        slot.move(to: CGPoint(x: c.x - 1.7, y: c.y - 0.8))
        slot.addLine(to: CGPoint(x: c.x + 1.7, y: c.y + 0.8))
        slot.move(to: CGPoint(x: c.x + 0.8, y: c.y - 1.7))
        slot.addLine(to: CGPoint(x: c.x - 0.8, y: c.y + 1.7))
        g.stroke(slot, with: .color(RopeInk(0x4a4363).color), style: style(0.95))
    }

    /// The loose end, with a letter so that a colour is never the only sign of
    /// whose it is.
    static func knob(_ g: GraphicsContext, at c: CGPoint, ink: RopeInk, letter: String) {
        let r: CGFloat = 3.2
        g.fill(circle(c, r + 0.4, 0.6, 1.4), with: .color(night.opacity(0.32)))
        g.fill(circle(c, r), with: ball(c, r, ink.pale(0.45), ink.dark(0.2)))
        guard !letter.isEmpty else {
            var shine = Path()
            shine.addArc(center: c, radius: r * 0.66, startAngle: .degrees(200), endAngle: .degrees(270), clockwise: false)
            g.stroke(shine, with: .color(Color.white.opacity(0.9)), style: style(0.7))
            return
        }
        g.fill(circle(c, r * 0.76), with: .color(Color.white))
        g.draw(Text(letter).font(.system(size: 3.7, weight: .black, design: .rounded))
            .foregroundColor(RopeInk(0x1d0c42).color), at: c)
    }
}

/// How the ropes lie on this screen: always a little behind what came in last,
/// so that eight frames a second look like one movement.
private final class RopeMotion {
    private var shown: [[RopePoint]] = []
    private(set) var keep: [Double] = []
    private var before: Date? = nil

    func step(to ropes: [RopeLine], now: Date) -> [[RopePoint]] {
        let time: Double = min(0.1, max(0, before.map { now.timeIntervalSince($0) } ?? 0))
        before = now
        guard shown.count == ropes.count else {
            shown = ropes.map(\.points)
            keep = ropes.map { $0.gone ? 0 : 1 }
            return shown
        }
        let part: Double = 1 - exp(-time * 13)
        for i in ropes.indices {
            if ropes[i].gone {
                keep[i] = max(0, keep[i] - time * 2.2)
            } else {
                keep[i] = 1
            }
            let goal = ropes[i].points
            guard shown[i].count == goal.count else {
                shown[i] = goal
                continue
            }
            for k in goal.indices {
                shown[i][k].x += (goal[k].x - shown[i][k].x) * part
                shown[i][k].y += (goal[k].y - shown[i][k].y) * part
                shown[i][k].z += (goal[k].z - shown[i][k].z) * part
            }
        }
        return shown
    }
}

/// A tray of ropes, to look at.
struct RopeView: View {
    let ropes: [RopeLine]
    let inks: [RopeInk]
    /// Whose rope it is, on its loose end.
    var letters: [String] = []

    static let size = CGSize(width: 100, height: 126)

    @State private var motion = RopeMotion()
    @State private var busyUntil: Date = .distantPast
    @State private var isBusy = false

    var body: some View {
        GeometryReader { geo in
            let side: CGFloat = geo.size.width
            TimelineView(.animation(minimumInterval: 1 / 40, paused: !isBusy)) { time in
                Canvas { context, size in
                    context.scaleBy(x: size.width / RopeView.size.width, y: size.height / RopeView.size.height)
                    draw(context, now: time.date)
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: side * 0.06, style: .continuous))
            .background {
                RoundedRectangle(cornerRadius: side * 0.06, style: .continuous)
                    .fill(RopeInk(0x1a0a3d).color)
                    .offset(y: side * 0.024)
                    .shadow(color: Color.black.opacity(0.35), radius: side * 0.03, y: side * 0.03)
            }
        }
        .aspectRatio(RopeView.size, contentMode: .fit)
        .onChange(of: ropes) { _, _ in busyUntil = Date().addingTimeInterval(0.9) }
        .task(id: busyUntil) {
            guard busyUntil > Date() else { return }
            isBusy = true
            try? await Task.sleep(for: .seconds(max(0, busyUntil.timeIntervalSinceNow)))
            if !Task.isCancelled { isBusy = false }
        }
        .accessibilityElement()
        .accessibilityLabel("\(ropes.filter(\.gone).count) of \(ropes.count) ropes are out of the knot")
    }

    private func draw(_ g: GraphicsContext, now: Date) {
        RopeArt.tray(g, RopeView.size)
        let lie: [[RopePoint]] = motion.step(to: ropes, now: now)
        guard inks.count >= ropes.count else { return }
        let curves: [RopeCurve] = ropes.indices.map { i in
            motion.keep[i] > 0 ? RopeCurve(lie[i], keep: motion.keep[i], fromStart: ropes[i].screws.first ?? true)
                               : RopeCurve(at: [], up: [], along: [])
        }
        let crossings = RopeCrossing.all(curves)
        var crossed: Set<Int> = []
        for place in crossings where place.top != place.low { crossed.formUnion([place.top, place.low]) }

        for curve in curves where !curve.at.isEmpty { RopeArt.shadow(g, curve) }
        for i in curves.indices where !curves[i].at.isEmpty && !crossed.contains(i) { RopeArt.light(g, curves[i]) }
        for i in curves.indices where !curves[i].at.isEmpty {
            RopeArt.rope(g, curves[i], ink: inks[i], free: !crossed.contains(i))
        }
        for place in crossings {
            RopeArt.crossing(g, curves[place.top].piece(place.topAt, 5), over: curves[place.low].piece(place.lowAt, 6),
                             ink: inks[place.top], free: !crossed.contains(place.top))
        }
        for i in ropes.indices { ends(g, i, lie[i], curves[i]) }
    }

    private func ends(_ g: GraphicsContext, _ i: Int, _ points: [RopePoint], _ curve: RopeCurve) {
        guard let first = points.first, let last = points.last, ropes[i].screws.count == 2 else { return }
        let letter: String = letters.indices.contains(i) ? letters[i] : ""
        for (end, point) in [first, last].enumerated() {
            if ropes[i].screws[end] {
                RopeArt.screw(g, at: CGPoint(x: point.x, y: point.y), ink: inks[i])
            } else if let loose = end == 0 ? curve.at.first : curve.at.last {
                RopeArt.knob(g, at: loose, ink: inks[i], letter: letter)
            }
        }
    }
}
