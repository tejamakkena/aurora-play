import SwiftUI

/// Controller for the TV game Would You Rather: tap A or B. When the room
/// splits unevenly, the smaller side defends its pick out loud and everyone
/// else can tap "Convinced me".
/// Server side: games/native_hub/engines/would_rather.py.
struct WouldRatherControllerView: View {
    let privateData: [String: Any]
    let onAction: (String, [String: Any]) -> Void

    private var phase: String { privateData.str("phase", "vote") }
    private var a: String { privateData.str("a") }
    private var b: String { privateData.str("b") }
    private var myVote: String { privateData.str("myVote") }
    private var seconds: Int { privateData.int("secondsLeft") }
    private var amDefender: Bool { privateData.bool("amDefender") }
    private var canConvince: Bool { privateData.bool("canConvince") }
    private var hasConvinced: Bool { privateData.bool("hasConvinced") }
    private var defendSide: String { privateData.str("defendSide") }

    var body: some View {
        ControllerShell(title: "Would You Rather",
                        subtitle: phase == "vote" ? "Pick a side"
                            : (phase == "defend" ? "Defend your pick" : "The room has split"),
                        secondsLeft: seconds) {
            if phase == "vote" {
                VStack(spacing: 14) {
                    Text("Would you rather...")
                        .font(.scaled(size: 16, weight: .bold, design: .rounded))
                        .foregroundStyle(PhonePlayDesign.text2)
                        .padding(.top, 14)
                    side(key: "a", text: a, colors: [PhonePlayDesign.blue, PhonePlayDesign.indigo])
                    Text("or")
                        .font(.scaled(size: 16, weight: .heavy, design: .rounded))
                        .foregroundStyle(PhonePlayDesign.text2)
                    side(key: "b", text: b, colors: [PhonePlayDesign.orange, PhonePlayDesign.red])
                    if !myVote.isEmpty {
                        Text("Locked in. Waiting for everyone...")
                            .font(.scaled(size: 15, weight: .semibold, design: .rounded))
                            .foregroundStyle(PhonePlayDesign.text2)
                    }
                    Spacer(minLength: 0)
                }
                .padding(.horizontal, 20)
                .padding(.bottom, 16)
            } else if phase == "defend" && amDefender {
                WaitingState(systemIcon: "megaphone.fill", text: "Defend your pick out loud!",
                             detail: "You picked \(defendSide == "a" ? a : b). Win them over.")
            } else if phase == "defend" && canConvince {
                VStack(spacing: 16) {
                    Text("Did they win you over?")
                        .font(.scaled(size: 20, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white)
                        .padding(.top, 24)
                    Button {
                        PhonePlayHaptics.tap()
                        onAction("convinced", [:])
                    } label: {
                        Text(hasConvinced ? "You're convinced" : "Convinced me")
                            .font(.scaled(size: 22, weight: .heavy, design: .rounded))
                            .foregroundStyle(Color.white)
                            .frame(maxWidth: .infinity, minHeight: 90)
                            .background(RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                                .fill(PhonePlayDesign.gradient([PhonePlayDesign.orange, PhonePlayDesign.red])))
                            .opacity(hasConvinced ? 0.5 : 1)
                    }
                    .buttonStyle(PhonePlayPressStyle())
                    .disabled(hasConvinced)
                    Spacer(minLength: 0)
                }
                .padding(.horizontal, 20)
                .padding(.bottom, 16)
            } else {
                WaitingState(systemIcon: "tv", text: "Look at the TV",
                             detail: "See how the room split")
            }
        }
    }

    private func side(key: String, text: String, colors: [Color]) -> some View {
        let picked = myVote == key
        let locked = !myVote.isEmpty
        return Button {
            PhonePlayHaptics.tap()
            onAction("vote", ["side": key])
        } label: {
            VStack(spacing: 6) {
                Text(key.uppercased())
                    .font(.scaled(size: 12, weight: .heavy, design: .rounded)).tracking(3)
                    .opacity(0.8)
                Text(text)
                    .font(.scaled(size: 22, weight: .heavy, design: .rounded))
                    .multilineTextAlignment(.center)
                    .minimumScaleFactor(0.7)
            }
            .foregroundStyle(Color.white)
            .frame(maxWidth: .infinity, minHeight: 120)
            .padding(16)
            .background(RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                .fill(picked ? PhonePlayDesign.gradient(colors)
                             : PhonePlayDesign.gradient([PhonePlayDesign.surface, PhonePlayDesign.surface])))
            .overlay(RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                .strokeBorder(picked ? Color.white : colors[0].opacity(0.5), lineWidth: picked ? 3 : 1.5))
            .opacity(locked && !picked ? 0.45 : 1)
        }
        .buttonStyle(PhonePlayPressStyle())
        .disabled(locked)
    }
}
