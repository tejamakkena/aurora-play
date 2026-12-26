import Foundation

// MARK: - The solo kolam's levels
//
// Forty levels, the same for everybody. The first five are the how-to: each is
// played, not read, and has one new idea. After that, what makes a level hard
// is how far you get by tapping whatever joins two threads right now: nearly
// always all the way in Easy, and never in Hard, where some tap on the way has
// to join nothing, or even split a thread. Chosen by tools/make_kolam_levels.py and played through
// by tests/test_shared_kolam.py.

/// A run of levels with one thing to learn.
struct KolamSet: Identifiable, Equatable {
    let title: String
    let levels: ClosedRange<Int>
    /// What is new here, said before its first level.
    let line: String

    var id: String { title }

    static let all: [KolamSet] = [
        KolamSet(title: "Learn", levels: 1...5, line: "Two threads, two colours. Tap the knot between them."),
        KolamSet(title: "Easy", levels: 6...15, line: "Look for knots with two colours and join the threads one by one."),
        KolamSet(title: "Medium", levels: 16...25, line: "More than one knot joins here, but not all of them help. Look ahead."),
        KolamSet(title: "Hard", levels: 26...35, line: "New trick: one tap you need won't join anything. It may even split a thread."),
        KolamSet(title: "Expert", levels: 36...40, line: "Bigger patterns, same tricks. Take your time."),
    ]

    static func of(_ level: Int) -> KolamSet { all.first { $0.levels.contains(level) } ?? all[0] }
}

enum KolamLevels {
    /// Dots a side, knots, and the knots that can be tapped (a "/" between
    /// them, a "," between a knot and its twin).
    private static let saved: [String] = [
        // levels: begin
        "2 OXXO 0",
        "2 OOOX 1,2",
        "2 =OOX 0/1,2",
        "2 OOOO 0/1,2",
        "3 XXXXX===O=XX 5,7/6,9/8",
        "3 OXOOXXXXXX== 0,2/3/10,11",
        "3 XXXOXX=XO=XX 3/6,9/8",
        "3 XXXOXOOOOOXX 3/5,7/6,9/8",
        "3 XXXXX=O=OO== 5,7/6,9/8/10,11",
        "3 XOXOOXOXXOOO 1,4/3/6,9/10,11",
        "3 O=OO==X=XXXX 0,2/1,4/3/5,7",
        "3 XXX=X=O==OOO 3/5,7/6,9/8/10,11",
        "3 O=OO==X==XXX 0,2/1,4/3/5,7/8",
        "3 XXX=X=O=OO== 3/5,7/6,9/8/10,11",
        "3 O=OO=XXX=X== 0,2/1,4/3/8/10,11",
        "4 OXXXOXX=XXX=XX==XX=X=XOX 0,4/7,11/14,18/15,20/22",
        "4 OXXXOXXXXXXXXXXO=OXOOXOX 0,4/15,20/16/17,19/22",
        "4 OXOOOOXXXXXXXXX=XOXO=XXX 0,4/2/3,5/15,20/17,19",
        "4 X=OXXX=XXOXXXX==XX=X=XXX 1,6/2/9/14,18/15,20",
        "4 XOOOXOOXXXXXXXXOXXXXOXOX 1,6/2/3,5/15,20/22",
        "4 ==OX=X=XXOOXOXXXXXXXXXXX 0,4/1,6/2/9/10,12",
        "4 XOXOXOOXXXXXXX==OX=X=XOX 1,6/3,5/14,18/15,20/16/22",
        "4 OXXOOOXXXO=X=XXXXXXXX=O= 0,4/3,5/9/10,12/21,23/22",
        "4 =XXX=XX=XXX=XXXOOOXOOXOX 0,4/7,11/15,20/16/17,19/22",
        "4 XXO=X=XOXXXOXX==XX=X=XOX 2/3,5/7,11/14,18/15,20/22",
        "3 X=XO=X=XO=OO 1,4/3/6,9/8/10,11",
        "3 =X=OXOXOOX== 0,2/3/5,7/8/10,11",
        "3 =O=OOXXXOX== 0,2/1,4/3/8/10,11",
        "4 XX=XXXXXX=OXOXOOXXOXOXXX 2/9/10,12/14,18/15,20",
        "4 XX=OXOXXX=XXXXXOXXXXOOXO 2/3,5/9/15,20/21,23",
        "4 XX=OXOXXOXXXXOXX=XXXXX=X 2/3,5/8,13/16/22",
        "4 XX=OXOXXX=XXXXOX=XOXXXOX 2/3,5/9/14,18/16/22",
        "4 X==XXX==OOX=XOXXXXXXXX=X 1,6/2/7,11/8,13/9/22",
        "4 XX=XXXXXOXXXXOOO=XOXO=X= 2/8,13/14,18/15,20/16/21,23",
        "4 OOXOOOO=XXX=XXXXOXXXXXOX 0,4/1,6/3,5/7,11/16/22",
        "5 XXXXXXXXXOXOXOOOXX=XXXXX=XX==OXOX=X=XXXX 9,15/11,13/14/18,24/27,33/28,35/29,31",
        "5 XXXXXXXXXXXXXXXXXXXXXOXOXOXO=OOOXOO==XX= 21,25/23/27,33/28,35/29,31/30,34/36,39",
        "5 =OXXXO=XOOOXXXXOXOXXXXXXXXXXXXXXOXXXOXXO 0,6/1,8/5/9,15/10,17/32/36,39",
        "5 XXXXXOXXXOXOOOXOOXOXXXXOOXXXOXXXXXXOXXXX 5/9,15/11,13/12,16/18,24/23/28,35",
        "5 XXXXXXXXXX=XXXOXX=XO=X=XXXOOOOXOXOXOX==X 10,17/14/19,26/20,22/27,33/28,35/29,31/37,38",
        // levels: end
    ]

    static var count: Int { saved.count }
    static let lessons: ClosedRange<Int> = 1...5

    /// Levels are numbered from 1.
    static func puzzle(_ level: Int) -> KolamPuzzle? {
        saved.indices.contains(level - 1) ? KolamPuzzle(level: saved[level - 1]) : nil
    }

    /// Before the first tap of a level that teaches something.
    static func opening(_ level: Int) -> String? {
        switch level {
        case 2: return "Some knots have a twin on the other side. Tap one and both of them move."
        case 3: return "A knot shows the colours beside it. Tap one that shows two."
        case 4: return "Four threads now. Join them one knot at a time."
        case 5: return "The fewer taps, the more stars. This one can be done in 2."
        default:
            let set = KolamSet.of(level)
            return level == set.levels.lowerBound ? set.line : nil
        }
    }

    /// After a lesson: what it was about.
    static func learned(_ level: Int) -> String? {
        switch level {
        case 1: return "That's the whole goal: every thread joined into one."
        case 2: return "One tap, two knots, three threads joined."
        case 3: return "Two colours can join. One colour can split."
        case 4: return "You can always undo, so try things."
        case 5: return "Now you know how to play."
        default: return nil
        }
    }
}

/// Stars for each level, on this phone only.
enum KolamLevelStore {
    private static let key = "phoneplay_kolam_level_stars"

    static var stars: [Int] {
        let kept: [Int] = UserDefaults.standard.array(forKey: key) as? [Int] ?? []
        return (0..<KolamLevels.count).map { kept.indices.contains($0) ? kept[$0] : 0 }
    }

    /// The best is kept.
    static func record(_ level: Int, stars won: Int) {
        var all = stars
        guard all.indices.contains(level - 1), won > all[level - 1] else { return }
        all[level - 1] = won
        UserDefaults.standard.set(all, forKey: key)
    }

    /// The first level not joined yet; nil once they all are.
    static func next(_ stars: [Int]) -> Int? { stars.firstIndex(of: 0).map { $0 + 1 } }
}
