import Foundation

// MARK: - Shared Kolam: the pattern
//
// Dots in a square, threads woven round them, and knots between neighbouring
// dots. The TV game's boards come from the server
// (games/native_hub/engines/shared_kolam.py, which also explains how a board
// is written down); the daily pattern is made here by the same rules, so it
// works with no signal. tests/test_shared_kolam.py keeps the two in step.

/// How the threads pass one knot, as the server writes it.
enum KolamKnot: Character {
    case cross = "X"
    /// Each thread turns back round its own dot.
    case apart = "O"
    /// The threads run straight on from dot to dot.
    case along = "="

    /// Turning a glowing knot swaps two of these; a crossing never moves.
    var turned: KolamKnot {
        switch self {
        case .cross: return .cross
        case .apart: return .along
        case .along: return .apart
        }
    }

    static func list(from text: String) -> [KolamKnot] {
        text.map { KolamKnot(rawValue: $0) ?? .cross }
    }
}

/// A glowing letter: its knot, and the mirror twin on the other side.
struct KolamLetter: Identifiable, Equatable {
    let letter: String
    let at: [Int]
    /// Who can turn it. Empty in the daily pattern: they are all yours.
    var name: String = ""

    var id: String { letter }

    static func list(from value: Any?) -> [KolamLetter] {
        guard let raw = value as? [Any] else { return [] }
        return raw.compactMap { entry -> KolamLetter? in
            guard let d = entry as? [String: Any], let letter = d["letter"] as? String else { return nil }
            let at: [Int] = (d["at"] as? [Any] ?? []).compactMap { $0 as? Int }
            return KolamLetter(letter: letter, at: at, name: d["name"] as? String ?? "")
        }
    }
}

enum KolamPattern {
    /// Every pair of neighbouring dots, in knot order: right, then down.
    static func sides(_ n: Int) -> [(Int, Int)] {
        var out: [(Int, Int)] = []
        for dot in 0..<(n * n) {
            if dot % n < n - 1 { out.append((dot, dot + 1)) }
            if dot < n * (n - 1) { out.append((dot, dot + n)) }
        }
        return out
    }

    /// Knots grouped with their mirror image, left to right.
    static func twins(_ n: Int) -> [[Int]] {
        let pairs = sides(n)
        var groups: [[Int]] = []
        for (i, pair) in pairs.enumerated() {
            let a: Int = pair.0 / n * n + n - 1 - pair.0 % n
            let b: Int = pair.1 / n * n + n - 1 - pair.1 % n
            let twin: Int = pairs.firstIndex { $0.0 == min(a, b) && $0.1 == max(a, b) } ?? i
            if i == twin {
                groups.append([i])
            } else if i < twin {
                groups.append([i, twin])
            }
        }
        return groups
    }

    /// The two arc ends that meet at one side of a dot (0 north, then
    /// clockwise): arriving and leaving. Arc `a` starts at end `2a`.
    private static func ends(_ dot: Int, _ side: Int) -> (arriving: Int, leaving: Int) {
        ((dot * 4 + (side + 3) % 4) * 2 + 1, (dot * 4 + side) * 2)
    }

    private static func tie(_ other: inout [Int], _ pair: (Int, Int), _ knot: KolamKnot) {
        let out: Int = pair.1 == pair.0 + 1 ? 1 : 2
        let a = ends(pair.0, out)
        let b = ends(pair.1, (out + 2) % 4)
        func join(_ x: Int, _ y: Int) {
            other[x] = y
            other[y] = x
        }
        switch knot {
        case .cross:
            join(a.arriving, b.arriving)
            join(a.leaving, b.leaving)
        case .apart:
            join(a.arriving, a.leaving)
            join(b.arriving, b.leaving)
        case .along:
            join(a.arriving, b.leaving)
            join(a.leaving, b.arriving)
        }
    }

    /// Which end each arc end is joined to.
    private static func ties(_ n: Int, _ knots: [KolamKnot]) -> [Int] {
        var other = [Int](repeating: 0, count: n * n * 8)
        for dot in 0..<(n * n) {
            for side in 0..<4 {
                let rim = ends(dot, side)
                other[rim.arriving] = rim.leaving
                other[rim.leaving] = rim.arriving
            }
        }
        for (pair, knot) in zip(sides(n), knots) { tie(&other, pair, knot) }
        return other
    }

    /// The closed threads, each as the arcs it runs through.
    static func trace(_ n: Int, _ knots: [KolamKnot]) -> [[Int]] {
        let other = ties(n, knots)
        var seen = [Bool](repeating: false, count: n * n * 4)
        var threads: [[Int]] = []
        for arc in 0..<(n * n * 4) where !seen[arc] {
            var end: Int = arc * 2
            var thread: [Int] = []
            while !seen[end / 2] {
                seen[end / 2] = true
                thread.append(end / 2)
                end = other[end ^ 1]
            }
            threads.append(thread)
        }
        return threads
    }

    /// The colours of the two threads beside a knot, and which way the first
    /// lies (degrees, 0 is east): what the two halves of a knot show. Two
    /// colours can join; one colour can split.
    static func beside(_ n: Int, _ knot: Int, _ knots: [KolamKnot], _ colours: [Int]) -> KolamBeside {
        let pairs = sides(n)
        guard pairs.indices.contains(knot), knots.indices.contains(knot), colours.count == n * n * 4 else {
            return KolamBeside(first: 0, second: 0, degrees: 0)
        }
        let a: Int = pairs[knot].0 * 4
        let b: Int = pairs[knot].1 * 4
        let out: Int = pairs[knot].1 == pairs[knot].0 + 1 ? 1 : 2
        if knots[knot] == .apart {
            return KolamBeside(first: colours[a + out], second: colours[b + (out + 2) % 4], degrees: out * 90 + 90)
        }
        return KolamBeside(first: colours[a + (out + 3) % 4], second: colours[a + out], degrees: out * 90 - 180)
    }

    static func turn(_ knots: [KolamKnot], _ group: [Int]) -> [KolamKnot] {
        var out = knots
        for i in group { out[i] = out[i].turned }
        return out
    }

    /// How many threads there are for every way the letters can stand: entry
    /// `m` has letter `j` turned when bit `j` of `m` is set.
    static func counts(_ n: Int, _ knots: [KolamKnot], _ groups: [[Int]]) -> [Int] {
        let pairs = sides(n)
        var other = ties(n, knots)
        var state = knots
        var out = [Int](repeating: 0, count: 1 << groups.count)
        for step in 0..<out.count {
            if step > 0 {                                    // turn one letter at a time
                for i in groups[step.trailingZeroBitCount] {
                    state[i] = state[i].turned
                    tie(&other, pairs[i], state[i])
                }
            }
            var seen = [Bool](repeating: false, count: other.count)
            var count: Int = 0
            for start in stride(from: 0, to: other.count, by: 2) where !seen[start] {
                count += 1
                var end: Int = start
                while !seen[end] {
                    seen[end] = true
                    seen[end ^ 1] = true
                    end = other[end ^ 1]
                }
            }
            out[step ^ (step >> 1)] = count
        }
        return out
    }

    /// A colour number for each arc. A thread keeps the colour most of it
    /// had, so a turn looks like threads joining or splitting.
    static func paint(_ threads: [[Int]], before: [Int] = []) -> [Int] {
        let order: [[Int]] = threads.sorted { ($0.count, $1[0]) > ($1.count, $0[0]) }
        var colourOf = [Int](repeating: -1, count: order.count)
        var used: Set<Int> = []
        if !before.isEmpty {
            for (i, thread) in order.enumerated() {
                var tally: [Int: Int] = [:]
                for arc in thread { tally[before[arc], default: 0] += 1 }
                let most: Int = tally.values.max() ?? 0
                let had: Int = tally.filter { $0.value == most }.keys.min() ?? 0
                if used.insert(had).inserted { colourOf[i] = had }
            }
        }
        for i in order.indices where colourOf[i] < 0 {
            var colour: Int = 0
            while used.contains(colour) { colour += 1 }
            used.insert(colour)
            colourOf[i] = colour
        }
        var colours = [Int](repeating: 0, count: threads.reduce(0) { $0 + $1.count })
        for (i, thread) in order.enumerated() {
            for arc in thread { colours[arc] = colourOf[i] }
        }
        return colours
    }
}

/// What a knot's two halves show.
struct KolamBeside: Equatable {
    let first: Int
    let second: Int
    let degrees: Int

    var twoColours: Bool { first != second }
}

/// What one tap did to the number of threads. The server says it in the same
/// words.
enum KolamChange: String {
    case joined, split, same

    init(from before: Int, to after: Int) {
        self = after < before ? .joined : after > before ? .split : .same
    }

    /// "It joined! 2 threads left."
    func said(threads: Int) -> String {
        let many: String = threads == 1 ? "1 thread" : "\(threads) threads"
        switch self {
        case .joined: return threads == 1 ? "It joined! One thread." : "It joined! \(many) left."
        case .split:  return "That split one: \(many) now."
        case .same:   return "Still \(many)."
        }
    }
}

/// The last tap in a room, as the server sends it: who, which letter, and
/// what it did.
struct KolamTold: Equatable {
    let by: String
    let letter: String
    /// Nil from a server that doesn't say yet.
    let did: KolamChange?

    init?(_ value: Any?) {
        guard let d = value as? [String: Any], let by = d["by"] as? String,
              let letter = d["letter"] as? String else { return nil }
        self.by = by
        self.letter = letter
        did = (d["did"] as? String).flatMap { KolamChange(rawValue: $0) }
    }

    /// "Asha tapped C. It joined! 2 threads left."
    func said(threads: Int) -> String {
        "\(by) tapped \(letter)." + (did.map { " " + $0.said(threads: threads) } ?? "")
    }
}

/// How big a board is and how hard.
struct KolamStep: Equatable {
    let n: Int
    let letters: Int
    /// Turns in the shortest answer.
    let par: Int
    /// First turns that join threads and still lead away from the answer.
    let traps: Int
}

/// A tangled board and one shortest way to join it.
struct KolamPuzzle: Equatable {
    let n: Int
    let knots: [KolamKnot]
    let groups: [[Int]]
    let answer: [Int]

    static let names: [String] = ["A", "B", "C", "D", "E", "F", "G", "H"]

    var letters: [KolamLetter] {
        groups.enumerated().map { KolamLetter(letter: KolamPuzzle.names[$0.offset], at: $0.element) }
    }

    /// The fewest letters that join everything, from however it stands now.
    /// Empty when it is one thread already.
    func shortest(from now: [KolamKnot]) -> [Int] {
        let counts = KolamPattern.counts(n, now, groups)
        let right: [Int] = counts.indices.filter { counts[$0] == 1 }
        let best: Int = right.min { a, b in
            (a.nonzeroBitCount, a) < (b.nonzeroBitCount, b)
        } ?? 0
        return groups.indices.filter { (best >> $0) & 1 == 1 }
    }

    /// A saved level: "dots knots groups", as tools/make_kolam_levels.py
    /// writes it, e.g. "2 =OOX 0/1,2".
    init?(level text: String) {
        let parts = text.split(separator: " ")
        guard parts.count == 3, let n = Int(parts[0]) else { return nil }
        let knots = KolamKnot.list(from: String(parts[1]))
        let groups: [[Int]] = parts[2].split(separator: "/").map { group in
            group.split(separator: ",").compactMap { Int($0) }
        }
        guard knots.count == KolamPattern.sides(n).count, !groups.isEmpty else { return nil }
        let start = KolamPuzzle(n: n, knots: knots, groups: groups, answer: [])
        self.init(n: n, knots: knots, groups: groups, answer: start.shortest(from: knots))
    }

    /// Spelled out, because the init above takes the free one away.
    init(n: Int, knots: [KolamKnot], groups: [[Int]], answer: [Int]) {
        self.n = n
        self.knots = knots
        self.groups = groups
        self.answer = answer
    }

    static func make<R: RandomNumberGenerator>(_ step: KolamStep, using rng: inout R) -> KolamPuzzle {
        let n = step.n
        let all = KolamPattern.twins(n)
        // Our own picking, not shuffled(): the daily pattern has to come out
        // the same on every phone, whatever its iOS version.
        func pick(_ count: Int) -> Int { Int(rng.next() % UInt64(count)) }
        while true {
            var left: [Int] = Array(all.indices)
            var chosen: [Int] = []
            for _ in 0..<step.letters { chosen.append(left.remove(at: pick(left.count))) }
            let glow: [[Int]] = chosen.sorted().map { all[$0] }

            var knots = [KolamKnot](repeating: .cross, count: KolamPattern.sides(n).count)
            for group in glow {
                let knot: KolamKnot = pick(2) == 0 ? .apart : .along
                for i in group { knots[i] = knot }
            }
            let counts = KolamPattern.counts(n, knots, glow)
            let right: [Int] = counts.indices.filter { counts[$0] == 1 }
            guard !right.isEmpty else { continue }
            let away: [Int] = counts.indices.map { m in
                right.map { ($0 ^ m).nonzeroBitCount }.min() ?? 0
            }
            let starts: [Int] = counts.indices.filter { m in
                guard away[m] == step.par else { return false }
                let traps: Int = (0..<step.letters).filter { j in
                    counts[m ^ (1 << j)] < counts[m] && away[m ^ (1 << j)] > away[m]
                }.count
                return traps >= step.traps
            }
            guard !starts.isEmpty else { continue }
            let start: Int = starts[pick(starts.count)]
            let best: [Int] = right.filter { ($0 ^ start).nonzeroBitCount == step.par }
            let goal: Int = best[pick(best.count)]
            for (j, group) in glow.enumerated() where (start >> j) & 1 == 1 {
                knots = KolamPattern.turn(knots, group)
            }
            return KolamPuzzle(n: n, knots: knots, groups: glow,
                               answer: (0..<step.letters).filter { ((start ^ goal) >> $0) & 1 == 1 })
        }
    }
}
