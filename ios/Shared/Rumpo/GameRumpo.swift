import SwiftUI

// Which Rumpo belongs to which game, on the TV and on the phone.

extension GameID {
    /// Rumpo playing this game, on its card, in the banner and in the lobby.
    /// Games that play alike share a pose. No `default:`, so a new game has
    /// to choose one.
    var rumpo: RumpoArt {
        switch self {
        case .trivia, .npat, .lastTap, .brainBattle, .kbc, .simonSays, .digitGuess, .knotAlone:
            return .quiz
        case .poker, .teenPatti, .memory:
            return .cards
        case .snakeLadder, .ludo, .neonSnake:
            return .dice
        case .rajaMantri, .chess:
            return .crown
        case .heist, .heistEscape:
            return .loot
        case .speedSculptor, .brickBreaker, .sharedKolam:
            return .paint
        case .roulette, .connectFour, .stockPanic, .carrom:
            return .chips
        case .sealedAuction:
            return .gavel
        case .defuse, .hotGrid:
            return .bomb
        case .battleship:
            return .boat
        case .tambola, .pong, .airHockey:
            return .balls
        case .mafia, .bluffIt, .hostLies:
            return .mafia
        case .cipherGrid, .oddOneOut, .alteredMemory:
            return .spy
        case .twentyQuestions, .bollywoodCharades, .emojiMovie:
            return .headsUp
        case .wouldRather, .mindMeld, .wavelength:
            return .wouldYouRather
        case .herd, .mostLikelyTo:
            return .pointAt
        case .hotTakes:
            return .hotPotato
        case .guessTheSong, .antakshari:
            return .guessSong
        case .truthOrDare, .neverHaveIEver:
            return .truthOrDare
        case .atlas, .storyChain:
            return .roadTrip
        case .blastRunners:
            return .rush
        case .twenty48:
            return .twenty48
        }
    }
}

// MARK: - Which Rumpo this screen shows

private struct SceneRumpoKey: EnvironmentKey {
    static let defaultValue: RumpoArt? = nil
}

extension EnvironmentValues {
    /// Set once at the top of a game's screens on the phone, so headers,
    /// waiting screens and secret cards all show the same Rumpo without
    /// every view passing him along.
    var sceneRumpo: RumpoArt? {
        get { self[SceneRumpoKey.self] }
        set { self[SceneRumpoKey.self] = newValue }
    }
}
