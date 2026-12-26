import Foundation

// MARK: - Knot Alone: the levels for one, and today's rope
//
// A hundred levels, the same for everybody, in five sets with more ropes in
// each. They lie in the app as static/play/js/ropes/boards.json, found and
// solved by tools/ropes.

/// A tray as it is laid out, and one known way to clear it. The page that shows
/// it reads the same short names.
struct RopeBoard: Codable {
    struct Rope: Codable {
        /// "10": the first end is screwed down, the second is loose.
        let s: String
        /// Its points (RopeLine.points).
        let p: String
    }

    /// The fewest pulls we know a way in.
    let b: Int
    /// The pulls to aim for: one more where that way needs a very exact hand.
    let g: Int
    /// That way: rope, point, and where to.
    let m: [[Double]]
    let r: [Rope]

    /// For a picture of it.
    var lines: [RopeLine] {
        r.enumerated().map { at, rope in
            RopeLine(points: RopeLine.points(from: rope.p), screws: rope.s.map { $0 == "1" }, colour: at)
        }
    }
}

/// A run of levels.
struct RopeSet: Identifiable {
    let title: String
    let levels: ClosedRange<Int>

    var id: String { title }
}

enum RopeLevels {
    private struct File: Decodable {
        struct Part: Decodable {
            let title: String
            let last: Int
        }
        let sets: [Part]
        let levels: [RopeBoard]
        let rooms: [String: [RopeBoard]]
    }

    private static let file: File? = {
        guard let folder = RopeTray.folder,
              let data = try? Data(contentsOf: folder.appendingPathComponent("boards.json")) else { return nil }
        return try? JSONDecoder().decode(File.self, from: data)
    }()

    static let count: Int = file?.levels.count ?? 0

    static let sets: [RopeSet] = {
        var first = 1
        return (file?.sets ?? []).map { part in
            defer { first = part.last + 1 }
            return RopeSet(title: part.title, levels: first...part.last)
        }
    }()

    /// Levels are numbered from 1.
    static func board(_ level: Int) -> RopeBoard? {
        guard let levels = file?.levels, levels.indices.contains(level - 1) else { return nil }
        return levels[level - 1]
    }

    /// The same for everybody all day. The week starts with four ropes and ends
    /// with eight.
    static func today(_ now: Date = Date()) -> RopeBoard? {
        let ropes: Int
        switch Calendar.current.component(.weekday, from: now) {
        case 2, 3: ropes = 4
        case 4, 5: ropes = 5
        case 6:    ropes = 6
        case 7:    ropes = 7
        default:   ropes = 8
        }
        var rng = PhonePlaySeededRandom(text: "knot-alone-" + DailyBrain.dateKey(for: now))
        return rng.pick(file?.rooms["\(ropes)"] ?? [])
    }

    /// Said before the first pull of a level that has something new.
    static func opening(_ level: Int) -> String? {
        switch level {
        case 1:  return "Hold a rope anywhere and drag it off the other one."
        case 2:  return "A rope that nothing crosses winds itself up."
        case 3:  return "Hold it near where it's stuck, not only at its end."
        default: return nil
        }
    }
}

/// The best stars for each level, on this phone only.
enum RopeLevelStore {
    /// A new name for these levels: stars from the pegs and holes that were
    /// here before say nothing about them.
    private static let key = "phoneplay_free_rope_stars"

    static var stars: [Int] {
        let kept: [Int] = UserDefaults.standard.array(forKey: key) as? [Int] ?? []
        return (0..<RopeLevels.count).map { kept.indices.contains($0) ? kept[$0] : 0 }
    }

    /// The best is kept.
    static func record(_ level: Int, stars won: Int) {
        var all = stars
        guard all.indices.contains(level - 1), won > all[level - 1] else { return }
        all[level - 1] = won
        UserDefaults.standard.set(all, forKey: key)
    }

    /// The first level not cleared yet; nil once they all are.
    static func next(_ stars: [Int]) -> Int? { stars.firstIndex(of: 0).map { $0 + 1 } }
}

/// Today's rope: the best result, and the days in a row.
enum RopeDailyStore {
    private static let dateKey = "phoneplay_rope_last_date"
    private static let starsKey = "phoneplay_rope_last_stars"
    private static let streakKey = "phoneplay_rope_streak"

    static func stars(for date: String) -> Int? {
        let defaults = UserDefaults.standard
        guard defaults.string(forKey: dateKey) == date else { return nil }
        return defaults.integer(forKey: starsKey)
    }

    /// One missed day is forgiven, as with today's shelf; two in a row end it.
    static func streak(now: Date = Date()) -> Int {
        guard let last = UserDefaults.standard.string(forKey: dateKey), recent(now).contains(last) else { return 0 }
        return UserDefaults.standard.integer(forKey: streakKey)
    }

    static func record(stars: Int, now: Date = Date()) {
        let today: String = DailyBrain.dateKey(for: now)
        let defaults = UserDefaults.standard
        if let before = self.stars(for: today) {
            defaults.set(max(before, stars), forKey: starsKey)
            return
        }
        defaults.set(streak(now: now) + 1, forKey: streakKey)
        defaults.set(today, forKey: dateKey)
        defaults.set(stars, forKey: starsKey)
    }

    /// Today, yesterday and the day before, as date keys.
    private static func recent(_ now: Date) -> [String] {
        (0...2).compactMap { back in
            Calendar.current.date(byAdding: .day, value: -back, to: now).map { DailyBrain.dateKey(for: $0) }
        }
    }
}
