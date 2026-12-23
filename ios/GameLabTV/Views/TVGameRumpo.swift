import SwiftUI

extension GameID {
    /// Rumpo playing this game, on its card, in the banner and in the lobby.
    /// Games that play alike share a pose. No `default:`, so a new game has
    /// to choose one.
    var rumpo: RumpoArt {
        switch self {
        case .trivia, .npat, .lastTap, .brainBattle, .kbc, .simonSays, .digitGuess:
            return .quiz
        case .poker, .teenPatti, .memory:
            return .cards
        case .snakeLadder, .ludo, .neonSnake:
            return .dice
        case .rajaMantri, .chess:
            return .crown
        case .heist, .heistEscape:
            return .loot
        case .speedSculptor, .brickBreaker:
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
        case .cipherGrid, .oddOneOut:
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

/// The party behind the top of the game list: Rumpus purple, lights,
/// balloons and falling paper, fading into the dark the cards sit on.
struct TVPartyBackdrop: View {
    var body: some View {
        ZStack(alignment: .top) {
            RumpusLook.night
            RumpoView(art: .stage)
                .overlay {
                    LinearGradient(stops: [.init(color: RumpusLook.night.opacity(0), location: 0.35),
                                           .init(color: RumpusLook.night, location: 1)],
                                   startPoint: .top, endPoint: .bottom)
                }
        }
        .ignoresSafeArea()
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}
