import SwiftUI

// MARK: - Knot Alone for one: a hundred levels
//
// There is no clock, no limit and no way to lose. Undo takes a move back and a
// hint shows one, so nobody is ever stuck. What it asks for is the fewest
// moves, for three stars. The first time, it opens on the first level and not
// on a menu.

@MainActor
final class RopeSoloViewModel: ObservableObject {

    enum Stage: Equatable { case menu, play, free }

    @Published private(set) var stage: Stage = .menu
    @Published private(set) var level: Int = 1
    @Published private(set) var knot = RopeKnot()
    /// The moves made so far. An undone move is not in here.
    @Published private(set) var moves: [RopeMove] = []
    @Published private(set) var hints: Int = 0
    /// The move a hint shows, until the next move.
    @Published private(set) var hint: RopeMove? = nil
    @Published private(set) var levelStars: [Int] = RopeLevelStore.stars
    /// Why the last touch did nothing, or what a hint says.
    @Published private(set) var said: String? = nil

    private var board: RopeBoard? = nil
    private var before: [RopeKnot] = []

    /// The fewest moves it can be done in.
    var best: Int { board?.best ?? 0 }
    var canGoBack: Bool { stage == .play && !moves.isEmpty }
    /// The first levels have nothing on screen but the ropes.
    var showsTools: Bool { level >= 3 }
    var nextLevel: Int? { level < RopeLevels.count ? level + 1 : nil }
    var stars: Int { RopeSoloViewModel.stars(moves: moves.count, best: best, hints: hints) }

    static func stars(moves: Int, best: Int, hints: Int) -> Int {
        if moves <= best && hints == 0 { return 3 }
        return moves <= best + 2 && hints <= 1 ? 2 : 1
    }

    init() {
        if RopeLevelStore.next(levelStars) == 1 { play(1) }
    }

    /// Every level up to the first one not freed yet. A hint always shows a
    /// way, so the next one is never out of reach.
    func isOpen(_ level: Int) -> Bool { level <= (RopeLevelStore.next(levelStars) ?? RopeLevels.count) }

    // MARK: Playing

    func play(_ number: Int) {
        guard let made = RopeLevels.board(number) else { return }
        board = made
        level = number
        hints = 0
        deal()
        stage = .play
        if number == 1 { hint = made.answer.first }          // the very first move is shown
    }

    /// Back to how it started, with no moves counted.
    private func deal() {
        guard let board else { return }
        knot = board.start
        moves = []
        before = []
        hint = nil
        said = nil
    }

    func move(_ move: RopeMove) {
        guard stage == .play, knot.can(move) else { return }
        PhonePlayHaptics.thump()
        before.append(knot)
        knot = knot.moved(move)
        moves.append(move)
        hint = nil
        said = nil
        guard knot.isFree else { return }
        PhonePlayHaptics.success()
        RopeLevelStore.record(level, stars: stars)
        levelStars = RopeLevelStore.stars
        stage = .free
    }

    func stuck(_ rope: Int, _ end: Int) {
        PhonePlayHaptics.warning()
        if knot.nailed[rope][end] {
            said = "That end is nailed down. Try the other one."
        } else {
            said = knot.over(rope).isEmpty ? "Let go over an empty hole." : "Another rope lies on it. Move that one first."
        }
    }

    func undo() {
        guard canGoBack, let last = before.popLast() else { return }
        PhonePlayHaptics.tap()
        moves.removeLast()
        knot = last
        hint = nil
        said = nil
    }

    func startAgain() {
        guard canGoBack else { return }
        PhonePlayHaptics.tap()
        deal()
    }

    /// Shows a move of a shortest way from here.
    func showHint() {
        guard stage == .play, hint == nil, let board else { return }
        PhonePlayHaptics.tap()
        // On the saved way there is nothing to work out.
        let onTheWay: Bool = moves.count < board.answer.count && Array(board.answer.prefix(moves.count)) == moves
        let next: RopeMove? = onTheWay ? board.answer[moves.count] : knot.shortest()?.first
        if let next {
            hints += 1
            hint = next
            said = "Move the end with the ring to the ringed hole."
        } else {
            // Far from the saved way it can take too long to work out. Undo
            // leads back to it.
            said = "It's a long way from here. Undo a move, then ask again."
        }
    }

    func toMenu() { stage = .menu }

    // MARK: Words

    /// The line over the ropes: what to do, or why something didn't move.
    var line: String {
        if stage == .free { return level == 1 ? "Free! Nothing crosses any more." : "Free!" }
        if let said { return said }
        if moves.isEmpty, let opening = RopeLevels.opening(level) { return opening }
        return "\(knot.litCount) of \(knot.order.count) ropes lit."
    }

    #if DEBUG
    /// Plays the answer, for CI's pictures.
    func solve(_ count: Int = 99) {
        for move in (board?.answer ?? []).prefix(count) { self.move(move) }
    }
    #endif
}
