import SwiftUI

// The look around Rumpo that the iPhone and Apple TV apps share.

enum RumpusLook {
    /// The one accent. If it is yellow, it is the thing to tap next or
    /// something you have earned.
    static let accent = Color(hex: "FFC531")
    /// Text and icons on top of the accent.
    static let ink = Color(hex: "22103F")

    static let sceneTop    = Color(hex: "5A2BC9")
    static let sceneBottom = Color(hex: "2A1163")
    static let sceneGlow   = Color(hex: "8A5CFF")
    /// What a scene fades into: the background under the cards.
    static let night       = Color(hex: "120A2B")
}

/// The purple stage behind every picture: a soft light behind the
/// character, darker where the words sit.
struct RumpusScene: View {
    var radius: CGFloat = 24
    /// How far the light behind the character reaches.
    var glow: CGFloat = 150

    var body: some View {
        RoundedRectangle(cornerRadius: radius, style: .continuous)
            .fill(LinearGradient(colors: [RumpusLook.sceneTop, RumpusLook.sceneBottom],
                                 startPoint: .top, endPoint: .bottom))
            .overlay(
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .fill(RadialGradient(colors: [RumpusLook.sceneGlow.opacity(0.55), Color.clear],
                                         center: UnitPoint(x: 0.5, y: 0.32),
                                         startRadius: 4, endRadius: glow))
            )
            .overlay(
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .strokeBorder(Color.white.opacity(0.12), lineWidth: 1)
            )
    }
}
