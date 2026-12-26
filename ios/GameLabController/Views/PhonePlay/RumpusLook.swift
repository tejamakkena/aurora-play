import SwiftUI

// MARK: - Rumpo
//
// Rumpo is the app's own character: a pink fuzzy party monster. Every game
// on the home screen shows him playing that game, moving (RumpoView). He is
// made by tools/rumpo_art (no outside artwork), so a new game gets a new
// pose instead of another icon.
//
// The look around him is deliberately quiet, so he carries the colour:
//   * one family of purples behind every card (RumpusScene),
//   * one accent, yellow, for the thing to tap next and nothing else,
//   * big titles and small facts, with little in between.

extension PhonePlayGame {
    /// Rumpo playing this game. The daily games live on the Today card,
    /// which has no picture.
    var art: RumpoArt? {
        switch self {
        case .headsUp:        return .headsUp
        case .guessSong:      return .guessSong
        case .truthOrDare:    return .truthOrDare
        case .wouldYouRather: return .wouldYouRather
        case .spy, .alteredMemory: return .spy
        case .mafia:          return .mafia
        case .hotPotato:      return .hotPotato
        case .pointAt:        return .pointAt
        case .daily, .wordOfDay, .arcade, .mindGym, .shelfOfDay, .kolamOfDay, .ropes: return nil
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

// MARK: - The phone's pieces of the shared look (RumpusLook, RumpusScene)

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
            .overlay(RumpusSheen().clipShape(Capsule()))
            .shadow(color: RumpusLook.accent.opacity(0.35), radius: 16, y: 6)
        }
        .buttonStyle(PhonePlayPressStyle())
    }
}

/// A band of light that crosses the main button every few seconds.
struct RumpusSheen: View {
    @State private var crossed = false

    var body: some View {
        GeometryReader { space in
            LinearGradient(colors: [Color.white.opacity(0), Color.white.opacity(0.55), Color.white.opacity(0)],
                           startPoint: .leading, endPoint: .trailing)
                .frame(width: 70, height: space.size.height * 2)
                .rotationEffect(.degrees(20))
                .position(x: crossed ? space.size.width + 90 : -90, y: space.size.height / 2)
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
        .onAppear {
            guard !RumpusMotion.reduce else { return }
            withAnimation(.easeInOut(duration: 0.9).delay(2.6).repeatForever(autoreverses: false)) {
                crossed = true
            }
        }
    }
}

extension View {
    /// Cards rise and settle as they scroll on, and sink a little as they
    /// scroll off.
    func rumpusScrollPop() -> some View {
        scrollTransition(.interactive(timingCurve: .easeOut), axis: .vertical) { content, phase in
            content
                .scaleEffect(phase.isIdentity || RumpusMotion.reduce ? 1 : 0.9)
                .opacity(phase.isIdentity || RumpusMotion.reduce ? 1 : 0.55)
                .offset(y: RumpusMotion.reduce ? 0 : max(0, phase.value) * 26)
        }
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
