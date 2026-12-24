import SwiftUI

/// Shared chrome for the phone controllers.
///
/// The existing controllers each re-derive their own header, waiting state and
/// button styling; these give the newer games one consistent look and keep each
/// controller focused on its own interaction.

// MARK: - Reading private state

/// Small helpers over the untyped `privateData` dictionary. Every controller
/// reads server state through these rather than storing it, so a new
/// `private_state` is reflected immediately instead of going stale in `@State`.
extension Dictionary where Key == String, Value == Any {
    func str(_ key: String, _ fallback: String = "") -> String {
        self[key] as? String ?? fallback
    }
    func int(_ key: String, _ fallback: Int = 0) -> Int {
        self[key] as? Int ?? fallback
    }
    func bool(_ key: String, _ fallback: Bool = false) -> Bool {
        self[key] as? Bool ?? fallback
    }
    func dbl(_ key: String, _ fallback: Double = 0) -> Double {
        if let value = self[key] as? Double { return value }
        if let value = self[key] as? Int { return Double(value) }
        return fallback
    }
    func strings(_ key: String) -> [String] {
        (self[key] as? [Any] ?? []).compactMap { $0 as? String }
    }
    func dicts(_ key: String) -> [[String: Any]] {
        (self[key] as? [Any] ?? []).compactMap { $0 as? [String: Any] }
    }
}

// MARK: - Physical game pieces

/// The colours of objects that BOTH screens draw: a playing card's face and
/// ink. These are not Phone Play accents and they deliberately sit outside
/// the palette -- a card is off-white because cards are off-white. Every hex
/// here is the value the matching TV board uses (`TVPokerBoardView.PKTCardFace`),
/// so the same card is the same colour in your hand and on the wall; change
/// one side and change the other.
enum GamePieceColors {
    static let faceWhite = Color.white
    static let faceWhiteEdge = Color(hex: "eef0f4")
    static let cardRedInk = Color(hex: "d61f2c")
    static let cardBlackInk = Color(hex: "121826")
    static let cardBackTop = Color(hex: "1e3a8a")
    static let cardBackBottom = Color(hex: "0b1640")
}

// MARK: - Chrome
//
// Every TV-game controller is built from these pieces, so they carry the
// home screen's look (RumpusStage.swift): the purple party room, this game's
// Rumpo beside its title, one yellow button, and cards that light up when
// they are chosen. Restyling here restyles every controller at once.

struct ControllerShell<Content: View>: View {
    let title: String
    var subtitle: String? = nil
    var secondsLeft: Int? = nil
    @ViewBuilder let content: () -> Content

    var body: some View {
        VStack(spacing: 0) {
            RumpusGameHeader(title: title, subtitle: subtitle) {
                if let secondsLeft, secondsLeft > 0 {
                    ControllerTimerChip(secondsLeft: secondsLeft)
                }
            }
            content()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .background { RumpusStage() }
    }
}

/// Seconds left inside a yellow ring that drains, turning red and beating for
/// the last five, with a tick under the thumb. The full ring is the most
/// seconds this phase has shown, the same as on the TV.
struct ControllerTimerChip: View {
    let secondsLeft: Int

    @State private var full: Int = 0

    private var urgent: Bool { secondsLeft <= 5 }

    private var share: CGFloat {
        guard full > 0 else { return 1 }
        return min(1, max(0, CGFloat(secondsLeft) / CGFloat(full)))
    }

    var body: some View {
        let tint: Color = urgent ? PhonePlayDesign.red : RumpusLook.accent
        ZStack {
            Circle().fill(RumpusLook.night.opacity(0.6))
            Circle().stroke(Color.white.opacity(0.14), lineWidth: 5).padding(2.5)
            Circle()
                .trim(from: 0, to: share)
                .stroke(tint, style: StrokeStyle(lineWidth: 5, lineCap: .round))
                .rotationEffect(.degrees(-90))
                .padding(2.5)
                .animation(.linear(duration: 1), value: share)
            Text("\(secondsLeft)")
                .font(.scaled(size: 18, weight: .black, design: .rounded))
                .monospacedDigit()
                .foregroundStyle(urgent ? PhonePlayDesign.red : Color.white)
                .lineLimit(1)
                .minimumScaleFactor(0.5)
                .contentTransition(.numericText(countsDown: true))
                .animation(.default, value: secondsLeft)
                .padding(9)
        }
        .frame(width: 50, height: 50)
        .scaleEffect(urgent && secondsLeft % 2 == 1 && !RumpusMotion.reduce ? 1.12 : 1)
        .animation(.spring(response: 0.3, dampingFraction: 0.5), value: secondsLeft)
        .onChange(of: secondsLeft, initial: true) { old, new in
            // More time than a moment ago means a new phase began.
            if full == 0 || new > old || new > full { full = new }
            if new < old && new <= 5 && new > 0 { PhonePlayHaptics.tap() }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(secondsLeft) seconds left")
    }
}

/// Nothing to do right now: Rumpo keeps you company, still playing the game,
/// and jumps when the news changes.
struct WaitingState: View {
    let systemIcon: String
    let text: String
    var detail: String? = nil

    @Environment(\.sceneRumpo) private var rumpo
    @State private var cheers: Int = 0

    var body: some View {
        VStack(spacing: 12) {
            if let rumpo {
                RumpoView(art: rumpo, cheers: cheers)
                    .frame(maxWidth: 230, maxHeight: 210)
                    .overlay(alignment: .bottomTrailing) { badge(size: 46) }
            } else {
                badge(size: 96)
            }
            Text(text)
                .font(.scaled(size: 24, weight: .black, design: .rounded))
                .foregroundStyle(Color.white)
                .multilineTextAlignment(.center)
                .contentTransition(.opacity)
            if let detail {
                Text(detail)
                    .font(.scaled(size: 16, weight: .semibold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text2)
                    .multilineTextAlignment(.center)
            }
        }
        .padding(24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .onChange(of: text) { _, _ in cheers += 1 }
    }

    /// The small icon still says which kind of wait this is.
    private func badge(size: CGFloat) -> some View {
        Image(systemName: systemIcon)
            .font(.scaled(size: size * 0.42, weight: .bold, design: .rounded))
            .foregroundStyle(Color.white)
            .frame(width: size, height: size)
            .background(Circle().fill(RumpusLook.sceneTop))
            .overlay(Circle().strokeBorder(Color.white.opacity(0.18), lineWidth: 1))
            .accessibilityHidden(true)
    }
}

/// The primary action button. Yellow, unless it takes something back (red)
/// or is only an extra (`PhonePlayDesign.surface2`).
struct BigButton: View {
    let title: String
    var systemImage: String? = nil
    var tint: Color? = nil
    var enabled: Bool = true
    let action: () -> Void

    var body: some View {
        Button(action: {
            guard enabled else { return }
            PhonePlayHaptics.thump()
            action()
        }) {
            RumpusButtonLabel(title: title, symbol: systemImage,
                              kind: RumpusButtonKind(tint: tint), enabled: enabled)
        }
        .buttonStyle(PhonePlayPressStyle())
        .disabled(!enabled)
        .padding(.horizontal, 20)
    }
}

/// A labelled text field sized for thumb typing.
struct AnswerField: View {
    let placeholder: String
    @Binding var text: String
    var autocapitalize: Bool = true

    var body: some View {
        TextField(placeholder, text: $text)
            .textFieldStyle(.plain)
            .font(.scaled(size: 20, weight: .semibold, design: .rounded))
            .foregroundStyle(Color.white)
            .padding(16)
            .background {
                RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                    .fill(RumpusLook.night.opacity(0.72))
            }
            .overlay(
                RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                    .strokeBorder(text.isEmpty ? Color.white.opacity(0.28) : RumpusLook.accent, lineWidth: 2)
            )
            .tint(RumpusLook.accent)
            .textInputAutocapitalization(autocapitalize ? .words : .never)
            .autocorrectionDisabled()
            .padding(.horizontal, 20)
    }
}

/// A choice row used by every pick-one controller.
struct ChoiceRow: View {
    let text: String
    var detail: String? = nil
    var selected: Bool = false
    var disabled: Bool = false
    let action: () -> Void

    var body: some View {
        Button(action: {
            guard !disabled else { return }
            PhonePlayHaptics.tap()
            action()
        }) {
            HStack(spacing: 12) {
                VStack(alignment: .leading, spacing: 3) {
                    Text(text)
                        .font(.scaled(size: 17, weight: .bold, design: .rounded))
                        .foregroundStyle(disabled && !selected ? Color.white.opacity(0.45) : Color.white)
                        .multilineTextAlignment(.leading)
                    if let detail {
                        Text(detail)
                            .font(.scaled(size: 13, weight: .medium, design: .rounded))
                            .foregroundStyle(PhonePlayDesign.text2)
                    }
                }
                Spacer()
                if selected {
                    Image(systemName: "checkmark.circle.fill")
                        .font(.scaled(size: 22, weight: .bold, design: .rounded))
                        .foregroundStyle(RumpusLook.accent)
                        .transition(.scale.combined(with: .opacity))
                }
            }
            .padding(18)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background { RumpusPanel(radius: PhonePlayDesign.buttonRadius, lit: selected) }
            .animation(PhonePlayDesign.pop, value: selected)
        }
        .buttonStyle(PhonePlayPressStyle())
        .disabled(disabled)
    }
}

extension View {
    /// Sends what is typed (or drawn) when the clock is about to run out.
    /// Losing a finished answer because you had not reached the button was
    /// the least fun way to score nothing.
    func sendsDraft(whenLeft secondsLeft: Int, if ready: Bool, _ send: @escaping () -> Void) -> some View {
        onChange(of: secondsLeft) { old, new in
            guard ready, new < old, new <= 1 else { return }
            send()
        }
    }
}
