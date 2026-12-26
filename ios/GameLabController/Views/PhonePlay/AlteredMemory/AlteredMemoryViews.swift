import SwiftUI

// MARK: - Altered Memory on one phone: screens

private let alteredColors: [Color] = [PhonePlayDesign.indigo, PhonePlayDesign.cyan]

struct AlteredMemoryRootView: View {
    @ObservedObject var game: AlteredMemoryViewModel
    let onExit: () -> Void
    /// Opens the daily shelf, for one player.
    let onSolo: () -> Void

    var body: some View {
        ZStack {
            RumpusStage()
            switch game.stage {
            case .setup:
                AlteredSetupView(game: game, onExit: onExit, onSolo: onSolo)
                    .transition(.opacity)
            case .reveal:
                AlteredPassView(game: game)
                    .transition(.move(edge: .trailing).combined(with: .opacity))
            case .questions:
                AlteredQuestionsView(game: game)
                    .transition(.opacity)
            case .accuse:
                AlteredAccuseView(game: game)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            case .result:
                AlteredResultView(game: game)
                    .transition(.scale(scale: 0.9).combined(with: .opacity))
            }
        }
        .environment(\.sceneRumpo, .spy)
        .animation(PhonePlayDesign.smooth, value: game.stage)
    }
}

// MARK: - Setup

private struct AlteredSetupView: View {
    @ObservedObject var game: AlteredMemoryViewModel
    let onExit: () -> Void
    let onSolo: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            PhonePlayTopBar(title: "", backTitle: "Games", onBack: onExit)
            ScrollView {
                VStack(spacing: 22) {
                    RumpusGameIntro(title: "Altered Memory",
                                    line: "One of you remembers it wrong and has no idea. It could be you.")

                    PhonePlayNamesEditor(names: $game.names, range: game.playerRange,
                                         accent: PhonePlayDesign.cyan)

                    PhonePlayHowToCard(steps: [
                        "Pass the phone round. Each player looks at a shelf of things for \(game.lookSeconds) seconds.",
                        "One player's shelf has two details changed. Nobody is told who, not even them.",
                        "Answer four questions out loud, all together on three.",
                        "Argue about who is remembering it wrong, then accuse somebody: right scores 1 each, wrong scores 2 for the altered player.",
                        "Think it was you? Own up. If you are right you score 3.",
                    ], accent: PhonePlayDesign.cyan)

                    PhonePlayGhostButton(title: "On your own? Play today's shelf", symbol: "person.fill",
                                         action: onSolo)
                }
                .padding(.horizontal, 22)
                .padding(.bottom, 30)
            }
            .scrollDismissesKeyboard(.interactively)
            .rumpusPinned {
                PhonePlayBigButton(title: game.canStart ? "Start" : "Add at least 3 names",
                                   symbol: "eye.fill", colors: alteredColors, enabled: game.canStart) {
                    game.start()
                }
            }
        }
    }
}

// MARK: - Passing the phone round

private struct AlteredPassView: View {
    @ObservedObject var game: AlteredMemoryViewModel

    var body: some View {
        VStack(spacing: 0) {
            PhonePlayTopBar(title: "Altered Memory", backTitle: "Setup", onBack: game.editPlayers)
            AlteredTurnView(name: game.name(game.revealIndex), index: game.revealIndex,
                            total: game.names.count, items: game.items(for: game.revealIndex),
                            cols: game.cols, seconds: game.lookSeconds, onDone: game.nextReveal)
                .id(game.revealIndex)
                .transition(.asymmetric(insertion: .move(edge: .trailing).combined(with: .opacity),
                                        removal: .move(edge: .leading).combined(with: .opacity)))
        }
        .animation(PhonePlayDesign.smooth, value: game.revealIndex)
    }
}

/// One player's turn: take the phone, look, and it hides itself.
private struct AlteredTurnView: View {
    let name: String
    let index: Int
    let total: Int
    let items: [MemoryItem]
    let cols: Int
    let seconds: Int
    let onDone: () -> Void

    private enum Step { case take, look, hidden }
    @State private var step: Step = .take

    var body: some View {
        VStack(spacing: 22) {
            Text("PLAYER \(index + 1) OF \(total)")
                .font(.scaled(size: 13, weight: .heavy, design: .rounded))
                .tracking(2)
                .foregroundStyle(PhonePlayDesign.text3)
            Spacer(minLength: 0)
            switch step {
            case .take:
                RumpoView(art: .spy)
                    .frame(maxHeight: 210)
                title(name, line: "Take the phone and turn it away from everyone.")
            case .look:
                MemoryLookView(items: items, cols: cols, seconds: seconds) { step = .hidden }
            case .hidden:
                Image(systemName: "eye.slash.fill")
                    .font(.scaled(size: 64, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.white)
                title("Keep it to yourself", line: index + 1 < total ? "Now hand the phone on."
                                                                    : "Put the phone where everyone can see it.")
            }
            Spacer(minLength: 0)
            if step == .take {
                PhonePlayBigButton(title: "I am \(name), show me", symbol: "eye.fill", colors: alteredColors) {
                    step = .look
                }
            } else if step == .hidden {
                PhonePlayBigButton(title: index + 1 < total ? "Next player" : "Ask the questions",
                                   symbol: "arrow.right", colors: alteredColors, action: onDone)
            }
        }
        .padding(.horizontal, 22)
        .padding(.bottom, 22)
        .animation(PhonePlayDesign.pop, value: step)
    }

    private func title(_ text: String, line: String) -> some View {
        VStack(spacing: 8) {
            Text(text)
                .font(.scaled(size: 38, weight: .black, design: .rounded))
                .foregroundStyle(Color.white)
                .lineLimit(2)
                .minimumScaleFactor(0.5)
            Text(line)
                .font(.scaled(size: 17, weight: .semibold, design: .rounded))
                .foregroundStyle(PhonePlayDesign.text2)
        }
        .multilineTextAlignment(.center)
    }
}

/// The shelf with its seconds running down; calls `onEnd` when they are gone.
struct MemoryLookView: View {
    let items: [MemoryItem]
    let cols: Int
    let seconds: Int
    let onEnd: () -> Void

    @State private var left: Int

    init(items: [MemoryItem], cols: Int, seconds: Int, onEnd: @escaping () -> Void) {
        self.items = items
        self.cols = cols
        self.seconds = seconds
        self.onEnd = onEnd
        _left = State(initialValue: seconds)
    }

    var body: some View {
        VStack(spacing: 18) {
            HStack(spacing: 14) {
                Text("Remember this shelf")
                    .font(.scaled(size: 24, weight: .black, design: .rounded))
                    .foregroundStyle(Color.white)
                ControllerTimerChip(secondsLeft: max(1, left))
            }
            MemoryShelfView(items: items, cols: cols)
        }
        .task {
            while left > 0 {
                try? await Task.sleep(nanoseconds: 1_000_000_000)
                if Task.isCancelled { return }
                left -= 1
            }
            onEnd()
        }
    }
}

// MARK: - Questions

private struct AlteredQuestionsView: View {
    @ObservedObject var game: AlteredMemoryViewModel

    var body: some View {
        VStack(spacing: 0) {
            PhonePlayTopBar(title: "Question \(game.questionIndex + 1) of \(game.questions.count)",
                            backTitle: "Setup", onBack: game.editPlayers)
            ScrollView {
                if let question = game.question {
                    VStack(spacing: 20) {
                        AlteredQuestionTitle(text: question.text, thing: question.thing)
                        LazyVGrid(columns: [GridItem(.flexible(), spacing: 10), GridItem(.flexible(), spacing: 10)],
                                  spacing: 10) {
                            ForEach(question.options) { option in
                                AlteredOptionLabel(option: option)
                            }
                        }
                        Text("Count to three, then everyone says their answer at once.")
                            .font(.scaled(size: 17, weight: .bold, design: .rounded))
                            .foregroundStyle(PhonePlayDesign.text2)
                            .multilineTextAlignment(.center)
                    }
                    .padding(.horizontal, 22)
                    .padding(.vertical, 16)
                    .id(game.questionIndex)
                    .transition(.opacity)
                }
            }
            .rumpusPinned {
                PhonePlayBigButton(title: game.questionIndex + 1 < game.questions.count ? "Next question"
                                                                                        : "Whose was altered?",
                                   symbol: "arrow.right", colors: alteredColors) {
                    game.nextQuestion()
                }
            }
        }
        .animation(PhonePlayDesign.pop, value: game.questionIndex)
    }
}

// MARK: - Accuse or own up

private struct AlteredAccuseView: View {
    @ObservedObject var game: AlteredMemoryViewModel

    @State private var owningUp: Bool = false
    @State private var pending: Int? = nil

    var body: some View {
        VStack(spacing: 0) {
            PhonePlayTopBar(title: "Altered Memory", backTitle: "Setup", onBack: game.editPlayers)
            ScrollView {
                VStack(spacing: 16) {
                    Text(owningUp ? "Who is owning up?" : "Whose shelf was altered?")
                        .font(.scaled(size: 30, weight: .black, design: .rounded))
                        .foregroundStyle(Color.white)
                    Text(owningUp ? "Only tap your own name. Right scores you 3."
                                  : "Agree as a group, or own up if you think it was you.")
                        .font(.scaled(size: 16, weight: .semibold, design: .rounded))
                        .foregroundStyle(PhonePlayDesign.text2)
                    VStack(spacing: 10) {
                        ForEach(Array(game.names.enumerated()), id: \.offset) { pair in
                            ChoiceRow(text: pair.element, selected: pending == pair.offset) {
                                pending = pair.offset
                            }
                        }
                    }
                    PhonePlayGhostButton(title: owningUp ? "Accuse somebody instead" : "I think it was me",
                                         symbol: owningUp ? "person.2.fill" : "hand.raised.fill") {
                        owningUp.toggle()
                        pending = nil
                    }
                }
                .multilineTextAlignment(.center)
                .padding(.horizontal, 22)
                .padding(.vertical, 12)
            }
            .rumpusPinned {
                PhonePlayBigButton(title: buttonTitle, symbol: "checkmark", colors: alteredColors,
                                   enabled: pending != nil) {
                    guard let choice = pending else { return }
                    if owningUp { game.ownUp(choice) } else { game.accuse(choice) }
                }
            }
        }
        .animation(PhonePlayDesign.pop, value: owningUp)
    }

    private var buttonTitle: String {
        guard let choice = pending else { return "Tap a name" }
        return owningUp ? "\(game.name(choice)): it was me" : "Accuse \(game.name(choice))"
    }
}

// MARK: - Result

private struct AlteredResultView: View {
    @ObservedObject var game: AlteredMemoryViewModel

    private var verdict: String {
        switch game.ending {
        case .accused(let index)?:
            return game.wasRight ? "You got it right. A point for everyone else."
                                 : "You accused \(game.name(index)). \(game.alteredName) scores 2."
        case .ownedUp(let index)?:
            return game.wasRight ? "\(game.name(index)) knew it. That is worth 3."
                                 : "\(game.name(index)) owned up to nothing. A point for everyone else."
        case nil:
            return ""
        }
    }

    private var table: [(name: String, score: Int, won: Int)] {
        game.names.indices.map { seat in
            (name: game.names[seat],
             score: game.scores.indices.contains(seat) ? game.scores[seat] : 0,
             won: game.roundPoints.indices.contains(seat) ? game.roundPoints[seat] : 0)
        }
        .sorted { $0.score > $1.score }
    }

    var body: some View {
        VStack(spacing: 0) {
            PhonePlayTopBar(title: "Altered Memory", backTitle: "Setup", onBack: game.editPlayers)
            ScrollView {
                VStack(spacing: 18) {
                    Text(verdict)
                        .font(.scaled(size: 18, weight: .bold, design: .rounded))
                        .foregroundStyle(Color.white)
                        .multilineTextAlignment(.center)
                    AlteredRevealCard(headline: "It was \(game.alteredName)",
                                      copyTitle: "What \(game.alteredName) saw",
                                      shelf: game.shelf, copy: game.copy, cols: game.cols,
                                      changedSlots: game.changedSlots, changes: game.changeLines)
                    VStack(spacing: 8) {
                        PhonePlaySectionLabel(text: "Scores")
                        ForEach(Array(table.enumerated()), id: \.offset) { row in
                            HStack {
                                Text(row.element.name)
                                Spacer()
                                if row.element.won > 0 {
                                    Text("+\(row.element.won)").foregroundStyle(RumpusLook.accent)
                                }
                                Text("\(row.element.score)").frame(minWidth: 34, alignment: .trailing)
                            }
                            .font(.scaled(size: 18, weight: .heavy, design: .rounded))
                            .foregroundStyle(Color.white)
                            .padding(.vertical, 4)
                        }
                    }
                    .phonePlaySurfaceCard()
                    PhonePlayGhostButton(title: "Edit players", symbol: "person.2.fill") {
                        game.editPlayers()
                    }
                }
                .padding(.horizontal, 22)
                .padding(.vertical, 12)
            }
            .rumpusPinned {
                PhonePlayBigButton(title: "Next round", symbol: "arrow.clockwise", colors: alteredColors) {
                    game.start()
                }
            }
        }
    }
}
