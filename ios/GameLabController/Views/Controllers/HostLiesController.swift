import SwiftUI

/// Controller for Two Truths and a Lie (game id `host_lies`, which used to be
/// The Host Is Lying). First everyone writes two true things about themselves
/// and one lie, and marks the lie. Then, one player at a time, the room grills
/// them on the TV and everyone else taps the statement they think is the lie.
///
/// Server side: games/native_hub/engines/two_truths.py.
struct HostLiesControllerView: View {
    let privateData: [String: Any]
    let onAction: (String, [String: Any]) -> Void

    private var phase: String { privateData.str("phase", "write") }
    private var seconds: Int { privateData.int("secondsLeft") }
    private var hasWritten: Bool { privateData.bool("hasWritten") }
    private var subject: String { privateData.str("subject") }
    private var amSubject: Bool { privateData.bool("amSubject") }
    private var statements: [String] { privateData.strings("statements") }
    private var canVote: Bool { privateData.bool("canVote") }
    private var myVote: Int? { privateData["myVote"] as? Int }
    private var reveal: [String: Any]? { privateData["reveal"] as? [String: Any] }

    @State private var facts = ["", "", ""]
    @State private var lie: Int? = nil

    private var subtitle: String {
        switch phase {
        case "write":  return "Two truths, one lie"
        case "grill":  return amSubject ? "You're in the hot seat" : "Grill \(subject)"
        case "vote":   return amSubject ? "Keep a straight face" : "Find the lie"
        case "reveal": return "The truth comes out"
        default:       return ""
        }
    }

    private var canSubmit: Bool {
        lie != nil && facts.allSatisfy { !$0.trimmingCharacters(in: .whitespaces).isEmpty }
    }

    var body: some View {
        ControllerShell(title: "Two Truths and a Lie", subtitle: subtitle, secondsLeft: seconds) {
            switch phase {
            case "write":
                if hasWritten {
                    WaitingState(systemIcon: "checkmark.circle.fill", text: "You're ready",
                                 detail: "Waiting for everyone else to finish theirs")
                } else {
                    writeForm
                }
            case "grill":
                if amSubject {
                    WaitingState(systemIcon: "flame.fill", text: "You're in the hot seat",
                                 detail: "Answer their questions. Don't give away your lie.")
                } else {
                    VStack(spacing: 12) {
                        list(selectable: false)
                        Text("Ask \(subject) questions out loud. Voting opens soon.")
                            .font(.scaled(size: 15, weight: .semibold, design: .rounded))
                            .foregroundStyle(PhonePlayDesign.text2)
                            .multilineTextAlignment(.center)
                    }
                    .padding(.horizontal, 20)
                }
            case "vote":
                if canVote {
                    VStack(spacing: 12) {
                        Text("Tap the lie")
                            .font(.scaled(size: 18, weight: .heavy, design: .rounded))
                            .foregroundStyle(Color.white)
                            .padding(.top, 10)
                        list(selectable: true)
                    }
                    .padding(.horizontal, 20)
                } else {
                    WaitingState(systemIcon: "eye.fill", text: "They're picking your lie",
                                 detail: "Keep a straight face")
                }
            case "reveal":
                revealView
            default:
                WaitingState(systemIcon: "tv", text: "Look at the TV")
            }
        }
    }

    private var writeForm: some View {
        ScrollView {
            VStack(spacing: 12) {
                Text("Write three things about yourself. Two true, one lie. Tap Lie on the fake one.")
                    .font(.scaled(size: 15, weight: .semibold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text2)
                    .multilineTextAlignment(.center)
                    .padding(.top, 10)
                ForEach(0..<3, id: \.self) { i in
                    VStack(spacing: 6) {
                        AnswerField(placeholder: "Statement \(i + 1)", text: $facts[i])
                        Button {
                            PhonePlayHaptics.tap()
                            lie = i
                        } label: {
                            Text(lie == i ? "This is my lie" : "Mark as lie")
                                .font(.scaled(size: 14, weight: .heavy, design: .rounded))
                                .foregroundStyle(Color.white)
                                .padding(.horizontal, 14)
                                .padding(.vertical, 8)
                                .background(Capsule().fill(lie == i ? PhonePlayDesign.red
                                                                     : PhonePlayDesign.surface2))
                        }
                        .buttonStyle(PhonePlayPressStyle())
                        .frame(maxWidth: .infinity, alignment: .trailing)
                    }
                }
                BigButton(title: "Lock in", systemImage: "paperplane.fill",
                          tint: PhonePlayDesign.orange, enabled: canSubmit) {
                    guard let lie else { return }
                    onAction("submit", ["facts": facts.map { $0.trimmingCharacters(in: .whitespaces) },
                                        "lie": lie])
                }
                .padding(.top, 6)
            }
            .padding(.horizontal, 20)
            .padding(.bottom, 20)
        }
    }

    private func list(selectable: Bool) -> some View {
        VStack(spacing: 10) {
            ForEach(Array(statements.enumerated()), id: \.offset) { pair in
                ChoiceRow(text: "\(pair.offset + 1). \(pair.element)",
                          selected: myVote == pair.offset,
                          disabled: !selectable || myVote != nil) {
                    onAction("vote", ["index": pair.offset])
                }
            }
        }
    }

    @ViewBuilder
    private var revealView: some View {
        let lieIndex = reveal?["lieIndex"] as? Int ?? -1
        let lieText = lieIndex >= 0 && lieIndex < statements.count ? statements[lieIndex] : ""
        if amSubject {
            WaitingState(systemIcon: "theatermasks.fill", text: "Your lie is out",
                         detail: "Check the TV to see who you fooled")
        } else if let spotted = reveal?["spotted"] as? Bool {
            WaitingState(systemIcon: spotted ? "checkmark.seal.fill" : "xmark.circle.fill",
                         text: spotted ? "You spotted it!" : "You were fooled",
                         detail: lieText.isEmpty ? nil : "The lie: \(lieText)")
        } else {
            WaitingState(systemIcon: "tv", text: "Look at the TV",
                         detail: lieText.isEmpty ? nil : "The lie: \(lieText)")
        }
    }
}
