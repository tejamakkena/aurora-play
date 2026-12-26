import SwiftUI

// MARK: - Altered Memory
//
// The TV never shows the shelf while it matters: it is only on the phones,
// and one of them is altered. Here are the questions, who said what, and at
// the end both shelves side by side.

struct AlteredMemoryState {
    var base = RoundBoardState()
    var cols = 3
    var questionNumber = 0
    var questionCount = 0
    var questionText = ""
    var questionThing: String? = nil
    var options: [MemoryOption] = []
    /// Option -> who chose it, once everyone's answers are up.
    var said: [String: [String]] = [:]
    var reveal: Reveal? = nil

    struct Reveal {
        let name: String
        let ownedUp: Bool
        let spottedBy: [String]
        let shelf: [MemoryItem]
        let copy: [MemoryItem]
        let changedSlots: [Int]
        let changes: [String]
    }

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        if let v = d["cols"]?.value as? Int { cols = max(1, v) }
        if let v = d["questionNumber"]?.value as? Int { questionNumber = v }
        if let v = d["questionCount"]?.value as? Int { questionCount = v }
        if let q = d["question"]?.value as? [String: Any] {
            questionText = q["text"] as? String ?? ""
            questionThing = q["thing"] as? String
            options = MemoryOption.list(from: q["options"])
        }
        var names: [String: [String]] = [:]
        for (id, list) in d["said"]?.value as? [String: Any] ?? [:] {
            names[id] = (list as? [Any] ?? []).compactMap { $0 as? String }
        }
        said = names
        if let r = d["reveal"]?.value as? [String: Any] {
            reveal = Reveal(name: r["alteredName"] as? String ?? "",
                            ownedUp: r["ownedUp"] as? Bool ?? false,
                            spottedBy: (r["spottedBy"] as? [Any] ?? []).compactMap { $0 as? String },
                            shelf: MemoryItem.list(from: r["shelf"]),
                            copy: MemoryItem.list(from: r["copy"]),
                            changedSlots: (r["changedSlots"] as? [Any] ?? []).compactMap { $0 as? Int },
                            changes: (r["changes"] as? [Any] ?? []).compactMap { $0 as? String })
        } else {
            reveal = nil
        }
    }
}

struct TVAlteredMemoryBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: AlteredMemoryState()) { $0.update(from: $1) }

    private var phase: String { vm.state.base.phase }

    private var phaseLabel: String {
        switch phase {
        case "ask":     return "question \(vm.state.questionNumber) of \(vm.state.questionCount)"
        case "compare": return "who said what"
        case "vote":    return "argue, then vote"
        case "reveal":  return "the altered shelf"
        default:        return "remember the shelf"
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Altered Memory",
                          round: vm.state.base.round, totalRounds: vm.state.base.totalRounds,
                          secondsLeft: vm.state.base.secondsLeft, phaseLabel: phaseLabel)
            Spacer(minLength: 16)
            stage
                .animation(.spring(response: 0.45, dampingFraction: 0.8), value: phase)
            Spacer(minLength: 16)
            TVScoreStrip(players: vm.state.base.players, highlight: vm.state.base.submitted)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }

    @ViewBuilder
    private var stage: some View {
        if let reveal = vm.state.reveal {
            revealStage(reveal)
        } else if phase == "ask" || phase == "compare" {
            questionStage
        } else if phase == "vote" {
            VStack(spacing: 34) {
                TVRumpoMoment(art: .spy, headline: "Whose shelf was altered?",
                              detail: "Talk it out. It could be you, and spotting yourself pays most",
                              color: .white)
                TVWaitingRow(players: vm.state.base.players.map { ($0.id, $0.name) },
                             done: vm.state.base.submitted, verb: "have voted")
            }
        } else if phase == "look" {
            TVRumpoMoment(art: .spy, headline: "Remember your shelf",
                          detail: "It is on your phone. One of you is seeing it differently")
        } else {
            TVRumpoMoment(art: .spy, headline: "Phones ready",
                          detail: "A shelf is about to appear. Keep it to yourself", color: .white)
        }
    }

    // MARK: Questions

    private var questionStage: some View {
        VStack(spacing: 34) {
            HStack(spacing: 30) {
                if let thing = vm.state.questionThing {
                    MemoryThingView(thing: thing)
                        .padding(18)
                        .frame(width: 150, height: 150)
                        .background { MemoryTile() }
                }
                Text(vm.state.questionText)
                    .font(ShellTheme.display(64, weight: .black))
                    .foregroundStyle(Color.white)
                    .lineLimit(2)
                    .minimumScaleFactor(0.6)
            }
            HStack(alignment: .top, spacing: 24) {
                ForEach(vm.state.options) { option in
                    optionCard(option)
                }
            }
            .padding(.horizontal, 80)
            if phase == "ask" {
                TVWaitingRow(players: vm.state.base.players.map { ($0.id, $0.name) },
                             done: vm.state.base.submitted, verb: "have answered")
            }
        }
    }

    private func optionCard(_ option: MemoryOption) -> some View {
        let names: [String] = vm.state.said[option.id] ?? []
        return VStack(spacing: 16) {
            MemoryOptionFace(option: option, size: 110)
            Text(option.label)
                .font(ShellTheme.display(40, weight: .black))
                .foregroundStyle(Color.white)
                .lineLimit(1)
                .minimumScaleFactor(0.6)
            if phase == "compare" {
                Text(names.isEmpty ? "Nobody" : names.joined(separator: ", "))
                    .font(ShellTheme.display(28, weight: .bold))
                    .foregroundStyle(names.isEmpty ? Color.white.opacity(0.45) : RumpusLook.accent)
                    .multilineTextAlignment(.center)
                    .lineLimit(5)
                    .minimumScaleFactor(0.6)
            }
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 28)
        .frame(maxWidth: .infinity)
        .tvPanel(lit: phase == "compare" && !names.isEmpty)
    }

    // MARK: Reveal

    private func revealStage(_ reveal: AlteredMemoryState.Reveal) -> some View {
        VStack(spacing: 22) {
            Text("It was \(reveal.name)")
                .font(ShellTheme.display(68, weight: .black))
                .foregroundStyle(RumpusLook.accent)
            Text(verdict(reveal))
                .font(ShellTheme.display(32, weight: .bold))
                .foregroundStyle(Color.white)
                .multilineTextAlignment(.center)
            HStack(alignment: .top, spacing: 90) {
                shelf("Everyone else saw", items: reveal.shelf, slots: reveal.changedSlots)
                shelf("\(reveal.name) saw", items: reveal.copy, slots: reveal.changedSlots)
            }
            .frame(maxHeight: 430)
            Text(reveal.changes.joined(separator: ". ") + ".")
                .font(ShellTheme.display(30, weight: .bold))
                .foregroundStyle(Color.white.opacity(0.85))
        }
        .padding(.horizontal, 80)
    }

    private func shelf(_ title: String, items: [MemoryItem], slots: [Int]) -> some View {
        let rings: [Int: Color] = Dictionary(slots.map { ($0, RumpusLook.accent) },
                                             uniquingKeysWith: { first, _ in first })
        return VStack(spacing: 14) {
            Text(title)
                .font(ShellTheme.display(30, weight: .bold))
                .foregroundStyle(Color.white.opacity(0.75))
                .lineLimit(1)
            MemoryShelfView(items: items, cols: vm.state.cols, spacing: 14, rings: rings)
        }
    }

    private func verdict(_ reveal: AlteredMemoryState.Reveal) -> String {
        if reveal.ownedUp { return "\(reveal.name) worked it out. That takes some doing" }
        if reveal.spottedBy.isEmpty { return "Nobody saw it coming, \(reveal.name) included" }
        return "Spotted by " + reveal.spottedBy.joined(separator: ", ")
    }
}
