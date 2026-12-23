import SwiftUI

// MARK: - Rumpo
//
// Rumpo is the app's own character: a pink fuzzy party monster. Every game
// on the home screen shows him doing that game. The pictures are 3D renders
// made by tools/rumpo_art (no outside artwork), so a new game gets a new
// pose instead of another icon.
//
// The look around him is deliberately quiet, so he carries the colour:
//   * one family of purples behind every card (RumpusScene),
//   * one accent, yellow, for the thing to tap next and nothing else,
//   * big titles and small facts, with little in between.

/// Pictures in Assets.xcassets/Rumpo. Raw values are the asset names.
enum RumpoArt: String, CaseIterable {
    case hero           = "rumpo-hero"
    case headsUp        = "rumpo-headsUp"
    case guessSong      = "rumpo-guessSong"
    case truthOrDare    = "rumpo-truthOrDare"
    case wouldYouRather = "rumpo-wouldYouRather"
    case spy            = "rumpo-spy"
    case mafia          = "rumpo-mafia"
    case hotPotato      = "rumpo-hotPotato"
    case pointAt        = "rumpo-pointAt"
    case roadTrip       = "rumpo-roadTrip"
    case tv             = "rumpo-tv"
    case lights         = "rumpo-lights"
    case rush           = "rumpo-rush"
    case twenty48       = "rumpo-twenty48"

    /// Decorative everywhere: the card around it already says the name.
    var image: Image { Image(decorative: rawValue) }
}

extension PhonePlayGame {
    /// Rumpo playing this game. The daily games live on the Today card,
    /// which has no picture.
    var art: RumpoArt? {
        switch self {
        case .headsUp:        return .headsUp
        case .guessSong:      return .guessSong
        case .truthOrDare:    return .truthOrDare
        case .wouldYouRather: return .wouldYouRather
        case .spy:            return .spy
        case .mafia:          return .mafia
        case .hotPotato:      return .hotPotato
        case .pointAt:        return .pointAt
        case .daily, .wordOfDay, .arcade, .mindGym: return nil
        }
    }
}

extension PocketArcadeGame {
    var art: RumpoArt {
        switch self {
        case .lights:   return .lights
        case .rush:     return .rush
        case .twenty48: return .twenty48
        }
    }
}

// MARK: - Shared look

enum RumpusLook {
    /// The one accent. If it is yellow, it is the thing to tap next or
    /// something you have earned.
    static let accent = PhonePlayDesign.yellow
    /// Text and icons on top of the accent.
    static let ink = Color(hex: "22103F")

    static let sceneTop    = Color(hex: "5A2BC9")
    static let sceneBottom = Color(hex: "2A1163")
    static let sceneGlow   = Color(hex: "8A5CFF")
}

/// The purple stage behind every picture: a soft light behind the
/// character, darker where the words sit.
struct RumpusScene: View {
    var radius: CGFloat = PhonePlayDesign.cardRadius

    var body: some View {
        RoundedRectangle(cornerRadius: radius, style: .continuous)
            .fill(LinearGradient(colors: [RumpusLook.sceneTop, RumpusLook.sceneBottom],
                                 startPoint: .top, endPoint: .bottom))
            .overlay(
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .fill(RadialGradient(colors: [RumpusLook.sceneGlow.opacity(0.55), Color.clear],
                                         center: UnitPoint(x: 0.5, y: 0.32),
                                         startRadius: 4, endRadius: 150))
            )
            .overlay(
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .strokeBorder(Color.white.opacity(0.12), lineWidth: 1)
            )
    }
}

/// A section heading in normal case, big enough to find while scrolling.
struct RumpusSectionTitle: View {
    let text: String

    var body: some View {
        Text(text)
            .font(.scaled(size: 24, weight: .black, design: .rounded))
            .foregroundStyle(Color.white)
            .frame(maxWidth: .infinity, alignment: .leading)
            .accessibilityAddTraits(.isHeader)
    }
}

/// The yellow button. One per screen: it is the answer to "what now?".
struct RumpusPrimaryButton: View {
    let title: String
    let symbol: String
    let action: () -> Void

    var body: some View {
        Button {
            PhonePlayHaptics.thump()
            action()
        } label: {
            HStack(spacing: 10) {
                Image(systemName: symbol)
                    .font(.scaled(size: 18, weight: .black, design: .rounded))
                Text(title)
                    .font(.scaled(size: 20, weight: .black, design: .rounded))
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
            }
            .foregroundStyle(RumpusLook.ink)
            .frame(maxWidth: .infinity, minHeight: 58)
            .padding(.horizontal, 16)
            .background(Capsule().fill(RumpusLook.accent))
            .shadow(color: RumpusLook.accent.opacity(0.35), radius: 16, y: 6)
        }
        .buttonStyle(PhonePlayPressStyle())
    }
}

/// A small yellow or quiet tag in a card's corner.
struct RumpusTag: View {
    let text: String
    var loud: Bool = true

    var body: some View {
        Text(text)
            .font(.scaled(size: 11, weight: .heavy, design: .rounded))
            .foregroundStyle(loud ? RumpusLook.ink : Color.white)
            .lineLimit(1)
            .minimumScaleFactor(0.7)
            .padding(.horizontal, 9)
            .padding(.vertical, 5)
            .background(Capsule().fill(loud ? RumpusLook.accent : Color.black.opacity(0.35)))
    }
}
