import SwiftUI

// MARK: - Home screen pieces
//
// The app's home is the Phone Play grid (PhonePlayHomeView); these are the
// bits on top of it: today's pick with Rumpo behind it, the wordmark bar
// with the profile chip, the "Play on TV" card that opens the join sheet,
// and the "Back to your TV game" banner.

/// Today's pick: Rumpo's party, one game, one yellow button. The words
/// sit below his face and push down as text grows, never over it.
struct PhoneHomeHero: View {
    let game: PhonePlayGame
    let appeared: Bool
    let onStats: () -> Void
    let onPlay: () -> Void
    let onAnother: () -> Void

    @State private var cheers: Int = 0

    /// The picture's height, and how far it reaches up behind the clock.
    private let pictureHeight: CGFloat = 470
    private let underClock: CGFloat = 64

    var body: some View {
        VStack(spacing: 0) {
            PhoneHomeTopBar(onStats: onStats)
            // Tap Rumpo and he jumps.
            Color.clear
                .frame(height: 252)
                .contentShape(Rectangle())
                .onTapGesture(perform: cheer)
                .accessibilityHidden(true)
            words
                .padding(.horizontal, 20)
        }
        .frame(maxWidth: .infinity)
        .background(alignment: .top) {
            RumpoView(art: .party, cheers: cheers, contentMode: .fill)
                .frame(height: pictureHeight)
                .frame(minWidth: 0, maxWidth: .infinity)
                .clipped()
                .overlay(
                    LinearGradient(stops: [
                        .init(color: PhonePlayDesign.bg.opacity(0), location: 0.52),
                        .init(color: PhonePlayDesign.bg.opacity(0.85), location: 0.82),
                        .init(color: PhonePlayDesign.bg, location: 1),
                    ], startPoint: .top, endPoint: .bottom)
                )
                // The party trails the words as you scroll, and stretches
                // instead of tearing away when you pull down.
                .visualEffect { [underClock, pictureHeight] content, space in
                    let top = space.frame(in: .scrollView).minY + underClock
                    let pull = max(0, top)
                    return content
                        .scaleEffect(1 + pull / pictureHeight, anchor: .bottom)
                        .offset(y: RumpusMotion.reduce ? 0 : min(0, top) * -0.35)
                }
                .offset(y: -underClock)
        }
    }

    private func cheer() {
        PhonePlayHaptics.thump()
        cheers += 1
    }

    private var words: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("TODAY'S PICK")
                .font(.scaled(size: 13, weight: .heavy, design: .rounded))
                .tracking(2)
                .foregroundStyle(RumpusLook.accent)
            Text(game.title)
                .font(.scaled(size: 42, weight: .black, design: .rounded))
                .foregroundStyle(Color.white)
                .lineLimit(2)
                .minimumScaleFactor(0.5)
                .fixedSize(horizontal: false, vertical: true)
                .id(game.id)
                .transition(.asymmetric(insertion: .move(edge: .trailing).combined(with: .opacity),
                                        removal: .opacity))
            Text(game.blurb)
                .font(.scaled(size: 16, weight: .semibold, design: .rounded))
                .foregroundStyle(Color.white.opacity(0.85))
                .fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 12) {
                RumpusPrimaryButton(title: "Play now", symbol: "play.fill", action: onPlay)
                    .accessibilityLabel("Play \(game.title)")
                Button {
                    cheers += 1
                    onAnother()
                } label: {
                    Image(systemName: "shuffle")
                        .symbolEffect(.bounce, value: cheers)
                        .font(.scaled(size: 19, weight: .black, design: .rounded))
                        .foregroundStyle(Color.white)
                        .frame(width: 58, height: 58)
                        .background {
                            RumpusGlassBackground(shape: Circle()) {
                                Circle().fill(Color.white.opacity(0.14))
                            }
                        }
                }
                .buttonStyle(PhonePlayPressStyle())
                .accessibilityLabel("Pick another game")
            }
            .padding(.top, 12)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .opacity(appeared ? 1 : 0)
        .offset(y: appeared ? 0 : 18)
    }
}

/// Wordmark and server dot on the left, profile chip on the right.
struct PhoneHomeTopBar: View {
    /// Opens streaks, bests and the small print (PhoneStatsSheet).
    var onStats: (() -> Void)? = nil
    @ObservedObject private var socket = GameSocketManager.shared

    var body: some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Rumpus")
                    .font(.scaled(size: 28, weight: .black, design: .rounded))
                    .foregroundStyle(Color.white)
                HStack(spacing: 5) {
                    Circle()
                        .fill(socket.isConnected ? PhonePlayDesign.green : Color.white.opacity(0.5))
                        .frame(width: 6, height: 6)
                    Text(socket.isConnected ? "TV server online" : "Phone games work offline")
                        .font(.scaled(size: 11, weight: .bold, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.75))
                }
            }
            Spacer(minLength: 8)
            if let onStats {
                Button {
                    PhonePlayHaptics.tap()
                    onStats()
                } label: {
                    Image(systemName: "chart.bar.fill")
                        .font(.scaled(size: 15, weight: .bold, design: .rounded))
                        .foregroundStyle(Color.white)
                        .frame(width: 38, height: 38)
                        .background {
                            RumpusGlassBackground(shape: Circle()) {
                                Circle().fill(Color.black.opacity(0.28))
                            }
                        }
                }
                .buttonStyle(PhonePlayPressStyle())
                .accessibilityLabel("Your stats")
            }
            ProfileChipButton()
        }
        .padding(.horizontal, 20)
        .padding(.top, 8)
        .padding(.bottom, 8)
    }
}

/// The way into a TV room, right under today's pick. Its picture is a
/// cheerful TV; it stays off the accent colour, which belongs to the pick.
struct PhoneHomeTVEntry: View {
    let appeared: Bool
    let action: () -> Void

    var body: some View {
        PhoneWideArtCard(art: .tv,
                         title: "Play on TV",
                         detail: "Join a room with a code or QR",
                         action: action)
            .scaleEffect(appeared ? 1 : 0.96)
            .opacity(appeared ? 1 : 0)
            .animation(PhonePlayDesign.pop, value: appeared)
    }
}

/// "Back to your TV game": offered when the app went away while seated
/// in a TV room. Rejoins the same seat (the server re-attaches this
/// device's player id).
struct PhoneHomeResumeBanner: View {
    let code: String
    let onResume: () -> Void
    let onDismiss: () -> Void

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: "arrow.uturn.backward.circle.fill")
                .font(.scaled(size: 30, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white)
                .phonePlayIdle(scale: 0.06, duration: 0.9)
            VStack(alignment: .leading, spacing: 2) {
                Text("Back to your TV game")
                    .font(.scaled(size: 17, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white)
                Text("Room \(code)")
                    .font(.scaled(size: 13, weight: .bold, design: .monospaced))
                    .foregroundStyle(Color.white.opacity(0.8))
            }
            Spacer(minLength: 4)
            Button {
                PhonePlayHaptics.tap()
                onResume()
            } label: {
                Text("Rejoin")
                    .font(.scaled(size: 15, weight: .heavy, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.green)
                    .padding(.horizontal, 14)
                    .padding(.vertical, 9)
                    .background(Capsule().fill(Color.white))
            }
            .buttonStyle(PhonePlayPressStyle())
            Button {
                PhonePlayHaptics.tap()
                onDismiss()
            } label: {
                Image(systemName: "xmark")
                    .font(.scaled(size: 12, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.7))
                    .frame(width: 28, height: 28)
                    .background(Circle().fill(Color.black.opacity(0.2)))
            }
            .buttonStyle(PhonePlayPressStyle())
            .accessibilityLabel("Dismiss")
        }
        .padding(14)
        .background(
            RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                .fill(PhonePlayDesign.gradient([PhonePlayDesign.green.opacity(0.85), PhonePlayDesign.cyan.opacity(0.7)]))
        )
        .shadow(color: PhonePlayDesign.green.opacity(0.3), radius: 12, y: 6)
    }
}
