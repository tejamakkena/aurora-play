import SwiftUI
import UIKit

// MARK: - Phone Play
//
// Games that run on ONE phone with no TV and no signal: the phone is
// passed around the group (Spy, Mafia, Truth or Dare, Would You Rather,
// Hot Potato, Story Chain), held to a forehead (Forehead Charades) or played solo
// (Daily Brain Challenge, Word of the Day, Pocket Arcade). Nothing here
// touches the socket or the room; ControllerRootViewModel only creates
// and tears down a PhonePlayViewModel, exactly like Travel Mode.

// MARK: - Design tokens

/// Rumpo's party purples, shared with Travel Mode. Yellow (RumpusLook.accent)
/// is the thing to tap next; the other colours belong to game pieces, teams,
/// right and wrong, never to a plain button.
enum PhonePlayDesign {
    static let bg        = TravelDesign.bg
    static let surface   = TravelDesign.surface
    static let surface2  = TravelDesign.surface2
    static let text2     = TravelDesign.text2
    static let text3     = TravelDesign.text3

    static let green     = TravelDesign.primary
    /// The quiet lilac for "you", hints and small labels. (It was a bright
    /// cyan before Rumpo; the name stayed so every screen moved together.)
    static let cyan      = TravelDesign.info
    /// Bright blue for game pieces that also appear on the TV (Truth, a
    /// Freeze, the "against" side): the same hex as TVTheme.cyan.
    static let ice       = Color(hex: "38D6F5")
    static let yellow    = TravelDesign.warning
    static let purple    = TravelDesign.riddle
    static let orange    = Color(hex: "FF8A3D")
    static let red       = Color(hex: "FF4D6D")
    static let pink      = Color(hex: "FF5FC8")
    static let blue      = Color(hex: "4D7CFF")
    static let indigo    = Color(hex: "6C5CFF")

    /// Three radii and no others: a card or panel is 24, a button or a
    /// full-width row is 18, and a chip or inline pill is 14. Anything
    /// smaller belongs to a game piece (a playing card, a board tile) and is
    /// sized from that piece, not from here.
    static let cardRadius: CGFloat = 24
    static let buttonRadius: CGFloat = 18
    static let chipRadius: CGFloat = 14

    static func gradient(_ colors: [Color]) -> LinearGradient {
        LinearGradient(colors: colors, startPoint: .topLeading, endPoint: .bottomTrailing)
    }

    /// The party springs used throughout Phone Play.
    static let pop: Animation = .spring(response: 0.38, dampingFraction: 0.68)
    static let smooth: Animation = .spring(response: 0.5, dampingFraction: 0.86)
}

// MARK: - Haptics

/// Callable from any context: each one hops to the main actor, where
/// UIKit's feedback generators live, so no call site has to be isolated.
enum PhonePlayHaptics {
    static func tap() { impact(.light) }
    static func thump() { impact(.heavy) }
    static func rigid() { impact(.rigid) }
    static func success() { notify(.success) }
    static func warning() { notify(.warning) }
    static func error() { notify(.error) }

    private static func impact(_ style: UIImpactFeedbackGenerator.FeedbackStyle) {
        Task { @MainActor in
            UIImpactFeedbackGenerator(style: style).impactOccurred()
        }
    }

    private static func notify(_ kind: UINotificationFeedbackGenerator.FeedbackType) {
        Task { @MainActor in
            UINotificationFeedbackGenerator().notificationOccurred(kind)
        }
    }
}

// MARK: - Games

/// The order here is the order of the home grid: the games groups reach
/// for most come first.
enum PhonePlayGame: String, CaseIterable, Identifiable {
    case headsUp
    case guessSong
    case truthOrDare
    case wouldYouRather
    case spy
    case alteredMemory
    case mafia
    case hotPotato
    case pointAt
    case daily
    case wordOfDay
    case arcade
    case mindGym
    case shelfOfDay
    case kolamOfDay
    case ropes

    var id: String { rawValue }

    /// Solo games sit in their own section of the home grid.
    var isSolo: Bool {
        switch self {
        case .daily, .wordOfDay, .arcade, .mindGym, .shelfOfDay, .kolamOfDay, .ropes:
            return true
        case .headsUp, .guessSong, .spy, .alteredMemory, .mafia, .truthOrDare, .wouldYouRather, .hotPotato, .pointAt:
            return false
        }
    }

    /// Mind Gym has its own hero card at the top of the solo games
    /// (NeuroHomeCard), so it is not one of the grid cards; Daily Brain is
    /// reached from that card too. The arcade's games each get their own
    /// tile (PocketArcadeGame) instead of one "Arcade" tile hiding them.
    var isGridCard: Bool {
        switch self {
        case .mindGym, .arcade, .ropes:
            return false
        case .headsUp, .guessSong, .spy, .alteredMemory, .mafia, .truthOrDare, .wouldYouRather,
             .hotPotato, .pointAt:
            return true
        case .wordOfDay, .shelfOfDay, .kolamOfDay:
            // On the Today card with Mind Gym and Quick 5, not tiles of their own.
            return false
        case .daily:
            // Daily Brain lives on the Mind Gym card now ("Quick 5"): it was a
            // second, near-identical daily brain game on the home screen.
            return false
        }
    }

    var title: String {
        switch self {
        case .headsUp:        return "Forehead Charades"
        case .guessSong:      return "Guess the Song"
        case .spy:            return "Spy"
        case .alteredMemory:  return "Altered Memory"
        case .mafia:          return "Mafia"
        case .truthOrDare:    return "Truth or Dare"
        case .wouldYouRather: return "Would You Rather"
        case .hotPotato:      return "Hot Potato"
        case .pointAt:        return "Point at Them"
        case .daily:          return "Quick 5"
        case .wordOfDay:      return "Word of the Day"
        case .arcade:         return "Puzzles & Arcade"
        case .mindGym:        return "Mind Gym"
        case .shelfOfDay:     return "Today's Shelf"
        case .kolamOfDay:     return "Today's Kolam"
        case .ropes:          return "Knot Alone"
        }
    }

    var blurb: String {
        switch self {
        case .headsUp:        return "Phone on your forehead. Tilt down if you got it."
        case .guessSong:      return "A word pops up. Sing a song that fits before time runs out."
        case .spy:            return "Everyone knows the place except the spy."
        case .alteredMemory:  return "One of you remembers it wrong and has no idea."
        case .mafia:          return "A narrated night of secrets and a day of votes."
        case .truthOrDare:    return "Spin to pick a player, then truth or dare."
        case .wouldYouRather: return "Two choices, one phone. Pick a side."
        case .hotPotato:      return "Name one and pass before it blows."
        case .pointAt:        return "Who is most likely to...? On three, everyone points at once."
        case .daily:          return "Five fresh puzzles a day. Keep your streak."
        case .wordOfDay:      return "One new word a day. Hear it, then use it."
        case .arcade:         return "2048, reflex games and puzzles. Beat your best."
        case .mindGym:        return "A ten-step brain workout, once a day."
        case .shelfOfDay:     return "Look, then spot what changed. Three shelves a day."
        case .kolamOfDay:     return "Join every thread into one. Levels, and a new pattern each day."
        case .ropes:          return "Drag the ropes apart until none cross. A hundred levels."
        }
    }

    var symbol: String {
        switch self {
        case .headsUp:        return "person.fill.questionmark"
        case .guessSong:      return "music.mic"
        case .spy:            return "binoculars.fill"
        case .alteredMemory:  return "eye.fill"
        case .mafia:          return "theatermasks.fill"
        case .truthOrDare:    return "flame.fill"
        case .wouldYouRather: return "arrow.left.arrow.right"
        case .hotPotato:      return "timer"
        case .pointAt:        return "hand.point.up.left.fill"
        case .daily:          return "brain.head.profile"
        case .wordOfDay:      return "textformat.abc"
        case .arcade:         return "gamecontroller.fill"
        case .mindGym:        return "brain.head.profile"
        case .shelfOfDay:     return "square.grid.3x2.fill"
        case .kolamOfDay:     return "circle.grid.3x3.fill"
        case .ropes:          return "scribble.variable"
        }
    }

    var colors: [Color] {
        switch self {
        case .headsUp:        return [PhonePlayDesign.orange, PhonePlayDesign.pink]
        case .guessSong:      return [PhonePlayDesign.pink, PhonePlayDesign.orange]
        case .spy:            return [PhonePlayDesign.indigo, PhonePlayDesign.cyan]
        case .alteredMemory:  return [PhonePlayDesign.purple, PhonePlayDesign.cyan]
        case .mafia:          return [PhonePlayDesign.red, PhonePlayDesign.purple]
        case .truthOrDare:    return [PhonePlayDesign.pink, PhonePlayDesign.purple]
        case .wouldYouRather: return [PhonePlayDesign.blue, PhonePlayDesign.orange]
        case .hotPotato:      return [PhonePlayDesign.yellow, PhonePlayDesign.red]
        case .pointAt:        return [PhonePlayDesign.pink, PhonePlayDesign.orange]
        case .daily:          return [PhonePlayDesign.green, PhonePlayDesign.cyan]
        case .wordOfDay:      return [PhonePlayDesign.purple, PhonePlayDesign.blue]
        case .arcade:         return [PhonePlayDesign.cyan, PhonePlayDesign.indigo]
        case .mindGym:        return [PhonePlayDesign.indigo, PhonePlayDesign.cyan]
        case .shelfOfDay:     return [PhonePlayDesign.purple, PhonePlayDesign.cyan]
        case .kolamOfDay:     return [PhonePlayDesign.pink, PhonePlayDesign.orange]
        case .ropes:          return [PhonePlayDesign.purple, PhonePlayDesign.pink]
        }
    }

    var players: String {
        switch self {
        case .headsUp:        return "2+ players"
        case .guessSong:      return "2 teams or everyone"
        case .spy:            return "2-12 players"
        case .alteredMemory:  return "3-12 players"
        case .mafia:          return "5-15 players"
        case .truthOrDare:    return "2-16 players"
        case .wouldYouRather: return "2+ players"
        case .hotPotato:      return "2-12 players"
        case .pointAt:        return "3+ players"
        case .daily:          return "Solo"
        case .wordOfDay:      return "Solo"
        case .arcade:         return "Solo"
        case .mindGym:        return "Solo"
        case .shelfOfDay:     return "Solo"
        case .kolamOfDay:     return "Solo"
        case .ropes:          return "Solo"
        }
    }
}

// MARK: - Remembered player names

/// Spy, Mafia, Truth or Dare, Hot Potato and Story Chain share one
/// remembered roster, so a group only types its names once per phone.
enum PhonePlayRoster {
    private static let key = "phoneplay_player_names"

    static func load() -> [String] {
        let saved = UserDefaults.standard.stringArray(forKey: key) ?? []
        return saved.filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }
    }

    static func save(_ names: [String]) {
        let clean = names
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty }
        UserDefaults.standard.set(clean, forKey: key)
    }
}

// MARK: - Deterministic random numbers

/// SplitMix64. Seeded generators make the Daily Brain Challenge identical
/// on every phone for a given date. The helpers below never use the
/// standard library's `random(in:using:)`, whose internal algorithm is
/// free to change between OS versions.
struct PhonePlaySeededRandom: RandomNumberGenerator {
    private var state: UInt64

    init(seed: UInt64) {
        state = seed
    }

    /// A stable seed from text (FNV-1a), unlike `hashValue`, which is
    /// randomised per launch.
    init(text: String) {
        var hash: UInt64 = 0xcbf29ce484222325
        for byte in text.utf8 {
            hash ^= UInt64(byte)
            hash = hash &* 0x100000001b3
        }
        state = hash
    }

    mutating func next() -> UInt64 {
        state = state &+ 0x9E3779B97F4A7C15
        var z: UInt64 = state
        z = (z ^ (z >> 30)) &* 0xBF58476D1CE4E5B9
        z = (z ^ (z >> 27)) &* 0x94D049BB133111EB
        return z ^ (z >> 31)
    }

    /// Uniform-enough integer in `range` (modulo bias is irrelevant here).
    mutating func int(_ range: ClosedRange<Int>) -> Int {
        let span = UInt64(range.upperBound - range.lowerBound + 1)
        guard span > 0 else { return range.lowerBound }
        return range.lowerBound + Int(next() % span)
    }

    mutating func bool() -> Bool {
        next() % 2 == 0
    }

    mutating func pick<T>(_ items: [T]) -> T? {
        guard !items.isEmpty else { return nil }
        return items[int(0...(items.count - 1))]
    }

    mutating func shuffled<T>(_ items: [T]) -> [T] {
        var out = items
        guard out.count > 1 else { return out }
        var i = out.count - 1
        while i > 0 {
            let j = int(0...i)
            out.swapAt(i, j)
            i -= 1
        }
        return out
    }
}

// MARK: - No-repeat dealing

/// Hands out items from a pool without repeating any, across sessions.
///
/// Every dealt item is remembered (most recent last) under the deck's name,
/// in UserDefaults, so Play Again, closing the app and tomorrow's game all
/// skip what this phone has already shown. Items are compared
/// case-insensitively. Once every item in the pool has been dealt, the
/// dealer recycles the longest-ago ones first, never the ones just seen.
struct PhonePlayDealer {
    private static let historyCap = 600

    private let storeKey: String?
    private var order: [String]            // oldest first, most recent last

    /// `deck` names the persisted history; nil keeps it for this session only.
    init(deck: String? = nil) {
        if let deck = deck {
            let key = "phoneplay_dealt_" + deck
            storeKey = key
            order = UserDefaults.standard.stringArray(forKey: key) ?? []
        } else {
            storeKey = nil
            order = []
        }
    }

    func remaining(in pool: [String]) -> Int {
        let seen = Set(order)
        return pool.filter { !seen.contains(PhonePlayDealer.key($0)) }.count
    }

    /// The pool in the order to deal it: unseen items shuffled, then the
    /// seen ones, longest ago first.
    func ordered(_ pool: [String]) -> [String] {
        var rank: [String: Int] = [:]
        for (index, key) in order.enumerated() { rank[key] = index }
        let fresh = pool.filter { rank[PhonePlayDealer.key($0)] == nil }
        let stale = pool
            .filter { rank[PhonePlayDealer.key($0)] != nil }
            .sorted { (rank[PhonePlayDealer.key($0)] ?? 0) < (rank[PhonePlayDealer.key($1)] ?? 0) }
        return fresh.shuffled() + stale
    }

    mutating func draw(from pool: [String]) -> String? {
        guard !pool.isEmpty else { return nil }
        let seen = Set(order)
        let fresh = pool.filter { !seen.contains(PhonePlayDealer.key($0)) }
        if let pick = fresh.randomElement() {
            mark(pick)
            return pick
        }
        // Everything has been dealt: pick from the longest-ago third.
        let stale = ordered(pool)
        let window = max(1, stale.count / 3)
        guard let pick = stale.prefix(window).randomElement() else { return nil }
        mark(pick)
        return pick
    }

    /// Records that `item` was shown (moves it to the most recent end).
    mutating func mark(_ item: String) {
        let key = PhonePlayDealer.key(item)
        order.removeAll { $0 == key }
        order.append(key)
        if order.count > PhonePlayDealer.historyCap {
            order.removeFirst(order.count - PhonePlayDealer.historyCap)
        }
        if let storeKey = storeKey {
            UserDefaults.standard.set(order, forKey: storeKey)
        }
    }

    mutating func reset() {
        order = []
        if let storeKey = storeKey {
            UserDefaults.standard.removeObject(forKey: storeKey)
        }
    }

    static func key(_ text: String) -> String {
        text.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    }
}

// MARK: - Fresh AI cards

/// The state of a "Fresh AI cards" button. Failures are silent: the
/// button simply goes back to idle and the bundled cards carry on.
enum PhonePlayAIState: Equatable {
    case idle
    case loading
    case added(Int)
}

enum PhonePlayAIDecks {
    /// Appends the new items that are not already in `pool` (ignoring case
    /// and spacing) and returns how many were added.
    @discardableResult
    static func merge(_ items: [String], into pool: inout [String]) -> Int {
        var seen = Set(pool.map { PhonePlayDealer.key($0) })
        var added = 0
        for raw in items {
            let text = raw.split(whereSeparator: { $0.isWhitespace }).joined(separator: " ")
            let key = PhonePlayDealer.key(text)
            guard text.count >= 2, !seen.contains(key) else { continue }
            seen.insert(key)
            pool.append(text)
            added += 1
        }
        return added
    }
}

// MARK: - Root view model

@MainActor
final class PhonePlayViewModel: ObservableObject {
    @Published private(set) var active: PhonePlayGame? = nil

    @Published private(set) var headsUp: HeadsUpViewModel? = nil
    @Published private(set) var guessSong: GuessSongViewModel? = nil
    @Published private(set) var spy: SpyViewModel? = nil
    @Published private(set) var alteredMemory: AlteredMemoryViewModel? = nil
    @Published private(set) var shelfOfDay: ShelfDailyViewModel? = nil
    @Published private(set) var kolamOfDay: KolamSoloViewModel? = nil
    @Published private(set) var ropes: RopeSoloViewModel? = nil
    @Published private(set) var mafia: MafiaViewModel? = nil
    @Published private(set) var daily: DailyViewModel? = nil
    @Published private(set) var truthOrDare: TruthDareViewModel? = nil
    @Published private(set) var wouldYouRather: WouldRatherViewModel? = nil
    @Published private(set) var hotPotato: HotPotatoViewModel? = nil
    @Published private(set) var pointAt: PointAtViewModel? = nil
    @Published private(set) var wordOfDay: WordDayViewModel? = nil
    @Published private(set) var arcade: PocketArcadeViewModel? = nil
    @Published private(set) var mindGym: NeuroPulseViewModel? = nil

    /// Travel Mode's narrator voice, reused for the Mafia narrator: one
    /// consistent voice for the whole Phone Play session.
    let speech = TravelSpeech()

    func open(_ game: PhonePlayGame) {
        closeGame()
        switch game {
        case .headsUp: headsUp = HeadsUpViewModel()
        case .guessSong: guessSong = GuessSongViewModel()
        case .spy:     spy = SpyViewModel()
        case .alteredMemory: alteredMemory = AlteredMemoryViewModel()
        case .shelfOfDay:    shelfOfDay = ShelfDailyViewModel()
        case .kolamOfDay:    kolamOfDay = KolamSoloViewModel()
        case .ropes:         ropes = RopeSoloViewModel()
        case .mafia:   mafia = MafiaViewModel(speech: speech)
        case .daily:   daily = DailyViewModel()
        case .truthOrDare:    truthOrDare = TruthDareViewModel()
        case .wouldYouRather: wouldYouRather = WouldRatherViewModel()
        case .hotPotato:      hotPotato = HotPotatoViewModel()
        case .pointAt:        pointAt = PointAtViewModel()
        case .wordOfDay:      wordOfDay = WordDayViewModel()
        case .arcade:         arcade = PocketArcadeViewModel()
        case .mindGym:        mindGym = NeuroPulseViewModel()
        }
        PhonePlayHaptics.tap()
        PhonePlayRecents.record(game.rawValue)
        active = game
    }

    /// A "Continue" chip: a game id, or "arcade:<game>" for one arcade game.
    func openRecent(_ id: String) {
        if id.hasPrefix("arcade:"), let choice = PocketArcadeGame(rawValue: String(id.dropFirst(7))) {
            openArcade(choice)
        } else if let game = PhonePlayGame(rawValue: id) {
            open(game)
        }
    }

    /// An arcade tile on the home grid: straight into that game, and back
    /// home (not to the arcade menu) when it is left.
    func openArcade(_ choice: PocketArcadeGame) {
        closeGame()
        let model = PocketArcadeViewModel()
        model.isDirect = true
        model.play(choice)
        arcade = model
        PhonePlayRecents.record("arcade:" + choice.rawValue)
        active = .arcade
    }

    /// The home card's Progress link: the Mind Gym, opened straight onto
    /// the Mind Score screen.
    func openMindScore() {
        closeGame()
        mindGym = NeuroPulseViewModel(startOnProgress: true)
        PhonePlayHaptics.tap()
        active = .mindGym
    }

    /// The app was away for this long (a call, a message): every running
    /// clock gets the time back.
    func absorbPause(_ seconds: TimeInterval) {
        guard seconds > 0.5 else { return }
        headsUp?.absorbPause(seconds)
        guessSong?.absorbPause(seconds)
        hotPotato?.absorbPause(seconds)
        daily?.absorbPause(seconds)
        arcade?.absorbPause(seconds)
    }

    /// Back to the Phone Play grid.
    func closeGame() {
        headsUp?.shutdown()
        guessSong?.shutdown()
        spy?.shutdown()
        alteredMemory?.shutdown()
        shelfOfDay?.shutdown()
        mafia?.shutdown()
        daily?.shutdown()
        truthOrDare?.shutdown()
        wouldYouRather?.shutdown()
        hotPotato?.shutdown()
        pointAt?.shutdown()
        wordOfDay?.shutdown()
        arcade?.shutdown()
        mindGym?.shutdown()
        headsUp = nil
        guessSong = nil
        spy = nil
        alteredMemory = nil
        shelfOfDay = nil
        kolamOfDay = nil
        ropes = nil
        mafia = nil
        daily = nil
        truthOrDare = nil
        wouldYouRather = nil
        hotPotato = nil
        pointAt = nil
        wordOfDay = nil
        arcade = nil
        mindGym = nil
        active = nil
    }

    #if DEBUG
    /// Straight to one screen, for CI's pictures (DemoState).
    func openDemo(_ name: String) {
        if name == "shelf" || name == "shelf-look" {
            open(.shelfOfDay)
            shelfOfDay?.lookSeconds = 600
            if name == "shelf-look" { shelfOfDay?.start() }
        } else if name.hasPrefix("kolam") {
            open(.kolamOfDay)
            guard let game = kolamOfDay else { return }
            switch name {
            case "kolam-lesson-2": game.play(.level(2))
            case "kolam-lesson-3": game.play(.level(3))
            case "kolam-done":     game.play(.level(3)); game.solve()
            case "kolam-level":    game.play(.level(28)); game.showHint()
            case "kolam-today":    game.play(.today)
            case "kolam-menu":
                for level in 1...12 { game.play(.level(level)); game.solve() }
                game.toMenu()
            default: game.play(.level(1))        // what a new player sees first
            }
        } else if name.hasPrefix("ropes") {
            open(.ropes)
            guard let game = ropes else { return }
            switch name {
            case "ropes-hint": game.play(24); game.solve(1); game.showHint()
            case "ropes-nailed": game.play(58)
            case "ropes-expert": game.play(98); game.solve(2)
            case "ropes-done": game.play(41); game.solve()
            case "ropes-menu":
                for level in 1...12 { game.play(level); game.solve() }
                game.toMenu()
            default: game.play(1)                // what a new player sees first
            }
        } else if name.hasPrefix("altered") {
            open(.alteredMemory)
            guard let game = alteredMemory else { return }
            game.names = ["Asha", "Ben", "Chloe", "Dev"]
            if name == "altered" { return }
            game.start()
            while game.stage == .reveal { game.nextReveal() }
            if name == "altered-question" { return }
            while game.stage == .questions { game.nextQuestion() }
            if name == "altered-result" { game.accuse(game.alteredIndex) }
        }
    }
    #endif

    /// Leaving Phone Play altogether.
    func shutdown() {
        closeGame()
        speech.reset()
        speech.deactivateSession()
    }
}
