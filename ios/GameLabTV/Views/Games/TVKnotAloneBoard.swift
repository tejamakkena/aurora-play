import SwiftUI

// MARK: - Knot Alone
//
// The knot on the big screen, so the talking happens looking up and not down.
// Everybody's letter is on their own ropes. In a race the two teams' knots lie
// side by side, and each can see how the other is doing.

struct KnotAloneState {
    var base = RoundBoardState()
    var isRace = false
    var sides: [RopeSide] = []
    var best = 0
    var target = 0
    var winner: Int? = nil
    var skipped = false

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        if let v = d["race"]?.value as? Bool { isRace = v }
        if let v = d["best"]?.value as? Int { best = v }
        if let v = d["target"]?.value as? Int { target = v }
        if let v = d["skipped"]?.value as? Bool { skipped = v }
        winner = d["winner"]?.value as? Int
        if let v = d["sides"]?.value as? [Any] {
            sides = v.map { RopeSide($0) }
        }
    }

    /// What moved since the last state.
    mutating func take(_ frame: [String: AnyCodable]) {
        guard let at = frame["side"]?.value as? Int, sides.indices.contains(at) else { return }
        sides[at].take(frame)
    }
}

struct TVKnotAloneBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: KnotAloneState()) { $0.update(from: $1) }

    private var phase: String { vm.state.base.phase }
    private var first: RopeSide { vm.state.sides.first ?? RopeSide() }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Knot Alone",
                          round: vm.state.base.round, totalRounds: vm.state.base.totalRounds,
                          secondsLeft: vm.state.base.secondsLeft,
                          phaseLabel: vm.state.isRace ? "first team to free it takes the round"
                                                      : "freed \(first.wins), need \(vm.state.target)")
            if vm.state.isRace {
                race
            } else {
                together
            }
        }
        .onAppear {
            vm.bind(roomCode: room.code)
            GameSocketManager.shared.on(.gameFrame) { [weak board = vm] (r: GameFrameResponse) in
                if r.roomCode == room.code { board?.state.take(r.frame) }
            }
        }
        .onDisappear { GameSocketManager.shared.off(.gameFrame) }
    }

    private func board(_ side: RopeSide) -> some View {
        RopeView(ropes: side.ropes, inks: RopeInk.room(side.ropes), letters: side.ropes.map(\.initial))
            .id(side.deal)
    }

    // MARK: One knot

    private var together: some View {
        HStack(spacing: 80) {
            board(first)
            VStack(alignment: .leading, spacing: 30) {
                headline(size: 54)
                HStack(spacing: 20) {
                    number("\(first.out) of \(first.ropes.count)", "ropes out")
                    number("\(first.pulls)", first.pulls == 1 ? "pull" : "pulls")
                }
                LazyVGrid(columns: [GridItem(.flexible(), spacing: 14), GridItem(.flexible(), spacing: 14)],
                          alignment: .leading, spacing: 14) {
                    ForEach(people(first), id: \.owner) { person($0) }
                }
            }
            .frame(width: 640)
        }
        .padding(.horizontal, 80)
        .padding(.top, 18)
        .padding(.bottom, 40)
    }

    private func headline(size: CGFloat) -> some View {
        Text(words)
            .font(ShellTheme.display(size, weight: .black))
            .foregroundStyle(phase == "done" && !vm.state.skipped ? RumpusLook.accent : Color.white)
            .lineLimit(3)
            .minimumScaleFactor(0.6)
    }

    private func number(_ value: String, _ word: String) -> some View {
        VStack(spacing: 2) {
            Text(value)
                .font(ShellTheme.display(72, weight: .black))
                .foregroundStyle(RumpusLook.accent)
                .contentTransition(.numericText())
                .lineLimit(1)
                .minimumScaleFactor(0.6)
            Text(word)
                .font(ShellTheme.display(28, weight: .bold))
                .foregroundStyle(Color.white)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 16)
        .tvPanel()
    }

    // MARK: Two teams

    private var race: some View {
        VStack(spacing: 18) {
            headline(size: 40)
                .multilineTextAlignment(.center)
            HStack(spacing: 90) {
                ForEach(vm.state.sides.indices, id: \.self) { at in
                    let side: RopeSide = vm.state.sides[at]
                    VStack(spacing: 16) {
                        HStack(spacing: 16) {
                            Text(side.team)
                                .font(ShellTheme.display(38, weight: .black))
                                .foregroundStyle(vm.state.winner == at ? RumpusLook.accent : Color.white)
                            TVAccentPill(text: side.wins == 1 ? "1 knot" : "\(side.wins) knots")
                            Spacer(minLength: 0)
                            Text("\(side.out) of \(side.ropes.count) out")
                                .font(ShellTheme.display(30, weight: .bold))
                                .foregroundStyle(Color.white)
                                .contentTransition(.numericText())
                        }
                        .lineLimit(1)
                        .minimumScaleFactor(0.7)
                        .frame(width: 660)
                        board(side)
                        HStack(spacing: 22) {
                            ForEach(people(side), id: \.owner) { person($0) }
                        }
                    }
                }
            }
        }
        .padding(.horizontal, 60)
        .padding(.top, 10)
        .padding(.bottom, 30)
    }

    // MARK: Who holds what

    private func people(_ side: RopeSide) -> [RopeLine] {
        var seen: Set<String> = []
        return side.ropes.filter { seen.insert($0.owner).inserted }
    }

    private func person(_ held: RopeLine) -> some View {
        HStack(spacing: 14) {
            Text(held.initial)
                .font(ShellTheme.display(28, weight: .black))
                .foregroundStyle(RopeInk(0x1d0c42).color)
                .frame(width: 52, height: 52)
                .background(Circle().fill(RopeInk.people[held.colour % RopeInk.people.count].ink.color))
            Text(held.name)
                .font(ShellTheme.display(30, weight: .bold))
                .foregroundStyle(Color.white)
                .lineLimit(1)
                .minimumScaleFactor(0.6)
        }
    }

    // MARK: Words

    private var words: String {
        switch phase {
        case "look":
            return vm.state.isRace ? "Same knot, two teams. Get every rope out of it"
                                   : "Get every rope out of the knot. Your phone pulls your own ropes"
        case "free":
            if vm.state.isRace { return "Talk to your team, then pull" }
            if let by = first.lastBy { return "\(by) pulled last" }
            return "Hold a rope anywhere and drag it anywhere"
        default:
            if vm.state.skipped { return "Skipped. The next knot is on its way" }
            if vm.state.isRace {
                guard let winner = vm.state.winner, vm.state.sides.indices.contains(winner) else { return "All free" }
                return "\(vm.state.sides[winner].team) freed it first"
            }
            return first.pulls <= vm.state.best ? "All free. We don't know a way with fewer pulls"
                                                : "All free. It can be done in \(vm.state.best) pulls"
        }
    }
}
