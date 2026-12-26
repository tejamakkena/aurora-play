import SwiftUI

// MARK: - Drawing ropes that look solid
//
// Braided ropes lit from the top left, each with a shadow on whatever it lies
// across, and glossy pegs in their holes. It is drawn, not modelled, so a phone,
// an old Apple TV and a browser all show the same picture and none of them gets
// warm. The browser draws the same shapes (static/play/js/games/ropes.js), with
// the same numbers. Everything is in hundredths of the board.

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

    static let gold = RopeInk(0xffd84d)

    /// Everybody's colour, in the order people first hold a rope, with its name.
    static let people: [(name: String, ink: RopeInk)] = [
        ("red", RopeInk(0xf2453d)), ("blue", RopeInk(0x2f8df5)), ("yellow", RopeInk(0xffc21a)),
        ("green", RopeInk(0x33c052)), ("pink", RopeInk(0xff6fb5)), ("orange", RopeInk(0xff8420)),
        ("white", RopeInk(0xf3efe6)), ("teal", RopeInk(0x22c7c9)),
    ]
    /// Nine ropes for one person: the same, and one more.
    static let solo: [(name: String, ink: RopeInk)] = people + [(name: "purple", ink: RopeInk(0xc04dff))]

    /// A person's second rope is paler, so that their own don't run together.
    static func room(_ held: [RopeHeld]) -> [RopeInk] {
        var before: [String: Int] = [:]
        return held.map { rope in
            let ink = people[rope.colour % people.count].ink
            let count = before[rope.owner, default: 0]
            before[rope.owner] = count + 1
            return count % 2 == 1 ? ink.mixed(RopeInk(0xffffff), 0.42) : ink
        }
    }
}

enum RopeArt {
    static let width: CGFloat = 5
    static let peg: CGFloat = 4.2
    private static let night = Color(red: 11 / 255, green: 2 / 255, blue: 32 / 255)
    private static let glow = Color(red: 1, green: 226 / 255, blue: 122 / 255)

    private static func style(_ width: CGFloat, cap: CGLineCap = .round) -> StrokeStyle {
        StrokeStyle(lineWidth: width, lineCap: cap, lineJoin: .round)
    }

    /// Points along a rope: straight, with a little slack and any wobble.
    private static func along(_ a: CGPoint, _ b: CGPoint, bend: CGFloat) -> [CGPoint] {
        let dx: CGFloat = b.x - a.x
        let dy: CGFloat = b.y - a.y
        let length: CGFloat = max(hypot(dx, dy), 0.01)
        let steps: Int = max(6, Int((length / 2.2).rounded()))
        let slack: CGFloat = 0.55 * min(1, length / 40)
        return (0...steps).map { i in
            let t: CGFloat = CGFloat(i) / CGFloat(steps)
            let off: CGFloat = sin(.pi * t) * bend + sin(2 * .pi * t) * slack
            return CGPoint(x: a.x + dx * t - dy / length * off, y: a.y + dy * t + dx / length * off)
        }
    }

    private static func line(_ points: [CGPoint], _ x: CGFloat = 0, _ y: CGFloat = 0) -> Path {
        var path = Path()
        path.addLines(points.map { CGPoint(x: $0.x + x, y: $0.y + y) })
        return path
    }

    /// `free` glows; `lift` is how far it is held off the board.
    static func rope(_ g: GraphicsContext, from a: CGPoint, to b: CGPoint, ink: RopeInk,
                     bend: CGFloat = 0, lift: CGFloat = 0, free: Bool = false) {
        let points = along(a, b, bend: bend)
        // What it lies on is in its shadow.
        g.stroke(line(points, 0.7 + lift * 0.5, 1.5 + lift), with: .color(night.opacity(0.16)), style: style(width + 1.8))
        g.stroke(line(points, 0.5 + lift * 0.4, 1.1 + lift * 0.8), with: .color(night.opacity(0.34)), style: style(width + 0.4))
        let middle = line(points)
        if free {
            g.stroke(middle, with: .color(glow.opacity(0.28)), style: style(width + 5))
            g.stroke(middle, with: .color(glow.opacity(0.6)), style: style(width + 2.4))
        }
        g.stroke(middle, with: .color(ink.dark(0.55)), style: style(width))
        g.stroke(middle, with: .color(ink.color), style: style(width * 0.88))

        // Which side is lit.
        let length: CGFloat = max(hypot(b.x - a.x, b.y - a.y), 0.01)
        var nx: CGFloat = -(b.y - a.y) / length
        var ny: CGFloat = (b.x - a.x) / length
        if nx * -0.5 + ny * -0.87 < 0 {
            nx = -nx
            ny = -ny
        }
        g.stroke(line(points, -nx * width * 0.26, -ny * width * 0.26),
                 with: .color(ink.dark(0.6).opacity(0.42)), style: style(width * 0.36))
        g.stroke(line(points, nx * width * 0.14, ny * width * 0.14),
                 with: .color(ink.pale(0.45).opacity(0.5)), style: style(width * 0.36))

        // The strands: a groove between each two, and a shine beside it.
        var grooves = Path()
        var shines = Path()
        var total: CGFloat = 0
        var next: CGFloat = 1.1
        for (p, q) in zip(points, points.dropFirst()) {
            let run: CGFloat = max(hypot(q.x - p.x, q.y - p.y), 0.001)
            let tx: CGFloat = (q.x - p.x) / run
            let ty: CGFloat = (q.y - p.y) / run
            let turn: CGFloat = -ty * nx + tx * ny < 0 ? -1 : 1
            let sx: CGFloat = -ty * turn
            let sy: CGFloat = tx * turn
            while next <= total + run {
                let cx: CGFloat = p.x + tx * (next - total)
                let cy: CGFloat = p.y + ty * (next - total)
                func at(_ u: CGFloat, _ v: CGFloat) -> CGPoint {
                    CGPoint(x: cx + tx * u + sx * v * width, y: cy + ty * u + sy * v * width)
                }
                grooves.move(to: at(-1.35, -0.45))
                grooves.addCurve(to: at(1.35, 0.45), control1: at(-0.95, -0.05), control2: at(0.95, 0.05))
                shines.move(to: at(0.55, -0.02))
                shines.addQuadCurve(to: at(1.75, 0.32), control: at(1.35, 0.12))
                next += 2.05
            }
            total += run
        }
        g.stroke(grooves, with: .color(ink.dark(0.72).opacity(0.75)), style: style(0.42, cap: .butt))
        g.stroke(shines, with: .color(Color.white.opacity(free ? 0.85 : 0.55)), style: style(0.62))
    }

    private static func circle(_ c: CGPoint, _ r: CGFloat, _ y: CGFloat = 0) -> Path {
        Path(ellipseIn: CGRect(x: c.x - r, y: c.y - r + y, width: r * 2, height: r * 2))
    }

    private static func ball(_ c: CGPoint, _ r: CGFloat, _ from: Color, _ to: Color, y: CGFloat = 0) -> GraphicsContext.Shading {
        .radialGradient(Gradient(colors: [from, to]),
                        center: CGPoint(x: c.x - r * 0.35, y: c.y + y - r * 0.45), startRadius: r * 0.1, endRadius: r * 1.4)
    }

    /// `hot`: 1 is a place to go, 2 the one under the finger.
    static func hole(_ g: GraphicsContext, at c: CGPoint, hot: Int = 0) {
        g.fill(circle(c, peg * 0.86, 0.45), with: .color(Color.white.opacity(0.16)))
        g.fill(circle(c, peg * 0.82),
               with: .linearGradient(Gradient(colors: [RopeInk(0x12042e).color, RopeInk(0x3a1f73).color]),
                                     startPoint: CGPoint(x: c.x, y: c.y - peg), endPoint: CGPoint(x: c.x, y: c.y + peg)))
        if hot > 0 {
            g.stroke(circle(c, peg * (hot > 1 ? 1.12 : 0.98)), with: .color(RopeInk.gold.color), lineWidth: hot > 1 ? 1.5 : 0.7)
        }
    }

    static func peg(_ g: GraphicsContext, at c: CGPoint, ink: RopeInk, nailed: Bool = false,
                    lift: CGFloat = 0, ring: Color? = nil, letter: String = "") {
        let r: CGFloat = peg * (1 + lift * 0.06)
        let under = CGPoint(x: c.x + 0.5 + lift * 0.5, y: c.y + 1.3 + lift)
        g.fill(circle(under, r + 0.5), with: .color(night.opacity(0.3)))
        if nailed {                                            // a steel plate and screw
            g.fill(circle(c, r), with: ball(c, r, RopeInk(0xf4f2fb).color, RopeInk(0x77708f).color))
            g.fill(circle(c, r * 0.72), with: ball(c, r * 0.72, RopeInk(0xaaa4bf).color, RopeInk(0xdcd8ea).color, y: 0.6))
            var slot = Path()
            slot.move(to: CGPoint(x: c.x - 1.6, y: c.y - 0.7))
            slot.addLine(to: CGPoint(x: c.x + 1.6, y: c.y + 0.7))
            slot.move(to: CGPoint(x: c.x + 0.7, y: c.y - 1.6))
            slot.addLine(to: CGPoint(x: c.x - 0.7, y: c.y + 1.6))
            g.stroke(slot, with: .color(RopeInk(0x4a4363).color), style: style(0.95))
            g.stroke(circle(c, r * 0.86), with: .color(ink.color), lineWidth: 0.9)
            return
        }
        if let ring { g.stroke(circle(c, r + 0.9), with: .color(ring), lineWidth: 0.85) }
        g.fill(circle(c, r, 0.75), with: .color(ink.dark(0.55)))         // its side
        g.fill(circle(c, r), with: ball(c, r, ink.pale(0.35), ink.dark(0.16)))
        g.fill(circle(c, r * 0.62, 0.1), with: ball(c, r * 0.62, ink.dark(0.12), ink.dark(0.32), y: 0.9))
        g.fill(circle(c, r * 0.55, 0.25), with: ball(c, r * 0.55, ink.pale(0.25), ink.color))
        var shine = Path()
        shine.addArc(center: c, radius: r * 0.8, startAngle: .degrees(194), endAngle: .degrees(274), clockwise: false)
        g.stroke(shine, with: .color(Color.white.opacity(0.9)), style: style(0.75))
        if !letter.isEmpty {
            g.draw(Text(letter).font(.system(size: r * 1.05, weight: .black, design: .rounded))
                .foregroundColor(RopeInk(0x1d0c42).color), at: CGPoint(x: c.x, y: c.y + 0.1))
        }
    }

    static func tray(_ g: GraphicsContext, free: Bool) {
        let all = Path(CGRect(x: 0, y: 0, width: 100, height: 100))
        g.fill(all, with: .linearGradient(Gradient(colors: [RopeInk(0x7a4fd0).color, RopeInk(0x5a34a8).color]),
                                          startPoint: .zero, endPoint: CGPoint(x: 0, y: 100)))
        let light: Color = free ? glow.opacity(0.55) : Color.white.opacity(0.24)
        let shade: Color = RopeInk(0x140432).color.opacity(0.28)
        g.fill(all, with: .radialGradient(Gradient(colors: [light, light.opacity(0.1), shade]),
                                          center: CGPoint(x: 34, y: 24), startRadius: 4, endRadius: 92))
    }
}

// MARK: - The board

/// A knot, and the fingers on it. Without `onMove` it is only a picture.
struct RopeView: View {
    let knot: RopeKnot
    let inks: [RopeInk]
    /// Whose rope it is, on its pegs; empty for your own.
    var letters: [String] = []
    /// The ropes that can be moved from here.
    var mine: Set<Int> = []
    /// A hint: this end, to this hole.
    var hint: RopeMove? = nil
    /// For VoiceOver: "the red rope", "Ben's rope".
    var names: [String] = []
    var onMove: ((RopeMove) -> Void)? = nil
    /// A finger picked an end up.
    var onLift: (() -> Void)? = nil
    /// An end that can't move was touched. The rope on top has been shaken.
    var onStuck: ((_ rope: Int, _ end: Int) -> Void)? = nil

    private struct Drag: Equatable {
        let rope: Int
        let end: Int
        let hole: Int
        let from: CGPoint
        var at: CGPoint
        var moved = false
    }
    private struct Glide {
        let from: CGPoint
        let since: Date
    }

    @State private var drag: Drag? = nil
    @State private var picked: RopeMove? = nil
    @State private var target: Int? = nil
    /// Where ends were before they last moved, by rope * 2 + end.
    @State private var glides: [Int: Glide] = [:]
    @State private var shaken: [Int: (since: Date, size: CGFloat)] = [:]
    @State private var busyUntil: Date = .distantPast
    @State private var isBusy = false

    private static let glideTime: TimeInterval = 0.24
    private static let shakeTime: TimeInterval = 0.52

    var body: some View {
        GeometryReader { geo in
            let side: CGFloat = min(geo.size.width, geo.size.height)
            board(side: side)
                .frame(width: side, height: side)
                .clipShape(RoundedRectangle(cornerRadius: side * 0.065, style: .continuous))
                .background {
                    RoundedRectangle(cornerRadius: side * 0.065, style: .continuous)
                        .fill(RopeInk(0x1a0a3d).color)
                        .offset(y: side * 0.024)
                        .shadow(color: Color.black.opacity(0.35), radius: side * 0.03, y: side * 0.03)
                }
                .frame(width: geo.size.width, height: geo.size.height)
        }
        .aspectRatio(1, contentMode: .fit)
        .onChange(of: knot) { old, new in settle(old, new) }
        .task(id: busyUntil) {
            guard busyUntil > Date() else { return }
            isBusy = true
            try? await Task.sleep(for: .seconds(max(0, busyUntil.timeIntervalSinceNow) + 0.05))
            if !Task.isCancelled { isBusy = false }
        }
        .accessibilityElement(children: .contain)
        .accessibilityLabel("\(knot.litCount) of \(knot.order.count) ropes are clear of the others")
    }

    @ViewBuilder
    private func board(side: CGFloat) -> some View {
        let picture = TimelineView(.animation(paused: !isBusy)) { time in
            Canvas { context, size in
                context.scaleBy(x: size.width / 100, y: size.height / 100)
                draw(context, now: time.date)
            }
        }
        #if os(iOS)
        picture
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0)
                .updating($isDown) { _, down, _ in down = true }
                .onChanged { touch($0, side: side) }
                .onEnded { _ in release() }, including: onMove == nil ? .none : .all)
            // A touch the system takes away (a call, a swipe home) never ends.
            .onChange(of: isDown) { _, down in
                if !down && touched != nil {
                    drag = nil
                    target = nil
                    touched = nil
                }
            }
            .overlay { if onMove != nil { spoken(side: side) } }
        #else
        picture
        #endif
    }

    // MARK: Drawing

    private func place(_ rope: Int, _ end: Int, now: Date) -> CGPoint {
        if let drag, drag.moved, drag.rope == rope, drag.end == end { return drag.at }
        let home = knot.point(rope, end)
        guard let glide = glides[rope * 2 + end] else { return home }
        let t = CGFloat(now.timeIntervalSince(glide.since) / RopeView.glideTime)
        guard t < 1 else { return home }
        let eased: CGFloat = 1 - pow(1 - max(0, t), 3)
        return CGPoint(x: glide.from.x + (home.x - glide.from.x) * eased, y: glide.from.y + (home.y - glide.from.y) * eased)
    }

    private func bend(_ rope: Int, now: Date) -> CGFloat {
        guard let shake = shaken[rope] else { return 0 }
        let t = CGFloat(now.timeIntervalSince(shake.since) / RopeView.shakeTime)
        guard t >= 0, t < 1 else { return 0 }
        return shake.size * sin(t * 20) * (1 - t) * (1 - t)
    }

    private func draw(_ g: GraphicsContext, now: Date) {
        guard inks.count >= knot.ends.count else { return }
        let held: Drag? = drag?.moved == true ? drag : nil
        RopeArt.tray(g, free: !knot.order.isEmpty && knot.isFree)
        var empty = Set(knot.empty)
        if let held { empty.insert(held.hole) }
        for hole in empty {
            var hot = 0
            if held != nil || picked != nil { hot = hole == target ? 2 : 1 }
            if hint?.hole == hole { hot = 2 }
            RopeArt.hole(g, at: knot.holes[hole], hot: hot)
        }
        var order = knot.order
        if let held {
            order.removeAll { $0 == held.rope }
            order.append(held.rope)
        }
        for rope in order {
            let up: Bool = held?.rope == rope
            RopeArt.rope(g, from: place(rope, 0, now: now), to: place(rope, 1, now: now), ink: inks[rope],
                         bend: bend(rope, now: now), lift: up ? 1.6 : 0, free: !up && knot.isLit(rope))
        }
        for rope in order {
            let open: Bool = onMove != nil && mine.contains(rope) && knot.over(rope).isEmpty
            for end in 0...1 {
                let up: Bool = held?.rope == rope && held?.end == end
                let chosen: Bool = (picked?.rope == rope && picked?.end == end) || (hint?.rope == rope && hint?.end == end)
                let nailed: Bool = knot.nailed[rope][end]
                RopeArt.peg(g, at: place(rope, end, now: now), ink: inks[rope], nailed: nailed,
                            lift: up ? 2 : (chosen ? 1 : 0),
                            ring: up || chosen ? RopeInk.gold.color : (open ? Color.white : nil),
                            letter: !nailed && letters.indices.contains(rope) ? letters[rope] : "")
            }
        }
    }

    // MARK: Movement

    private func shake(_ rope: Int, _ size: CGFloat) {
        guard !RumpusMotion.reduce else { return }
        shaken[rope] = (Date(), size)
        busyUntil = Date().addingTimeInterval(RopeView.shakeTime)
    }

    /// A rope moved, here or on another phone: its end slides over and the
    /// rope settles.
    private func settle(_ old: RopeKnot, _ new: RopeKnot) {
        if let picked, !new.over(picked.rope).isEmpty { self.picked = nil }
        guard !RumpusMotion.reduce, old.holes == new.holes, old.ends.count == new.ends.count else {
            glides = [:]
            dropped = nil
            return
        }
        var changed: [Int] = []
        for rope in new.ends.indices {
            for end in 0...1 where old.ends[rope][end] != new.ends[rope][end] {
                let key = rope * 2 + end
                if let dropped, dropped.key == key {
                    glides[key] = Glide(from: dropped.at, since: Date())
                } else {
                    glides[key] = Glide(from: old.point(rope, end), since: Date())
                }
                changed.append(rope)
            }
        }
        dropped = nil
        for rope in Set(changed) { shake(rope, 2) }
    }

    /// Where a finger let go, so that the rope slides from there.
    @State private var dropped: (key: Int, at: CGPoint)? = nil

    #if os(iOS)
    private func near(_ p: CGPoint, reach: CGFloat, in holes: [Int]) -> Int? {
        let far: [(hole: Int, away: CGFloat)] = holes.map { ($0, hypot(knot.holes[$0].x - p.x, knot.holes[$0].y - p.y)) }
        guard let best = far.min(by: { $0.away < $1.away }), best.away < reach else { return nil }
        return best.hole
    }

    private func touch(_ value: DragGesture.Value, side: CGFloat) {
        guard side > 0 else { return }
        let finger = CGPoint(x: value.location.x / side * 100, y: value.location.y / side * 100)
        if drag == nil {
            guard touched == nil else { return }
            let start = CGPoint(x: value.startLocation.x / side * 100, y: value.startLocation.y / side * 100)
            touched = near(start, reach: 9, in: Array(knot.holes.indices)) ?? -1
            guard let hole = touched, hole >= 0, let end = knot.end(at: hole) else { return }
            if isStuck(end.rope, end.end) {
                picked = nil
                if let top = knot.over(end.rope).last, mine.contains(end.rope) { shake(top, 2.4) }
                onStuck?(end.rope, end.end)
                touched = -1
            } else {
                drag = Drag(rope: end.rope, end: end.end, hole: hole, from: start, at: knot.holes[hole])
            }
        }
        guard var now = drag else { return }
        if hypot(finger.x - now.from.x, finger.y - now.from.y) > 2.5, !now.moved {
            now.moved = true
            picked = nil
            onLift?()
        }
        // It hangs a little above the finger, so that it can be seen.
        if now.moved {
            now.at = CGPoint(x: finger.x, y: finger.y - 5)
            target = near(CGPoint(x: finger.x, y: finger.y - 2.5), reach: 13, in: knot.empty)
        }
        drag = now
    }

    @GestureState private var isDown = false
    /// The hole under the finger when it came down; -1 for none.
    @State private var touched: Int? = nil

    private func release() {
        let was = drag
        let to = target
        let at = touched
        drag = nil
        target = nil
        touched = nil
        guard let was, was.moved else {
            if let at, at >= 0 { tap(at) }
            return
        }
        // Somebody may have landed on it, or taken the hole, meanwhile.
        if let to {
            let move = RopeMove(rope: was.rope, end: was.end, hole: to)
            if knot.can(move) {
                dropped = (was.rope * 2 + was.end, was.at)
                onMove?(move)
                return
            }
            onStuck?(was.rope, was.end)
        }
    }

    private func isStuck(_ rope: Int, _ end: Int) -> Bool {
        !mine.contains(rope) || knot.nailed[rope][end] || !knot.over(rope).isEmpty
    }

    /// Tap an end, then a hole: the same without dragging.
    private func tap(_ hole: Int) {
        if let end = knot.end(at: hole) {
            guard !isStuck(end.rope, end.end) else {
                onStuck?(end.rope, end.end)
                return
            }
            let same: Bool = picked?.rope == end.rope && picked?.end == end.end
            picked = same ? nil : RopeMove(rope: end.rope, end: end.end, hole: hole)
        } else if let chosen = picked {
            picked = nil
            let move = RopeMove(rope: chosen.rope, end: chosen.end, hole: hole)
            if knot.can(move) { onMove?(move) }
        }
    }

    /// Each end and hole as a button, for VoiceOver.
    private func spoken(side: CGFloat) -> some View {
        ZStack {
            ForEach(knot.holes.indices, id: \.self) { hole in
                Color.clear
                    .frame(width: side * 0.1, height: side * 0.1)
                    .accessibilityElement()
                    .accessibilityLabel(words(for: hole))
                    .accessibilityAddTraits(.isButton)
                    .accessibilityAction { tap(hole) }
                    .position(x: knot.holes[hole].x * side / 100, y: knot.holes[hole].y * side / 100)
            }
        }
        .allowsHitTesting(false)
    }

    private func words(for hole: Int) -> String {
        guard let end = knot.end(at: hole) else { return picked == nil ? "Empty hole" : "Empty hole, move here" }
        let name: String = names.indices.contains(end.rope) ? names[end.rope] : "Rope \(end.rope + 1)"
        if picked?.rope == end.rope && picked?.end == end.end { return name + ", picked up" }
        if knot.nailed[end.rope][end.end] { return name + ", nailed down" }
        return knot.over(end.rope).isEmpty ? name : name + ", under another rope"
    }
    #endif
}
