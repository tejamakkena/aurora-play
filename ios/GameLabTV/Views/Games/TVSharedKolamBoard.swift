import SwiftUI

// MARK: - Shared Kolam
//
// The whole pattern on the big screen, so the talking happens looking up and
// not down. Beside it: how many threads are left, the taps the room shares,
// and whose letter is whose.

struct SharedKolamState {
    var base = RoundBoardState()
    var n = 3
    var knots: [KolamKnot] = []
    var colours: [Int] = []
    var letters: [KolamLetter] = []
    var threads = 0
    var turnsLeft = 0
    var springs = 0
    var springCost = 10
    var wins = 0
    var target = 0
    var joined = false
    var last: KolamTold? = nil
    var answer: [String] = []

    mutating func update(from d: [String: AnyCodable]) {
        base.updateBase(from: d)
        if let v = d["n"]?.value as? Int { n = max(1, v) }
        if let v = d["knots"]?.value as? String { knots = KolamKnot.list(from: v) }
        if let v = d["colours"]?.value as? [Any] { colours = v.compactMap { $0 as? Int } }
        letters = KolamLetter.list(from: d["letters"]?.value)
        if let v = d["threads"]?.value as? Int { threads = v }
        if let v = d["turnsLeft"]?.value as? Int { turnsLeft = v }
        if let v = d["springs"]?.value as? Int { springs = v }
        if let v = d["springCost"]?.value as? Int { springCost = v }
        if let v = d["wins"]?.value as? Int { wins = v }
        if let v = d["target"]?.value as? Int { target = v }
        if let v = d["joined"]?.value as? Bool { joined = v }
        answer = (d["answer"]?.value as? [Any] ?? []).compactMap { $0 as? String }
        last = KolamTold(d["last"]?.value)
    }

    /// "A, C and F"
    var answerText: String {
        guard let end = answer.last, answer.count > 1 else { return answer.first ?? "" }
        return answer.dropLast().joined(separator: ", ") + " and " + end
    }
}

struct TVSharedKolamBoardView: View {
    let room: Room
    @StateObject private var vm = TVBoardModel(initial: SharedKolamState()) { $0.update(from: $1) }

    private var phase: String { vm.state.base.phase }
    /// The first board is where a new table learns the game.
    private var isFirst: Bool { vm.state.base.round == 1 }

    var body: some View {
        VStack(spacing: 0) {
            TVRoundHeader(title: "Shared Kolam",
                          round: vm.state.base.round, totalRounds: vm.state.base.totalRounds,
                          secondsLeft: vm.state.base.secondsLeft,
                          phaseLabel: "joined \(vm.state.wins), need \(vm.state.target)")
            HStack(spacing: 80) {
                KolamView(n: vm.state.n, knots: vm.state.knots, colours: vm.state.colours,
                          letters: vm.state.letters, lightAll: true,
                          hit: vm.state.last.map { KolamHit(letter: $0.letter, id: vm.state.turnsLeft) },
                          finished: phase == "done" && vm.state.joined)
                side
                    .frame(width: 640)
            }
            .padding(.horizontal, 80)
            .padding(.top, 18)
            .padding(.bottom, 40)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }

    private var side: some View {
        VStack(alignment: .leading, spacing: 30) {
            Text(headline)
                .font(ShellTheme.display(54, weight: .black))
                .foregroundStyle(vm.state.joined && phase == "done" ? RumpusLook.accent : Color.white)
                .lineLimit(3)
                .minimumScaleFactor(0.6)
            HStack(spacing: 20) {
                number(vm.state.threads, vm.state.threads == 1 ? "thread" : "threads")
                number(vm.state.turnsLeft, vm.state.turnsLeft == 1 ? "tap left" : "taps left")
            }
            LazyVGrid(columns: [GridItem(.flexible(), spacing: 14), GridItem(.flexible(), spacing: 14)],
                      alignment: .leading, spacing: 14) {
                ForEach(vm.state.letters) { letter in
                    owner(letter)
                }
            }
        }
        .animation(.spring(response: 0.4, dampingFraction: 0.8), value: vm.state.last)
    }

    private var headline: String {
        switch phase {
        case "look":
            if isFirst { return "Each colour is its own thread. Join them all into one" }
            return "Look first. Join \(vm.state.threads) threads into one"
        case "turn":
            if let last = vm.state.last { return last.said(threads: vm.state.threads) }
            if vm.state.springs > 0 {
                return "Out of taps. It started again, and that cost \(vm.state.springCost) seconds"
            }
            return isFirst ? "Find a knot with two colours. Tapping it can join them"
                           : "Talk first, then tap"
        default:
            return vm.state.joined ? "One thread. You did it together"
                                   : "Out of time. Tapping \(vm.state.answerText) joins it"
        }
    }

    private func number(_ value: Int, _ word: String) -> some View {
        VStack(spacing: 2) {
            Text("\(value)")
                .font(ShellTheme.display(84, weight: .black))
                .foregroundStyle(RumpusLook.accent)
                .contentTransition(.numericText())
            Text(word)
                .font(ShellTheme.display(28, weight: .bold))
                .foregroundStyle(Color.white)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 16)
        .tvPanel()
    }

    private func owner(_ letter: KolamLetter) -> some View {
        HStack(spacing: 14) {
            Text(letter.letter)
                .font(ShellTheme.display(28, weight: .black))
                .foregroundStyle(Color(red: 0.14, green: 0.07, blue: 0.25))
                .frame(width: 52, height: 52)
                .background(Circle().fill(KolamView.gold))
            Text(letter.name)
                .font(ShellTheme.display(30, weight: .bold))
                .foregroundStyle(Color.white)
                .lineLimit(1)
                .minimumScaleFactor(0.6)
            Spacer(minLength: 0)
        }
    }
}
