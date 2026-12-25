import SwiftUI

// MARK: - Altered Memory on one phone
//
// The phone goes round and each player sees the shelf for a few seconds. One
// of them sees a copy with two details altered, and the phone never says so.
// Then the questions are answered out loud, all together on three, the table
// argues, and either somebody is accused or somebody owns up.
//
// Nobody types an answer: the talking is the game, and the phone would only
// slow it down. That is also why the scoring here is by round and not by
// answer, unlike the TV game.

@MainActor
final class AlteredMemoryViewModel: ObservableObject {

    enum Stage: Equatable { case setup, reveal, questions, accuse, result }

    /// How the round ended.
    enum Ending: Equatable {
        case accused(Int)
        case ownedUp(Int)
    }

    @Published var names: [String] {
        didSet { PhonePlayRoster.save(names) }
    }
    @Published private(set) var stage: Stage = .setup
    @Published private(set) var revealIndex: Int = 0
    @Published private(set) var questions: [MemoryQuestion] = []
    @Published private(set) var questionIndex: Int = 0
    @Published private(set) var ending: Ending? = nil
    /// Points by seat, for as long as the same group keeps playing.
    @Published private(set) var scores: [Int] = []
    @Published private(set) var roundPoints: [Int] = []

    private(set) var shelf: [MemoryItem] = []
    private(set) var copy: [MemoryItem] = []
    private(set) var changes: [MemoryChange] = []
    private(set) var alteredIndex: Int = 0

    let cols: Int = 3
    let lookSeconds: Int = 8
    let playerRange: ClosedRange<Int> = 3...12

    var canStart: Bool { playerRange.contains(names.count) }
    var alteredName: String { name(alteredIndex) }
    var changedSlots: [Int] { changes.flatMap { $0.slots } }
    var changeLines: [String] {
        changes.map { MemoryShelf.describe($0, shelf: shelf, copy: copy) }
    }
    var question: MemoryQuestion? {
        questions.indices.contains(questionIndex) ? questions[questionIndex] : nil
    }

    init() {
        names = Array(PhonePlayRoster.load().prefix(12))
    }

    func name(_ index: Int) -> String {
        names.indices.contains(index) ? names[index] : ""
    }

    /// What this seat sees: the altered copy, or the shelf everyone else has.
    func items(for index: Int) -> [MemoryItem] {
        index == alteredIndex ? copy : shelf
    }

    // MARK: Flow

    func start() {
        guard canStart else { return }
        if scores.count != names.count { scores = Array(repeating: 0, count: names.count) }
        var rng = SystemRandomNumberGenerator()
        shelf = MemoryShelf.make(size: cols * 2, using: &rng)
        (copy, changes) = MemoryShelf.alter(shelf, changes: 2, using: &rng)
        questions = MemoryShelf.questions(shelf: shelf, copy: copy, changes: changes, cols: cols, using: &rng)
        alteredIndex = Int.random(in: 0..<names.count)
        revealIndex = 0
        questionIndex = 0
        ending = nil
        roundPoints = []
        stage = .reveal
    }

    /// This player has seen the shelf and it is hidden again.
    func nextReveal() {
        guard stage == .reveal else { return }
        if revealIndex + 1 < names.count {
            revealIndex += 1
        } else {
            PhonePlayHaptics.success()
            stage = .questions
        }
    }

    func nextQuestion() {
        guard stage == .questions else { return }
        if questionIndex + 1 < questions.count {
            questionIndex += 1
        } else {
            stage = .accuse
        }
    }

    /// The table agrees on somebody. Right, and everyone but the altered
    /// player scores; wrong, and the altered player does.
    func accuse(_ index: Int) {
        guard stage == .accuse, names.indices.contains(index) else { return }
        finish(.accused(index), points: names.indices.map { seat in
            if index == alteredIndex { return seat == alteredIndex ? 0 : 1 }
            return seat == alteredIndex ? 2 : 0
        })
    }

    /// "It was me." The hardest call in the game, and worth the most. Wrong,
    /// and everybody else scores.
    func ownUp(_ index: Int) {
        guard stage == .accuse, names.indices.contains(index) else { return }
        finish(.ownedUp(index), points: names.indices.map { seat in
            if index == alteredIndex { return seat == index ? 3 : 0 }
            return seat == index ? 0 : 1
        })
    }

    private func finish(_ how: Ending, points: [Int]) {
        roundPoints = points
        for (seat, won) in points.enumerated() where scores.indices.contains(seat) {
            scores[seat] += won
        }
        ending = how
        if wasRight { PhonePlayHaptics.success() } else { PhonePlayHaptics.error() }
        stage = .result
    }

    var wasRight: Bool {
        switch ending {
        case .accused(let index)?, .ownedUp(let index)?: return index == alteredIndex
        case nil: return false
        }
    }

    /// Back to the names. A changed group starts its scores again.
    func editPlayers() {
        scores = []
        stage = .setup
    }

    func shutdown() {
        stage = .setup
    }
}
