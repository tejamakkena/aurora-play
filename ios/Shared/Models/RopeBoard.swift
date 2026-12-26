import CoreGraphics
import Foundation

// MARK: - Knot Alone: the ropes
//
// Ropes lie across each other on a board of holes. A rope can move only while
// no other lies over it: one end goes to an empty hole, and the rope lands on
// top. The knot is free when no two ropes cross.
//
// The room's knots come from the server (games/native_hub/engines/knot_alone.py,
// the same rules); the levels for one are saved in the app (RopeLevels.swift),
// so they work with no signal.

/// One end of a rope going to a hole.
struct RopeMove: Hashable {
    let rope: Int
    /// 0 or 1.
    let end: Int
    let hole: Int
}

/// How the ropes lie now.
struct RopeKnot: Hashable {
    /// Where the holes are, 0 to 100 across and down.
    var holes: [CGPoint] = []
    /// The two holes each rope runs between.
    var ends: [[Int]] = []
    /// Which ends never move.
    var nailed: [[Bool]] = []
    /// The ropes from the lowest to the highest.
    var order: [Int] = []

    /// The holes never change, so two knots differ by their ropes alone.
    static func == (a: RopeKnot, b: RopeKnot) -> Bool { a.ends == b.ends && a.order == b.order }
    func hash(into hasher: inout Hasher) {
        hasher.combine(ends)
        hasher.combine(order)
    }

    func point(_ rope: Int, _ end: Int) -> CGPoint { holes[ends[rope][end]] }

    private static func side(_ p: CGPoint, _ q: CGPoint, _ r: CGPoint) -> CGFloat {
        (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x)
    }

    func crosses(_ i: Int, _ j: Int) -> Bool {
        let a = point(i, 0)
        let b = point(i, 1)
        let c = point(j, 0)
        let d = point(j, 1)
        guard RopeKnot.side(a, b, c) * RopeKnot.side(a, b, d) < 0 else { return false }
        return RopeKnot.side(c, d, a) * RopeKnot.side(c, d, b) < 0
    }

    /// The ropes lying on this one, the lowest first.
    func over(_ rope: Int) -> [Int] {
        guard let at = order.firstIndex(of: rope) else { return [] }
        return order[(at + 1)...].filter { crosses(rope, $0) }
    }

    /// Nothing crosses it, above or below.
    func isLit(_ rope: Int) -> Bool { !order.contains { $0 != rope && crosses(rope, $0) } }

    var litCount: Int { order.filter { isLit($0) }.count }
    var isFree: Bool { litCount == order.count }

    var empty: [Int] {
        let used = Set(ends.flatMap { $0 })
        return holes.indices.filter { !used.contains($0) }
    }

    /// The rope end in a hole.
    func end(at hole: Int) -> (rope: Int, end: Int)? {
        for rope in ends.indices {
            if let end = ends[rope].firstIndex(of: hole) { return (rope, end) }
        }
        return nil
    }

    func can(_ move: RopeMove) -> Bool {
        ends.indices.contains(move.rope) && !nailed[move.rope][move.end]
            && empty.contains(move.hole) && over(move.rope).isEmpty
    }

    func moved(_ move: RopeMove) -> RopeKnot {
        var next = self
        next.ends[move.rope][move.end] = move.hole
        next.order.removeAll { $0 == move.rope }
        next.order.append(move.rope)
        return next
    }

    // MARK: The way out

    /// The fewest ropes that have to move, whatever the order: every crossing
    /// needs one of its two.
    private var least: Int {
        let count = order.count
        var with = [Int](repeating: 0, count: count)
        for i in 0..<count {
            for j in 0..<i where crosses(i, j) {
                with[i] |= 1 << j
                with[j] |= 1 << i
            }
        }
        guard with.contains(where: { $0 != 0 }) else { return 0 }
        var best = count
        for chosen in 1..<(1 << count) where chosen.nonzeroBitCount < best {
            let covers: Bool = with.indices.allSatisfy { (chosen >> $0) & 1 == 1 || with[$0] & ~chosen == 0 }
            if covers { best = chosen.nonzeroBitCount }
        }
        return best
    }

    /// A shortest way to free it from here, or nil when that takes too long to
    /// find. Empty when it is free already.
    func shortest(limit: Int = 4000) -> [RopeMove]? {
        var looked = 0
        var seen: [RopeKnot: Int] = [:]
        func search(_ knot: RopeKnot, _ left: Int) -> [RopeMove]? {
            let need = knot.least
            if need == 0 { return [] }
            looked += 1
            if need > left || looked > limit { return nil }
            if let before = seen[knot], before >= left { return nil }
            seen[knot] = left
            let empty = knot.empty
            for rope in knot.order where knot.over(rope).isEmpty {
                for end in 0...1 where !knot.nailed[rope][end] {
                    for hole in empty {
                        let move = RopeMove(rope: rope, end: end, hole: hole)
                        if let rest = search(knot.moved(move), left - 1) { return [move] + rest }
                    }
                }
            }
            return nil
        }
        for moves in least...12 {
            seen = [:]
            if let way = search(self, moves) { return way }
            if looked > limit { return nil }
        }
        return nil
    }
}

/// A knot as it is dealt, and one shortest way to free it.
struct RopeBoard {
    let start: RopeKnot
    /// The fewest moves it can be done in.
    let best: Int
    let answer: [RopeMove]

    /// A saved level: "best holes ropes answer", e.g. "1 60,81;... 0-5,1!-4 0b3".
    /// Holes are in tenths; "!" marks a nailed end; an answer is rope, end, hole.
    init?(level text: String) {
        let parts = text.split(separator: " ")
        guard parts.count == 4, let best = Int(parts[0]) else { return nil }
        let holes: [CGPoint] = parts[1].split(separator: ";").compactMap { hole in
            let xy = hole.split(separator: ",").compactMap { Double($0) }
            return xy.count == 2 ? CGPoint(x: xy[0] / 10, y: xy[1] / 10) : nil
        }
        var ends: [[Int]] = []
        var nailed: [[Bool]] = []
        for rope in parts[2].split(separator: ",") {
            let pair = rope.split(separator: "-")
            let at: [Int] = pair.compactMap { Int($0.replacingOccurrences(of: "!", with: "")) }
            guard at.count == 2, at.allSatisfy({ holes.indices.contains($0) }) else { return nil }
            ends.append(at)
            nailed.append(pair.map { $0.hasSuffix("!") })
        }
        let answer: [RopeMove] = parts[3].split(separator: ",").compactMap { move in
            guard let at = move.firstIndex(where: { $0 == "a" || $0 == "b" }),
                  let rope = Int(move[..<at]), let hole = Int(move[move.index(after: at)...]) else { return nil }
            return RopeMove(rope: rope, end: move[at] == "a" ? 0 : 1, hole: hole)
        }
        start = RopeKnot(holes: holes, ends: ends, nailed: nailed, order: Array(ends.indices))
        self.best = best
        self.answer = answer
    }
}

// MARK: - The room's knot

/// A rope in the room's knot, and who moves it now.
struct RopeHeld: Equatable {
    let owner: String
    let name: String
    /// Each person's own number, for their colour.
    let colour: Int

    var initial: String { String(name.prefix(1)).uppercased() }
}

/// One knot as the server sends it: the room's, or one team's in a race.
struct RopeSide: Equatable {
    struct Last: Equatable {
        let rope: Int
        let by: String
        /// Changes with every move.
        let id: Int
    }

    var team = ""
    var wins = 0
    var knot = RopeKnot()
    var held: [RopeHeld] = []
    var lit = 0
    var moves = 0
    var last: Last? = nil

    init() {}

    init(_ value: Any?, holes: [CGPoint]) {
        guard let d = value as? [String: Any] else { return }
        team = d["team"] as? String ?? ""
        wins = d["wins"] as? Int ?? 0
        lit = d["lit"] as? Int ?? 0
        moves = d["moves"] as? Int ?? 0
        var ends: [[Int]] = []
        var nailed: [[Bool]] = []
        for case let rope as [String: Any] in d["ropes"] as? [Any] ?? [] {
            let pair: [Int] = (rope["ends"] as? [Any] ?? []).compactMap { $0 as? Int }
            let fixed: [Bool] = (rope["nailed"] as? [Any] ?? []).compactMap { $0 as? Bool }
            guard pair.count == 2, fixed.count == 2, pair.allSatisfy({ holes.indices.contains($0) }) else { return }
            ends.append(pair)
            nailed.append(fixed)
            held.append(RopeHeld(owner: rope["owner"] as? String ?? "", name: rope["name"] as? String ?? "",
                                 colour: rope["colour"] as? Int ?? 0))
        }
        let order: [Int] = (d["order"] as? [Any] ?? []).compactMap { $0 as? Int }
        guard order.sorted() == Array(ends.indices) else { return }
        knot = RopeKnot(holes: holes, ends: ends, nailed: nailed, order: order)
        if let last = d["last"] as? [String: Any], let rope = last["rope"] as? Int {
            self.last = Last(rope: rope, by: last["by"] as? String ?? "", id: last["id"] as? Int ?? 0)
        }
    }

    static func holes(from value: Any?) -> [CGPoint] {
        (value as? [Any] ?? []).compactMap { hole in
            let xy: [Double] = (hole as? [Any] ?? []).compactMap { ($0 as? Double) ?? ($0 as? Int).map(Double.init) }
            return xy.count == 2 ? CGPoint(x: xy[0], y: xy[1]) : nil
        }
    }
}
