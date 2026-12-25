import SwiftUI

/// Altered Memory on the phone: the shelf, four questions, who said what, the
/// vote and the reveal.
///
/// One phone's shelf is altered and nothing here says whose: the server sends
/// every phone the same fields, so there is no hint to show or to hide. Works
/// without a TV, because everything the TV shows is here too.
struct AlteredMemoryControllerView: View {
    let privateData: [String: Any]
    let onAction: (String, [String: Any]) -> Void

    private var phase: String { privateData.str("phase", "ready") }
    private var cols: Int { max(1, privateData.int("cols", 3)) }
    private var question: [String: Any]? { privateData["question"] as? [String: Any] }
    private var options: [MemoryOption] { MemoryOption.list(from: question?["options"]) }
    private var myAnswer: String? { privateData["myAnswer"] as? String }
    private var myVote: String? { privateData["myVote"] as? String }

    private var subtitle: String {
        switch phase {
        case "look":    return "Things, colours, numbers, places"
        case "ask":     return "Question \(privateData.int("questionNumber")) of \(privateData.int("questionCount"))"
        case "compare": return "Who said what"
        case "vote":    return "Argue, then vote"
        case "reveal":  return "+\(privateData.int("myPoints")) for you this round"
        default:        return "Round \(privateData.int("round")) of \(privateData.int("totalRounds"))"
        }
    }

    var body: some View {
        ControllerShell(title: "Altered Memory", subtitle: subtitle,
                        secondsLeft: privateData.int("secondsLeft")) {
            screen
                .animation(PhonePlayDesign.pop, value: phase)
                .animation(PhonePlayDesign.pop, value: myAnswer)
        }
    }

    @ViewBuilder
    private var screen: some View {
        if !privateData.bool("isPlaying") {
            WaitingState(systemIcon: "eye.fill", text: "You join at the next shelf",
                         detail: "Listen in. Somebody here is remembering it wrong.")
        } else if phase == "ready" {
            WaitingState(systemIcon: "eye.fill", text: "Get ready to remember",
                         detail: "Hold your phone so nobody else can see it.")
        } else if phase == "look" {
            look
        } else if phase == "ask" || phase == "compare" {
            questionScreen
        } else if phase == "vote" {
            vote
        } else if phase == "reveal", let reveal = privateData["reveal"] as? [String: Any] {
            revealScreen(reveal)
        } else {
            WaitingState(systemIcon: "tv", text: "Look at the TV")
        }
    }

    private var look: some View {
        VStack(spacing: 18) {
            Spacer(minLength: 0)
            Text("Remember this shelf")
                .font(.scaled(size: 26, weight: .black, design: .rounded))
                .foregroundStyle(Color.white)
            MemoryShelfView(items: MemoryItem.list(from: privateData["shelf"]), cols: cols)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 16)
        .transition(.opacity)
    }

    // MARK: Questions

    private var questionScreen: some View {
        ScrollView {
            VStack(spacing: 16) {
                AlteredQuestionTitle(text: question?["text"] as? String ?? "",
                                     thing: question?["thing"] as? String)
                if phase == "ask" {
                    LazyVGrid(columns: [GridItem(.flexible(), spacing: 10), GridItem(.flexible(), spacing: 10)],
                              spacing: 10) {
                        ForEach(options) { option in
                            AlteredOptionButton(option: option, selected: myAnswer == option.id,
                                                dimmed: myAnswer != nil && myAnswer != option.id) {
                                guard myAnswer == nil else { return }
                                onAction("answer", ["option": option.id])
                            }
                        }
                    }
                    Text(myAnswer == nil ? "Answer what you remember seeing." : "Locked in. Keep it to yourself.")
                        .font(.scaled(size: 15, weight: .bold, design: .rounded))
                        .foregroundStyle(PhonePlayDesign.text2)
                } else {
                    VStack(spacing: 8) {
                        ForEach(options.filter { !names(for: $0).isEmpty }) { option in
                            AlteredSaidRow(option: option, names: names(for: option))
                        }
                    }
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 16)
        }
    }

    private func names(for option: MemoryOption) -> [String] {
        let said: [String: Any] = privateData["said"] as? [String: Any] ?? [:]
        return (said[option.id] as? [Any] ?? []).compactMap { $0 as? String }
    }

    // MARK: Vote

    private var vote: some View {
        ScrollView {
            VStack(spacing: 10) {
                Text("Whose shelf was altered?")
                    .font(.scaled(size: 26, weight: .black, design: .rounded))
                    .foregroundStyle(Color.white)
                Text("It could be yours. Spotting yourself pays most.")
                    .font(.scaled(size: 15, weight: .bold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text2)
                    .padding(.bottom, 4)
                ForEach(suspects, id: \.id) { suspect in
                    ChoiceRow(text: suspect.name, selected: myVote == suspect.id) {
                        onAction("vote", ["targetID": suspect.id])
                    }
                }
            }
            .multilineTextAlignment(.center)
            .padding(.horizontal, 20)
            .padding(.vertical, 14)
        }
    }

    private var suspects: [(id: String, name: String)] {
        privateData.dicts("suspects").map { entry in
            let name: String = entry["name"] as? String ?? "Player"
            let mine: Bool = entry["isMe"] as? Bool ?? false
            return (id: entry["id"] as? String ?? "", name: mine ? "\(name) (me)" : name)
        }
    }

    // MARK: Reveal

    private func revealScreen(_ reveal: [String: Any]) -> some View {
        let name: String = reveal["alteredName"] as? String ?? ""
        let mine: Bool = privateData.bool("wasMine")
        let slots: [Int] = (reveal["changedSlots"] as? [Any] ?? []).compactMap { $0 as? Int }
        let changes: [String] = (reveal["changes"] as? [Any] ?? []).compactMap { $0 as? String }
        return ScrollView {
            AlteredRevealCard(headline: mine ? "It was you" : "It was \(name)",
                              copyTitle: mine ? "What you saw" : "What \(name) saw",
                              shelf: MemoryItem.list(from: reveal["shelf"]),
                              copy: MemoryItem.list(from: reveal["copy"]),
                              cols: cols, changedSlots: slots, changes: changes)
                .padding(.horizontal, 20)
                .padding(.vertical, 14)
        }
    }
}

// MARK: - Pieces shared with one-phone play

struct AlteredQuestionTitle: View {
    let text: String
    let thing: String?

    var body: some View {
        VStack(spacing: 12) {
            if let thing {
                MemoryThingView(thing: thing)
                    .padding(12)
                    .frame(width: 96, height: 96)
                    .background { MemoryTile() }
            }
            Text(text)
                .font(.scaled(size: 26, weight: .black, design: .rounded))
                .foregroundStyle(Color.white)
                .multilineTextAlignment(.center)
        }
    }
}

struct AlteredOptionButton: View {
    let option: MemoryOption
    var selected: Bool = false
    var dimmed: Bool = false
    let action: () -> Void

    var body: some View {
        Button {
            PhonePlayHaptics.tap()
            action()
        } label: {
            AlteredOptionLabel(option: option, selected: selected)
                .opacity(dimmed ? 0.45 : 1)
        }
        .buttonStyle(PhonePlayPressStyle())
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

struct AlteredOptionLabel: View {
    let option: MemoryOption
    var selected: Bool = false

    var body: some View {
        HStack(spacing: 10) {
            MemoryOptionFace(option: option, size: 46)
            Text(option.label)
                .font(.scaled(size: 18, weight: .heavy, design: .rounded))
                .foregroundStyle(Color.white)
                .lineLimit(1)
                .minimumScaleFactor(0.6)
        }
        .padding(.horizontal, 10)
        .frame(maxWidth: .infinity, minHeight: 76)
        .background { RumpusPanel(radius: PhonePlayDesign.buttonRadius, lit: selected) }
    }
}

private struct AlteredSaidRow: View {
    let option: MemoryOption
    let names: [String]

    var body: some View {
        HStack(spacing: 12) {
            MemoryOptionFace(option: option, size: 46)
            VStack(alignment: .leading, spacing: 3) {
                Text(option.label)
                    .font(.scaled(size: 18, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white)
                Text(names.joined(separator: ", "))
                    .font(.scaled(size: 15, weight: .semibold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text2)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(12)
        .background { RumpusPanel(radius: PhonePlayDesign.buttonRadius) }
        .accessibilityElement(children: .combine)
    }
}

/// Both shelves, with what differed ringed and said in words.
struct AlteredRevealCard: View {
    let headline: String
    let copyTitle: String
    let shelf: [MemoryItem]
    let copy: [MemoryItem]
    let cols: Int
    let changedSlots: [Int]
    let changes: [String]

    private var rings: [Int: Color] {
        Dictionary(changedSlots.map { ($0, RumpusLook.accent) }, uniquingKeysWith: { first, _ in first })
    }

    var body: some View {
        VStack(spacing: 12) {
            Text(headline)
                .font(.scaled(size: 30, weight: .black, design: .rounded))
                .foregroundStyle(RumpusLook.accent)
                .multilineTextAlignment(.center)
            PhonePlaySectionLabel(text: "What everyone else saw")
            MemoryShelfView(items: shelf, cols: cols, rings: rings)
            PhonePlaySectionLabel(text: copyTitle)
            MemoryShelfView(items: copy, cols: cols, rings: rings)
            Text(changes.joined(separator: ". ") + ".")
                .font(.scaled(size: 16, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white)
                .multilineTextAlignment(.center)
        }
    }
}
