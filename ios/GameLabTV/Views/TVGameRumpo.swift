import SwiftUI

// Which Rumpo plays which game: Shared/Rumpo/GameRumpo.swift.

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
