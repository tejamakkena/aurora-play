import SwiftUI

/// The phone side of a winner-stays-on tournament (Four in a Row, Sea Battle).
/// While the two players are mid-match their phones show the normal game
/// controls; everyone else, and everyone between matches, sees this panel:
/// pick the winner, watch, or get ready for your match.
///
/// Server side: games/native_hub/engines/tournament.py.
struct TournamentGate<Game: View>: View {
    let privateData: [String: Any]
    let onAction: (String, [String: Any]) -> Void
    @ViewBuilder let game: () -> Game

    private var t: [String: Any]? { privateData["tournament"] as? [String: Any] }

    var body: some View {
        if let t, !(t["role"] as? String == "player" && t["phase"] as? String == "match") {
            TournamentPanel(t: t, onAction: onAction)
        } else {
            game()
        }
    }
}

private struct TournamentPanel: View {
    let t: [String: Any]
    let onAction: (String, [String: Any]) -> Void

    private func s(_ k: String) -> String { t[k] as? String ?? "" }
    private var phase: String { s("phase") }
    private var isPlayer: Bool { s("role") == "player" }
    private var canPick: Bool { t["canPick"] as? Bool ?? false }
    private var myPick: String { s("myPick") }

    var body: some View {
        ControllerShell(title: "Winner stays on",
                        subtitle: "Match \(t["match"] as? Int ?? 0) of \(t["totalMatches"] as? Int ?? 0)",
                        secondsLeft: t["secondsLeft"] as? Int) {
            switch phase {
            case "predict" where canPick:
                VStack(spacing: 14) {
                    Text("Who wins this one?")
                        .font(.scaled(size: 20, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white)
                        .padding(.top, 16)
                    pickButton(id: s("challengerID"), name: s("challenger"), label: "Challenger")
                    pickButton(id: s("championID"), name: s("champion"), label: "Champion")
                    Text("A right call scores 50.")
                        .font(.scaled(size: 14, weight: .semibold, design: .rounded))
                        .foregroundStyle(PhonePlayDesign.text2)
                    Spacer(minLength: 0)
                }
                .padding(.horizontal, 20)
            case "predict":
                WaitingState(systemIcon: "flag.checkered", text: "You're up!",
                             detail: "\(s("challenger")) vs \(s("champion")). The room is picking a winner.")
            case "match":
                WaitingState(systemIcon: "tv", text: "\(s("challenger")) vs \(s("champion"))",
                             detail: myPick.isEmpty ? "Watch the TV"
                                 : "You backed \(myPick == s("championID") ? s("champion") : s("challenger"))")
            case "result":
                let last = t["last"] as? [String: Any] ?? [:]
                let winner = last["winner"] as? String ?? ""
                WaitingState(systemIcon: "trophy.fill",
                             text: winner.isEmpty ? "A draw" : "\(winner) wins",
                             detail: "\(winner.isEmpty ? (last["champion"] as? String ?? "") : winner) stays on")
            default:
                WaitingState(systemIcon: "tv", text: "Look at the TV")
            }
        }
    }

    private func pickButton(id: String, name: String, label: String) -> some View {
        let picked = myPick == id
        return Button {
            PhonePlayHaptics.tap()
            onAction("pick", ["playerID": id])
        } label: {
            VStack(spacing: 4) {
                Text(label.uppercased())
                    .font(.scaled(size: 12, weight: .heavy, design: .rounded)).tracking(3)
                    .opacity(0.8)
                Text(name)
                    .font(.scaled(size: 24, weight: .heavy, design: .rounded))
            }
            .foregroundStyle(Color.white)
            .frame(maxWidth: .infinity, minHeight: 96)
            .background(RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                .fill(picked ? PhonePlayDesign.gradient([PhonePlayDesign.orange, PhonePlayDesign.red])
                             : PhonePlayDesign.gradient([PhonePlayDesign.surface, PhonePlayDesign.surface])))
            .opacity(!myPick.isEmpty && !picked ? 0.5 : 1)
        }
        .buttonStyle(PhonePlayPressStyle())
    }
}
