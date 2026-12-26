import SwiftUI

// MARK: - Knot Alone for one: a hundred levels, and one rope a day
//
// There is no clock, no limit and no way to lose. Undo takes a pull back, and
// "Show me" plays a way out, so nobody is ever stuck. What it asks for is few
// pulls, for three stars. The first time, it opens on the first level and not
// on a menu.

@MainActor
final class RopeSoloViewModel: ObservableObject {

    enum Stage: Equatable { case menu, play, free }

    @Published private(set) var stage: Stage = .menu
    @Published private(set) var level: Int = 1
    /// Today's rope and not a level.
    @Published private(set) var isToday = false
    @Published private(set) var left: Int = 0
    @Published private(set) var pulls: Int = 0
    @Published private(set) var canUndo = false
    /// The way out is being shown now, or was shown to the end.
    @Published private(set) var isShowing = false
    @Published private(set) var wasShown = false
    @Published private(set) var isBroken = false
    @Published private(set) var levelStars: [Int] = RopeLevelStore.stars

    let tray = RopeTray()
    private var board: RopeBoard? = nil

    /// The pulls to aim for, for three stars.
    var goal: Int { board?.g ?? 0 }
    var ropes: Int { board?.r.count ?? 0 }
    /// The first levels have nothing on screen but the ropes.
    var showsTools: Bool { isToday || level >= 3 }
    var nextLevel: Int? { level < RopeLevels.count ? level + 1 : nil }
    var stars: Int { RopeSoloViewModel.stars(pulls: pulls, goal: goal) }
    var streak: Int { RopeDailyStore.streak() }

    static func stars(pulls: Int, goal: Int) -> Int {
        if pulls <= goal { return 3 }
        return pulls <= goal + 2 ? 2 : 1
    }

    /// `today`: straight to today's rope.
    init(today: Bool = false) {
        tray.onEvent = { [weak self] in self?.heard($0) }
        if today { playToday() } else if RopeLevelStore.next(levelStars) == 1 { play(1) }
    }

    /// Two levels past the first one not cleared yet are open too, so one hard
    /// level never stands in the way.
    func isOpen(_ level: Int) -> Bool { level <= (RopeLevelStore.next(levelStars) ?? RopeLevels.count) + 2 }

    // MARK: Playing

    func play(_ number: Int) {
        guard let made = RopeLevels.board(number) else { return }
        level = number
        isToday = false
        lay(made)
    }

    func playToday() {
        guard let made = RopeLevels.today() else { return }
        isToday = true
        lay(made)
    }

    private func lay(_ made: RopeBoard) {
        board = made
        stage = .play
        left = made.r.count
        pulls = 0
        canUndo = false
        isShowing = false
        wasShown = false
        tray.solo(made, inks: RopeInk.solo)
    }

    private func heard(_ event: RopeTrayEvent) {
        switch event.name {
        case "pull": PhonePlayHaptics.tap()
        case "gone": PhonePlayHaptics.rigid()
        case "fail": isBroken = true
        case "state":
            left = event.int("left")
            pulls = event.int("pulls")
            canUndo = event.bool("undo")
            isShowing = event.bool("showing")
            wasShown = event.bool("shown")
            if event.bool("won") && !wasShown && stage == .play { cleared() }
        default: break
        }
    }

    private func cleared() {
        PhonePlayHaptics.success()
        if isToday {
            RopeDailyStore.record(stars: stars)
        } else {
            RopeLevelStore.record(level, stars: stars)
            levelStars = RopeLevelStore.stars
        }
        stage = .free
    }

    func undo() {
        guard canUndo else { return }
        PhonePlayHaptics.tap()
        tray.undo()
    }

    func startAgain() {
        PhonePlayHaptics.tap()
        stage = .play
        tray.again()
    }

    /// Plays a way out from the start. Clearing it yourself is still to do.
    func showMe() {
        PhonePlayHaptics.tap()
        tray.show()
    }

    func toMenu() {
        isToday = false
        stage = .menu
    }

    // MARK: Words

    /// The line over the ropes.
    var line: String {
        if isBroken { return "This phone can't draw the ropes." }
        if stage == .free { return pulls == 1 ? "All free in 1 pull!" : "All free in \(pulls) pulls!" }
        if wasShown { return isShowing ? "Watch one way out." : "That's one way out. Start again and try it yourself." }
        if pulls == 0 && !isToday, let opening = RopeLevels.opening(level) { return opening }
        return left == ropes ? "Get every rope out of the knot." : "\(left) \(left == 1 ? "rope" : "ropes") to go."
    }

    #if DEBUG
    /// Cleared at once, for CI's pictures.
    func finish() {
        if let board { tray.finish(board) }
    }
    #endif
}
