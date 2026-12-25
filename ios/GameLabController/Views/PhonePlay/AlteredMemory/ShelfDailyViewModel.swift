import SwiftUI

// MARK: - The daily shelf: Altered Memory for one
//
// Three shelves a day, the same for everyone on a date. Look at a shelf for a
// few seconds; it goes away and comes back with details changed; tap the spots
// that are different. One change, then two, then three, and bigger shelves
// towards the weekend. Three and done: there is no fourth to keep you here.

/// Today's result and the streak, on this phone only.
enum ShelfDailyStore {
    private static let dateKey = "phoneplay_shelf_last_date"
    private static let rightKey = "phoneplay_shelf_last_right"
    private static let spotsKey = "phoneplay_shelf_last_spots"
    private static let streakKey = "phoneplay_shelf_streak"

    static func result(for date: String) -> (right: Int, spots: Int)? {
        let defaults = UserDefaults.standard
        guard defaults.string(forKey: dateKey) == date else { return nil }
        return (defaults.integer(forKey: rightKey), defaults.integer(forKey: spotsKey))
    }

    /// Days played in a row. One missed day is forgiven, so a busy Tuesday
    /// does not take a month of them away; two in a row end it.
    static func streak(now: Date = Date()) -> Int {
        guard let last = UserDefaults.standard.string(forKey: dateKey),
              recent(now).contains(last) else { return 0 }
        return UserDefaults.standard.integer(forKey: streakKey)
    }

    static func record(right: Int, spots: Int, now: Date = Date()) {
        let today: String = DailyBrain.dateKey(for: now)
        guard result(for: today) == nil else { return }
        let defaults = UserDefaults.standard
        defaults.set(streak(now: now) + 1, forKey: streakKey)
        defaults.set(today, forKey: dateKey)
        defaults.set(right, forKey: rightKey)
        defaults.set(spots, forKey: spotsKey)
    }

    /// Today, yesterday and the day before, as date keys.
    private static func recent(_ now: Date) -> [String] {
        (0...2).compactMap { back in
            Calendar.current.date(byAdding: .day, value: -back, to: now).map { DailyBrain.dateKey(for: $0) }
        }
    }
}

/// One of the day's three shelves.
struct ShelfPuzzle: Equatable {
    let cols: Int
    let shelf: [MemoryItem]
    let copy: [MemoryItem]
    let changes: [MemoryChange]

    var changedSlots: Set<Int> { Set(changes.flatMap { $0.slots }) }

    static func today(_ now: Date = Date()) -> [ShelfPuzzle] {
        var rng = PhonePlaySeededRandom(text: "altered-shelf-" + DailyBrain.dateKey(for: now))
        // Monday is the gentle one; Friday to Sunday the shelves are bigger.
        let columns: [Int]
        switch Calendar.current.component(.weekday, from: now) {
        case 2:       columns = [2, 3, 3]
        case 6, 7, 1: columns = [3, 4, 4]
        default:      columns = [3, 3, 4]
        }
        return columns.enumerated().map { pair in
            let shelf = MemoryShelf.make(size: pair.element * 2, using: &rng)
            // A swap touches two spots: too much to ask of the first shelf.
            let (copy, changes) = MemoryShelf.alter(shelf, changes: pair.offset + 1,
                                                    swaps: pair.offset > 0, using: &rng)
            return ShelfPuzzle(cols: pair.element, shelf: shelf, copy: copy, changes: changes)
        }
    }
}

@MainActor
final class ShelfDailyViewModel: ObservableObject {

    enum Stage: Equatable { case intro, look, gap, spot, checked, done }

    @Published private(set) var stage: Stage = .intro
    @Published private(set) var index: Int = 0
    @Published private(set) var picked: Set<Int> = []
    @Published private(set) var right: Int = 0

    let puzzles: [ShelfPuzzle]
    var lookSeconds: Int = 8

    var puzzle: ShelfPuzzle { puzzles[index] }
    /// How many spots differ. Said up front: guessing how many is not the fun.
    var wanted: Int { puzzle.changedSlots.count }
    var spots: Int { puzzles.reduce(0) { $0 + $1.changedSlots.count } }
    var canCheck: Bool { picked.count == wanted }
    var hits: Int { picked.intersection(puzzle.changedSlots).count }
    var isLast: Bool { index + 1 == puzzles.count }
    var streak: Int { ShelfDailyStore.streak() }
    var changeLines: [String] {
        puzzle.changes.map { MemoryShelf.describe($0, shelf: puzzle.shelf, copy: puzzle.copy) }
    }

    /// Gives nothing away: no things, no spots.
    var shareText: String {
        var text: String = "Altered Memory, today's shelf: \(right) of \(spots) changes spotted."
        if streak > 1 { text += " \(streak) days in a row." }
        return text
    }

    private var gapTask: Task<Void, Never>? = nil

    init(now: Date = Date()) {
        puzzles = ShelfPuzzle.today(now)
        if let done = ShelfDailyStore.result(for: DailyBrain.dateKey(for: now)) {
            right = done.right
            stage = .done
        }
    }

    func start() {
        guard stage == .intro else { return }
        stage = .look
    }

    /// A moment with nothing to see, so the change cannot be caught as a flicker.
    func hide() {
        guard stage == .look else { return }
        stage = .gap
        gapTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 1_400_000_000)
            guard let self, !Task.isCancelled, self.stage == .gap else { return }
            self.stage = .spot
        }
    }

    func tap(_ slot: Int) {
        guard stage == .spot else { return }
        PhonePlayHaptics.tap()
        if picked.contains(slot) {
            picked.remove(slot)
        } else if picked.count < wanted {
            picked.insert(slot)
        }
    }

    func check() {
        guard stage == .spot, canCheck else { return }
        right += hits
        if hits == wanted { PhonePlayHaptics.success() } else { PhonePlayHaptics.error() }
        stage = .checked
    }

    func next() {
        guard stage == .checked else { return }
        if isLast {
            ShelfDailyStore.record(right: right, spots: spots)
            stage = .done
        } else {
            index += 1
            picked = []
            stage = .look
        }
    }

    func shutdown() {
        gapTask?.cancel()
        gapTask = nil
    }
}
