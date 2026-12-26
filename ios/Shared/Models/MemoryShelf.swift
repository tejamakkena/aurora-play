import Foundation

// MARK: - Altered Memory: the shelf
//
// What stands on the shelf, how a copy of it is altered, and the questions
// about it. The TV game is made on the server
// (games/native_hub/engines/altered_memory.py); one-phone play and the daily
// shelf are made here by the same rules, so both work with no signal. The two
// lists are kept the same by tests/test_altered_memory.py, and the drawings
// come from tools/build_memory_art.py.

/// One spot on the shelf: so many of one thing, in one colour.
struct MemoryItem: Equatable {
    var thing: String
    var colour: String
    var count: Int

    /// "3 red kites", for VoiceOver.
    var spoken: String {
        let plural: String = MemoryShelf.plural(thing).lowercased()
        return "\(count) \(colour) \(count == 1 ? thing : plural)"
    }

    /// Reads the server's `[{thing, colour, count}, ...]`.
    static func list(from value: Any?) -> [MemoryItem] {
        guard let raw = value as? [Any] else { return [] }
        return raw.compactMap { entry -> MemoryItem? in
            guard let d = entry as? [String: Any],
                  let thing = d["thing"] as? String,
                  let colour = d["colour"] as? String
            else { return nil }
            return MemoryItem(thing: thing, colour: colour, count: d["count"] as? Int ?? 1)
        }
    }
}

/// One detail that was altered. A swap touches two spots, the rest one.
struct MemoryChange: Equatable {
    enum Kind: CaseIterable { case thing, colour, count, place }
    let kind: Kind
    let slots: [Int]
}

/// One answer to a question, with what to draw beside it.
struct MemoryOption: Identifiable, Equatable {
    let id: String
    let label: String
    var thing: String? = nil
    var colour: String? = nil

    static func list(from value: Any?) -> [MemoryOption] {
        guard let raw = value as? [Any] else { return [] }
        return raw.compactMap { entry -> MemoryOption? in
            guard let d = entry as? [String: Any], let id = d["id"] as? String else { return nil }
            return MemoryOption(id: id, label: d["label"] as? String ?? id,
                                thing: d["thing"] as? String, colour: d["colour"] as? String)
        }
    }
}

struct MemoryQuestion: Equatable {
    let text: String
    /// Drawn beside the question when it is about one thing.
    var thing: String? = nil
    let options: [MemoryOption]
}

enum MemoryShelf {
    static let things: [(String, String)] = [
        ("ball", "Balls"), ("kite", "Kites"), ("umbrella", "Umbrellas"), ("hat", "Hats"),
        ("cup", "Cups"), ("cake", "Cakes"), ("fish", "Fish"), ("drum", "Drums"),
        ("sock", "Socks"), ("key", "Keys"), ("book", "Books"), ("lamp", "Lamps"),
        ("car", "Cars"), ("mango", "Mangoes"), ("bell", "Bells"), ("leaf", "Leaves"),
    ]
    static let colours = ["red", "yellow", "blue", "green", "pink", "white"]
    static let maxCount: Int = 4
    static let questionCount: Int = 4

    static func plural(_ thing: String) -> String {
        things.first { $0.0 == thing }?.1 ?? thing
    }

    // MARK: Making and altering a shelf

    static func make<R: RandomNumberGenerator>(size: Int, using rng: inout R) -> [MemoryItem] {
        shuffled(things.map { $0.0 }, using: &rng).prefix(size).map { thing in
            MemoryItem(thing: thing,
                       colour: pick(colours, using: &rng),
                       count: 1 + roll(maxCount, using: &rng))
        }
    }

    /// A copy with this many details altered, each on its own things and each
    /// of a different kind.
    static func alter<R: RandomNumberGenerator>(_ shelf: [MemoryItem], changes wanted: Int,
                                                swaps: Bool = true,
                                                using rng: inout R) -> ([MemoryItem], [MemoryChange]) {
        var copy: [MemoryItem] = shelf
        var free: [Int] = shuffled(Array(shelf.indices), using: &rng)
        var changes: [MemoryChange] = []
        let kinds: [MemoryChange.Kind] = MemoryChange.Kind.allCases.filter { swaps || $0 != .place }
        for kind in shuffled(kinds, using: &rng).prefix(wanted) {
            guard let slot = free.popLast() else { break }
            var slots: [Int] = [slot]
            switch kind {
            case .thing:
                let taken = Set(shelf.map { $0.thing } + copy.map { $0.thing })
                copy[slot].thing = pick(things.map { $0.0 }.filter { !taken.contains($0) }, using: &rng)
            case .colour:
                let now: String = copy[slot].colour
                copy[slot].colour = pick(colours.filter { $0 != now }, using: &rng)
            case .count:
                let now: Int = copy[slot].count
                copy[slot].count = pick(Array(1...maxCount).filter { $0 != now }, using: &rng)
            case .place:
                guard let other = free.popLast() else { continue }
                slots.append(other)
                copy.swapAt(slot, other)
            }
            changes.append(MemoryChange(kind: kind, slots: slots))
        }
        return (copy, changes)
    }

    /// What was altered, in words.
    static func describe(_ change: MemoryChange, shelf: [MemoryItem], copy: [MemoryItem]) -> String {
        guard let slot = change.slots.first else { return "" }
        let real: MemoryItem = shelf[slot]
        let odd: MemoryItem = copy[slot]
        let name: String = plural(real.thing)
        switch change.kind {
        case .colour: return "\(name): \(real.colour) became \(odd.colour)"
        case .count:  return "\(name): \(real.count) became \(odd.count)"
        case .thing:  return "\(name) became \(plural(odd.thing).lowercased())"
        case .place:
            let other: String = plural(shelf[change.slots[change.slots.count - 1]].thing).lowercased()
            return "\(name) and \(other) swapped places"
        }
    }

    // MARK: Questions

    static func placeName(_ slot: Int, cols: Int) -> String {
        let side: String = slot < cols ? "top" : "bottom"
        let col: Int = slot % cols
        if col == 0 { return "\(side) left" }
        if col == cols - 1 { return "\(side) right" }
        return cols == 3 ? "\(side) middle" : "\(side), \(col == 1 ? "2nd" : "3rd") from the left"
    }

    /// Four questions, one on each altered detail and the rest on details
    /// nobody touched, so an odd answer alone proves nothing.
    static func questions<R: RandomNumberGenerator>(shelf: [MemoryItem], copy: [MemoryItem],
                                                    changes: [MemoryChange], cols: Int,
                                                    using rng: inout R) -> [MemoryQuestion] {
        var out: [MemoryQuestion] = changes.map {
            ask($0.kind, slot: $0.slots[0], shelf: shelf, copy: copy, cols: cols, using: &rng)
        }
        let touched = Set(changes.flatMap { $0.slots })
        var plan: [(MemoryChange.Kind, Int)] = []
        for slot in shelf.indices where !touched.contains(slot) {
            for kind in MemoryChange.Kind.allCases { plan.append((kind, slot)) }
        }
        plan = shuffled(plan, using: &rng)
        // Kinds not asked about yet go first, so a round is not all colours.
        let used: [MemoryChange.Kind] = changes.map { $0.kind }
        plan = plan.filter { !used.contains($0.0) } + plan.filter { used.contains($0.0) }
        for (kind, slot) in plan where out.count < questionCount {
            let fresh = ask(kind, slot: slot, shelf: shelf, copy: copy, cols: cols, using: &rng)
            if !out.contains(where: { $0.text == fresh.text }) { out.append(fresh) }
        }
        return shuffled(out, using: &rng)
    }

    private static func ask<R: RandomNumberGenerator>(_ kind: MemoryChange.Kind, slot: Int,
                                                      shelf: [MemoryItem], copy: [MemoryItem], cols: Int,
                                                      using rng: inout R) -> MemoryQuestion {
        let real: MemoryItem = shelf[slot]
        let odd: MemoryItem = copy[slot]
        let name: String = plural(real.thing)
        switch kind {
        case .colour:
            let ids = four([real.colour, odd.colour], from: colours, using: &rng)
            return MemoryQuestion(text: "\(name): what colour?", thing: real.thing,
                                  options: ids.map { MemoryOption(id: $0, label: $0.capitalized, colour: $0) })
        case .count:
            return MemoryQuestion(text: "\(name): how many?", thing: real.thing,
                                  options: (1...maxCount).map { MemoryOption(id: "\($0)", label: "\($0)") })
        case .thing, .place:
            let seen = Set(shelf.map { $0.thing } + copy.map { $0.thing })
            let onShelf: Bool = kind == .place
            let pool: [String] = things.map { $0.0 }.filter { seen.contains($0) == onShelf }
            let ids = four([real.thing, odd.thing], from: pool, using: &rng)
            let text: String = onShelf ? "What was at the \(placeName(slot, cols: cols))?"
                                       : "Which of these was on the shelf?"
            return MemoryQuestion(text: text,
                                  options: ids.map { MemoryOption(id: $0, label: plural($0), thing: $0) })
        }
    }

    /// The right answers and enough wrong ones to make four, mixed up.
    private static func four<R: RandomNumberGenerator>(_ answers: [String], from pool: [String],
                                                       using rng: inout R) -> [String] {
        var ids: [String] = answers[0] == answers[1] ? [answers[0]] : answers
        for extra in shuffled(pool.filter { !answers.contains($0) }, using: &rng) where ids.count < 4 {
            ids.append(extra)
        }
        return shuffled(ids, using: &rng)
    }

    // MARK: Dealing
    //
    // Not the standard library's shuffled(using:), whose method may change
    // between iOS versions: the daily shelf has to be the same on every phone.

    private static func roll<R: RandomNumberGenerator>(_ sides: Int, using rng: inout R) -> Int {
        let next: UInt64 = rng.next()
        return Int(next % UInt64(max(1, sides)))
    }

    private static func pick<T, R: RandomNumberGenerator>(_ items: [T], using rng: inout R) -> T {
        items[roll(items.count, using: &rng)]
    }

    private static func shuffled<T, R: RandomNumberGenerator>(_ items: [T], using rng: inout R) -> [T] {
        var out: [T] = items
        var i: Int = out.count - 1
        while i > 0 {
            out.swapAt(i, roll(i + 1, using: &rng))
            i -= 1
        }
        return out
    }
}
