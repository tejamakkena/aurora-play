import SwiftUI

// MARK: - Shared Kolam for one: the levels and today's pattern
//
// You tap the knots themselves, as often as you like: there is no clock, no
// limit and no way to lose. Undo takes a tap back and a hint points at a knot,
// so nobody is ever stuck. What it asks for is the fewest taps, for three
// stars. The first time, it opens on the first lesson and not on a menu.
//
// Today's pattern is the same for everyone on a date, small on Monday and hard
// by Sunday.

/// Today's stars and the streak, on this phone only.
enum KolamDailyStore {
    private static let dateKey = "phoneplay_kolam_last_date"
    private static let starsKey = "phoneplay_kolam_last_stars"
    private static let starsDateKey = "phoneplay_kolam_last_stars_date"
    private static let streakKey = "phoneplay_kolam_streak"

    /// Stars won today, or nil when it is still to do. A pattern joined in the
    /// version that counted goes has no stars saved, and is worth one.
    static func stars(for date: String) -> Int? {
        let defaults = UserDefaults.standard
        guard defaults.string(forKey: dateKey) == date else { return nil }
        return defaults.string(forKey: starsDateKey) == date ? max(1, defaults.integer(forKey: starsKey)) : 1
    }

    /// "3 stars"
    static func said(_ stars: Int) -> String { stars == 1 ? "1 star" : "\(stars) stars" }

    /// Days in a row. As with the shelf, one missed day is forgiven.
    static func streak(now: Date = Date()) -> Int {
        guard let last = UserDefaults.standard.string(forKey: dateKey) else { return 0 }
        let recent: [String] = (0...2).compactMap { back in
            Calendar.current.date(byAdding: .day, value: -back, to: now).map { DailyBrain.dateKey(for: $0) }
        }
        return recent.contains(last) ? UserDefaults.standard.integer(forKey: streakKey) : 0
    }

    /// The first time today counts for the streak; after that only a better
    /// result changes anything.
    static func record(stars won: Int, now: Date = Date()) {
        let today: String = DailyBrain.dateKey(for: now)
        let defaults = UserDefaults.standard
        let before: Int? = stars(for: today)
        if before == nil {
            defaults.set(streak(now: now) + 1, forKey: streakKey)
            defaults.set(today, forKey: dateKey)
        }
        defaults.set(max(won, before ?? 0), forKey: starsKey)
        defaults.set(today, forKey: starsDateKey)
    }
}

@MainActor
final class KolamSoloViewModel: ObservableObject {

    enum Stage: Equatable { case menu, play, joined }
    enum Pattern: Equatable { case level(Int), today }

    @Published private(set) var stage: Stage = .menu
    @Published private(set) var pattern: Pattern = .today
    @Published private(set) var puzzle: KolamPuzzle
    @Published private(set) var knots: [KolamKnot]
    @Published private(set) var colours: [Int]
    /// The knots tapped so far, in order. An undone tap is not in here.
    @Published private(set) var tapped: [Int] = []
    @Published private(set) var hints: Int = 0
    /// The knot a hint points at, until the next tap.
    @Published private(set) var hint: String? = nil
    @Published private(set) var change: KolamChange? = nil
    @Published private(set) var hit: KolamHit? = nil
    @Published private(set) var levelStars: [Int] = KolamLevelStore.stars
    @Published private(set) var todayStars: Int?

    private let today: KolamPuzzle
    private let now: Date

    var threads: Int { Set(colours).count }
    var letters: [String] { puzzle.letters.map(\.letter) }
    /// The fewest taps it can be done in.
    var best: Int { puzzle.answer.count }
    var streak: Int { KolamDailyStore.streak(now: now) }
    var canGoBack: Bool { stage == .play && !tapped.isEmpty }

    var level: Int? {
        if case .level(let number) = pattern { return number }
        return nil
    }

    /// The first lessons have nothing on screen but the pattern.
    var showsTools: Bool { (level ?? 99) >= 3 }
    var showsTaps: Bool { (level ?? 99) >= 5 }
    var nextLevel: Int? {
        guard let level, level < KolamLevels.count else { return nil }
        return level + 1
    }

    var stars: Int { KolamSoloViewModel.stars(taps: tapped.count, best: best, hints: hints) }

    static func stars(taps: Int, best: Int, hints: Int) -> Int {
        if taps <= best && hints == 0 { return 3 }
        return taps <= best + 2 && hints <= 1 ? 2 : 1
    }

    init(now: Date = Date()) {
        self.now = now
        var rng = PhonePlaySeededRandom(text: "shared-kolam-" + DailyBrain.dateKey(for: now))
        let made = KolamPuzzle.make(KolamSoloViewModel.step(for: now), using: &rng)
        today = made
        puzzle = made
        knots = made.knots
        colours = KolamPattern.paint(KolamPattern.trace(made.n, made.knots))
        todayStars = KolamDailyStore.stars(for: DailyBrain.dateKey(for: now))
        if KolamLevelStore.next(levelStars) == 1 { play(.level(1)) }
    }

    /// Monday is the gentle one; it grows through the week.
    private static func step(for date: Date) -> KolamStep {
        switch Calendar.current.component(.weekday, from: date) {
        case 2:  return KolamStep(n: 3, letters: 5, par: 2, traps: 0)
        case 3:  return KolamStep(n: 4, letters: 5, par: 2, traps: 0)
        case 4:  return KolamStep(n: 4, letters: 6, par: 3, traps: 0)
        case 5:  return KolamStep(n: 4, letters: 6, par: 3, traps: 1)
        case 6:  return KolamStep(n: 5, letters: 7, par: 3, traps: 1)
        case 7:  return KolamStep(n: 5, letters: 8, par: 4, traps: 1)
        default: return KolamStep(n: 5, letters: 8, par: 4, traps: 2)
        }
    }

    /// Every level up to the first one not joined yet. A hint always shows the
    /// way, so the next one is never out of reach.
    func isOpen(_ level: Int) -> Bool { level <= (KolamLevelStore.next(levelStars) ?? KolamLevels.count) }

    // MARK: Playing

    func play(_ what: Pattern) {
        switch what {
        case .today:
            puzzle = today
        case .level(let number):
            guard let made = KolamLevels.puzzle(number) else { return }
            puzzle = made
        }
        pattern = what
        hints = 0
        deal()
        stage = .play
        if level == 1 { hint = letters.first }          // the very first tap is pointed at
    }

    /// Back to how it started, with no taps counted.
    private func deal() {
        knots = puzzle.knots
        colours = KolamPattern.paint(KolamPattern.trace(puzzle.n, puzzle.knots))
        tapped = []
        change = nil
        hint = nil
        hit = nil
    }

    func tap(_ letter: String) {
        guard stage == .play, let j = KolamPuzzle.names.firstIndex(of: letter),
              puzzle.groups.indices.contains(j) else { return }
        PhonePlayHaptics.thump()
        let before: Int = threads
        turn(j)
        // The same knot twice in a row is a tap taken back, not two taps.
        if tapped.last == j { tapped.removeLast() } else { tapped.append(j) }
        change = KolamChange(from: before, to: threads)
        guard threads == 1 else { return }
        PhonePlayHaptics.success()
        switch pattern {
        case .today:
            KolamDailyStore.record(stars: stars, now: now)
            todayStars = KolamDailyStore.stars(for: DailyBrain.dateKey(for: now))
        case .level(let number):
            KolamLevelStore.record(number, stars: stars)
            levelStars = KolamLevelStore.stars
        }
        stage = .joined
    }

    func undo() {
        guard canGoBack, let last = tapped.popLast() else { return }
        PhonePlayHaptics.tap()
        turn(last)
        change = nil
    }

    func startAgain() {
        guard canGoBack else { return }
        PhonePlayHaptics.tap()
        deal()
    }

    /// Points at a knot of the shortest way from here.
    func showHint() {
        guard stage == .play, hint == nil, let j = puzzle.shortest(from: knots).first else { return }
        PhonePlayHaptics.tap()
        hints += 1
        hint = KolamPuzzle.names[j]
    }

    func toMenu() { stage = .menu }

    private func turn(_ j: Int) {
        knots = KolamPattern.turn(knots, puzzle.groups[j])
        colours = KolamPattern.paint(KolamPattern.trace(puzzle.n, knots), before: colours)
        hint = nil
        hit = KolamHit(letter: KolamPuzzle.names[j], id: (hit?.id ?? 0) + 1)
    }

    // MARK: Words

    /// The line over the pattern: what to do, or what the last tap did.
    var line: String {
        if stage == .joined {
            return level.flatMap { KolamLevels.learned($0) } ?? "One thread!"
        }
        if hint != nil && hints > 0 { return "Try the knot with the ring." }
        if let change {
            let said: String = change.said(threads: threads)
            return change == .split && (level ?? 99) <= 5 ? said + " Tap it again to put it back." : said
        }
        if tapped.isEmpty, let opening = level.flatMap({ KolamLevels.opening($0) }) { return opening }
        return "Join \(threads) threads into one."
    }

    /// Gives nothing away.
    var shareText: String {
        var text: String = "Today's kolam in Rumpus: one thread, " + KolamDailyStore.said(todayStars ?? stars) + "."
        if streak > 1 { text += " \(streak) days in a row." }
        return text
    }

    #if DEBUG
    /// Plays the answer, for CI's pictures.
    func solve() {
        for j in puzzle.answer { tap(KolamPuzzle.names[j]) }
    }
    #endif
}
