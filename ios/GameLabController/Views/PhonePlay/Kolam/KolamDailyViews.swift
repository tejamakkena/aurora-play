import SwiftUI

// MARK: - Today's kolam: screens

private let kolamColors: [Color] = [PhonePlayDesign.pink, PhonePlayDesign.orange]

struct KolamDailyRootView: View {
    @ObservedObject var game: KolamDailyViewModel
    let onExit: () -> Void

    var body: some View {
        ZStack {
            RumpusStage()
            VStack(spacing: 0) {
                PhonePlayTopBar(title: game.stage == .play ? "Go \(game.goes)" : "",
                                backTitle: "Games", onBack: onExit)
                screen
            }
        }
        .environment(\.sceneRumpo, .paint)
        .animation(PhonePlayDesign.smooth, value: game.stage)
    }

    @ViewBuilder
    private var screen: some View {
        switch game.stage {
        case .intro:         intro
        case .play, .joined: board
        case .done:          done
        }
    }

    private var pattern: some View {
        KolamView(n: game.puzzle.n, knots: game.knots, colours: game.colours,
                  letters: game.puzzle.letters, mine: Set(game.letters),
                  onTurn: game.stage == .play ? { game.turn($0) } : nil)
    }

    private var intro: some View {
        ScrollView {
            VStack(spacing: 22) {
                RumpusGameIntro(title: "Today's kolam",
                                line: "A pattern drawn round dots, tangled into \(game.threads) threads. Join them into one.")
                PhonePlayHowToCard(steps: [
                    "Tap a letter to turn its knots, on both sides at once.",
                    "Where two colours pass a knot, turning it can join them.",
                    "You have \(game.turns) turns. Run out and it springs back for another go.",
                ], accent: PhonePlayDesign.orange)
            }
            .padding(.horizontal, 22)
            .padding(.bottom, 30)
        }
        .rumpusPinned {
            PhonePlayBigButton(title: "Start", symbol: "circle.grid.3x3.fill", colors: kolamColors) {
                game.start()
            }
        }
    }

    private var line: String {
        if game.stage == .joined { return "One thread" }
        return game.sprang ? "Out of turns, so it sprang back" : "Join every thread into one"
    }

    private var board: some View {
        ScrollView {
            VStack(spacing: 14) {
                Text(line)
                    .font(.scaled(size: 24, weight: .black, design: .rounded))
                    .foregroundStyle(game.stage == .joined ? RumpusLook.accent : Color.white)
                    .multilineTextAlignment(.center)
                KolamCounts(threads: game.threads, turnsLeft: game.turnsLeft)
                pattern
                if game.stage == .play {
                    KolamLetterButtons(letters: game.letters, enabled: true) { game.turn($0) }
                    Button {
                        game.startAgain()
                    } label: {
                        Label("Start again", systemImage: "arrow.counterclockwise")
                            .font(.scaled(size: 16, weight: .bold, design: .rounded))
                            .foregroundStyle(Color.white)
                            .padding(.vertical, 10)
                    }
                    .disabled(!game.canStartAgain)
                    .opacity(game.canStartAgain ? 1 : 0.4)
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 12)
        }
        .rumpusPinned {
            if game.stage == .joined {
                PhonePlayBigButton(title: "See how you did", symbol: "arrow.right", colors: kolamColors) {
                    game.finish()
                }
            }
        }
    }

    private var done: some View {
        ScrollView {
            VStack(spacing: 18) {
                pattern
                    .padding(.horizontal, 40)
                Text(KolamDailyStore.said(game.goes))
                    .font(.scaled(size: 52, weight: .black, design: .rounded))
                    .foregroundStyle(RumpusLook.accent)
                Text(game.streak > 1 ? "\(game.streak) days in a row. Missing one day won't break it."
                                     : "A new pattern tomorrow. They get harder towards Sunday.")
                    .font(.scaled(size: 16, weight: .semibold, design: .rounded))
                    .foregroundStyle(Color.white)
                    .multilineTextAlignment(.center)
                ShareLink(item: game.shareText) {
                    Label("Share", systemImage: "square.and.arrow.up")
                        .font(.scaled(size: 17, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white)
                        .padding(.vertical, 12)
                }
            }
            .padding(.horizontal, 22)
            .padding(.vertical, 12)
        }
        .rumpusPinned {
            PhonePlayBigButton(title: "Back to games", symbol: "house.fill", colors: kolamColors,
                               action: onExit)
        }
    }
}
