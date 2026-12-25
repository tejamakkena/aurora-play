import SwiftUI

// MARK: - Today's kolam: Shared Kolam for one
//
// One tangled pattern a day, the same for everyone on a date, small on Monday
// and hard by Sunday. All the letters are yours. Run out of turns and it
// springs back for another go; there is no clock and no way to lose, only how
// many goes it took. One and done: there is no second one to keep you here.

/// Today's result and the streak, on this phone only.
enum KolamDailyStore {
    private static let dateKey = "phoneplay_kolam_last_date"
    private static let goesKey = "phoneplay_kolam_last_goes"
    private static let streakKey = "phoneplay_kolam_streak"

    static func goes(for date: String) -> Int? {
        let defaults = UserDefaults.standard
        guard defaults.string(forKey: dateKey) == date else { return nil }
        return defaults.integer(forKey: goesKey)
    }

    /// "First go" or "3 goes".
    static func said(_ goes: Int) -> String { goes <= 1 ? "First go" : "\(goes) goes" }

    /// Days in a row. As with the shelf, one missed day is forgiven.
    static func streak(now: Date = Date()) -> Int {
        guard let last = UserDefaults.standard.string(forKey: dateKey) else { return 0 }
        let recent: [String] = (0...2).compactMap { back in
            Calendar.current.date(byAdding: .day, value: -back, to: now).map { DailyBrain.dateKey(for: $0) }
        }
        return recent.contains(last) ? UserDefaults.standard.integer(forKey: streakKey) : 0
    }

    static func record(goes: Int, now: Date = Date()) {
        let today: String = DailyBrain.dateKey(for: now)
        guard self.goes(for: today) == nil else { return }
        let defaults = UserDefaults.standard
        defaults.set(streak(now: now) + 1, forKey: streakKey)
        defaults.set(today, forKey: dateKey)
        defaults.set(goes, forKey: goesKey)
    }
}

@MainActor
final class KolamDailyViewModel: ObservableObject {

    enum Stage: Equatable { case intro, play, joined, done }

    @Published private(set) var stage: Stage = .intro
    @Published private(set) var knots: [KolamKnot]
    @Published private(set) var colours: [Int]
    @Published private(set) var turnsLeft: Int
    @Published private(set) var goes: Int = 1
    /// True until the next turn after the pattern has sprung back.
    @Published private(set) var sprang: Bool = false

    let puzzle: KolamPuzzle
    let turns: Int
    private let now: Date

    var threads: Int { Set(colours).count }
    var letters: [String] { puzzle.letters.map(\.letter) }
    var streak: Int { KolamDailyStore.streak(now: now) }
    var canStartAgain: Bool { stage == .play && knots != puzzle.knots }

    /// Gives nothing away: no letters.
    var shareText: String {
        var text: String = "Shared Kolam, today's pattern: "
            + (goes <= 1 ? "one thread on the first go." : "one thread in \(goes) goes.")
        if streak > 1 { text += " \(streak) days in a row." }
        return text
    }

    init(now: Date = Date()) {
        self.now = now
        let day = KolamDailyViewModel.step(for: now)
        var rng = PhonePlaySeededRandom(text: "shared-kolam-" + DailyBrain.dateKey(for: now))
        let made = KolamPuzzle.make(day.step, using: &rng)
        puzzle = made
        turns = day.step.par + day.spare
        turnsLeft = day.step.par + day.spare
        knots = made.knots
        colours = KolamPattern.paint(KolamPattern.trace(made.n, made.knots))
        if let already = KolamDailyStore.goes(for: DailyBrain.dateKey(for: now)) {
            goes = already
            stage = .done
            show(joined: made)
        }
    }

    /// Monday is the gentle one; it grows through the week.
    private static func step(for date: Date) -> (step: KolamStep, spare: Int) {
        switch Calendar.current.component(.weekday, from: date) {
        case 2:  return (KolamStep(n: 3, letters: 5, par: 2, traps: 0), 2)
        case 3:  return (KolamStep(n: 4, letters: 5, par: 2, traps: 0), 2)
        case 4:  return (KolamStep(n: 4, letters: 6, par: 3, traps: 0), 2)
        case 5:  return (KolamStep(n: 4, letters: 6, par: 3, traps: 1), 2)
        case 6:  return (KolamStep(n: 5, letters: 7, par: 3, traps: 1), 2)
        case 7:  return (KolamStep(n: 5, letters: 8, par: 4, traps: 1), 1)
        default: return (KolamStep(n: 5, letters: 8, par: 4, traps: 2), 1)
        }
    }

    func start() {
        guard stage == .intro else { return }
        stage = .play
    }

    func turn(_ letter: String) {
        guard stage == .play, let j = KolamPuzzle.names.firstIndex(of: letter),
              puzzle.groups.indices.contains(j) else { return }
        PhonePlayHaptics.thump()
        apply(j)
        sprang = false
        turnsLeft -= 1
        if threads == 1 {
            PhonePlayHaptics.success()
            KolamDailyStore.record(goes: goes, now: now)
            stage = .joined
        } else if turnsLeft == 0 {
            PhonePlayHaptics.warning()
            dealAgain()
            sprang = true
        }
    }

    func startAgain() {
        guard canStartAgain else { return }
        PhonePlayHaptics.tap()
        dealAgain()
        sprang = false
    }

    /// Back to how it was dealt. It counts as another go.
    private func dealAgain() {
        knots = puzzle.knots
        colours = KolamPattern.paint(KolamPattern.trace(puzzle.n, puzzle.knots))
        turnsLeft = turns
        goes += 1
    }

    func finish() {
        guard stage == .joined else { return }
        stage = .done
    }

    private func apply(_ j: Int) {
        knots = KolamPattern.turn(knots, puzzle.groups[j])
        colours = KolamPattern.paint(KolamPattern.trace(puzzle.n, knots), before: colours)
    }

    private func show(joined made: KolamPuzzle) {
        for j in made.answer { apply(j) }
    }

    #if DEBUG
    /// Plays the answer, for CI's pictures.
    func solve() {
        for j in puzzle.answer { turn(KolamPuzzle.names[j]) }
    }
    #endif
}
