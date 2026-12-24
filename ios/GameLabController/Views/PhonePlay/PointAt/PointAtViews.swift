import SwiftUI

// MARK: - Point at Them screens

private enum PointAtStyle {
    static let colors: [Color] = [PhonePlayDesign.pink, PhonePlayDesign.orange]
}

struct PointAtRootView: View {
    @ObservedObject var game: PointAtViewModel
    let onExit: () -> Void

    var body: some View {
        ZStack {
            RumpusStage()
            switch game.stage {
            case .setup:
                PointAtSetupView(game: game, onExit: onExit)
                    .transition(.opacity)
            case .prompt, .counting, .pointed:
                PointAtPlayView(game: game)
                    .transition(.move(edge: .trailing).combined(with: .opacity))
            }
        }
        .environment(\.sceneRumpo, .pointAt)
        .animation(PhonePlayDesign.smooth, value: game.stage == .setup)
    }
}

// MARK: Setup

private struct PointAtSetupView: View {
    @ObservedObject var game: PointAtViewModel
    let onExit: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            PhonePlayTopBar(title: "", backTitle: "Games", onBack: onExit)
            ScrollView {
                VStack(spacing: 22) {
                    RumpusGameIntro(title: "Point at Them",
                                    line: "Who is most likely to? On three, everyone points at once.")

                    VStack(spacing: 10) {
                        PhonePlaySectionLabel(text: "Who is playing?")
                        HStack(spacing: 10) {
                            ForEach(TruthDareLevel.allCases) { level in
                                PhonePlayChip(title: level.title, subtitle: level.subtitle,
                                              selected: game.level == level,
                                              colors: PointAtStyle.colors) {
                                    game.setLevel(level)
                                }
                            }
                        }
                    }

                    Text("\(game.poolCount) prompts ready. No names to type, nothing to pass round.")
                        .font(.scaled(size: 13, weight: .bold, design: .rounded))
                        .foregroundStyle(PhonePlayDesign.text3)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                .padding(.horizontal, 22)
                .padding(.bottom, 30)
            }
            .rumpusPinned {
                PhonePlayBigButton(title: "Start", symbol: "play.fill", colors: PointAtStyle.colors) {
                    game.start()
                }
            }
        }
    }
}

// MARK: Play

private struct PointAtPlayView: View {
    @ObservedObject var game: PointAtViewModel

    var body: some View {
        VStack(spacing: 0) {
            PhonePlayTopBar(title: "Point at Them", backTitle: "Setup", onBack: game.backToSetup)

            Spacer(minLength: 8)

            // The prompt is big enough to read from across a table.
            Text(game.prompt)
                .font(.scaled(size: 34, weight: .black, design: .rounded))
                .foregroundStyle(Color.white)
                .multilineTextAlignment(.center)
                .minimumScaleFactor(0.6)
                .padding(.horizontal, 24)
                .id(game.prompt)
                .transition(.asymmetric(insertion: .move(edge: .trailing).combined(with: .opacity),
                                        removal: .opacity))

            Spacer(minLength: 8)

            middle
                .frame(height: 180)
                .padding(.horizontal, 24)

            footer
                .padding(.horizontal, 20)
                .padding(.top, 14)
                .padding(.bottom, 16)
        }
        .animation(PhonePlayDesign.smooth, value: game.prompt)
        .animation(PhonePlayDesign.pop, value: game.stage == .pointed)
    }

    @ViewBuilder
    private var middle: some View {
        switch game.stage {
        case .counting:
            Text(game.count > 0 ? "\(game.count)" : "Point!")
                .font(.scaled(size: 120, weight: .black, design: .rounded))
                .foregroundStyle(PhonePlayDesign.gradient(PointAtStyle.colors))
                .id(game.count)
                .transition(.scale(scale: 1.6).combined(with: .opacity))
        case .pointed:
            VStack(spacing: 10) {
                Text("POINT!")
                    .font(.scaled(size: 52, weight: .black, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.gradient(PointAtStyle.colors))
                Text("Most fingers on you? " + game.follow)
                    .font(.scaled(size: 18, weight: .heavy, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text2)
                    .multilineTextAlignment(.center)
            }
        default:
            Text("Everyone ready? Pick someone in your head.")
                .font(.scaled(size: 16, weight: .semibold, design: .rounded))
                .foregroundStyle(PhonePlayDesign.text3)
                .multilineTextAlignment(.center)
        }
    }

    @ViewBuilder
    private var footer: some View {
        switch game.stage {
        case .pointed:
            PhonePlayBigButton(title: "Next one", symbol: "arrow.right", colors: PointAtStyle.colors) {
                game.next()
            }
        case .counting:
            Color.clear.frame(height: 56)
        default:
            PhonePlayBigButton(title: "Ready, 3 2 1", symbol: "hand.point.up.left.fill",
                               colors: PointAtStyle.colors) {
                game.ready()
            }
        }
    }
}
