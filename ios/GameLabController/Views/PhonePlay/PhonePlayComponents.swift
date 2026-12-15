import SwiftUI

// MARK: - Shared Phone Play building blocks

/// Squashes a little under the finger and springs back.
struct PhonePlayPressStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.95 : 1)
            .brightness(configuration.isPressed ? -0.04 : 0)
            .animation(.spring(response: 0.25, dampingFraction: 0.6), value: configuration.isPressed)
    }
}

/// Back chevron plus a centred title, used on every Phone Play screen.
struct PhonePlayTopBar: View {
    let title: String
    let backTitle: String
    let onBack: () -> Void
    var trailing: AnyView? = nil

    var body: some View {
        ZStack {
            Text(title)
                .font(.scaled(size: 17, weight: .heavy, design: .rounded))
                .foregroundStyle(Color.white)
            HStack {
                Button(action: onBack) {
                    HStack(spacing: 4) {
                        Image(systemName: "chevron.left")
                            .font(.scaled(size: 15, weight: .bold, design: .rounded))
                        Text(backTitle)
                            .font(.scaled(size: 15, weight: .semibold, design: .rounded))
                    }
                    .foregroundStyle(Color.white.opacity(0.75))
                    .padding(.vertical, 8)
                    .padding(.horizontal, 12)
                    .background {
                        RumpusGlassBackground(shape: Capsule()) {
                            Capsule().fill(Color.white.opacity(0.08))
                        }
                    }
                }
                .buttonStyle(PhonePlayPressStyle())
                Spacer()
                if let extra = trailing {
                    extra
                }
            }
        }
        .padding(.horizontal, 16)
        .padding(.top, 8)
        .padding(.bottom, 6)
    }
}

/// The big gradient call-to-action.
struct PhonePlayBigButton: View {
    let title: String
    let symbol: String
    let colors: [Color]
    var enabled: Bool = true
    let action: () -> Void

    var body: some View {
        Button {
            guard enabled else { return }
            PhonePlayHaptics.tap()
            action()
        } label: {
            HStack(spacing: 10) {
                Image(systemName: symbol)
                    .font(.scaled(size: 20, weight: .bold, design: .rounded))
                Text(title)
                    .font(.scaled(size: 20, weight: .heavy, design: .rounded))
            }
            .foregroundStyle(enabled ? Color.white : Color.white.opacity(0.35))
            .frame(maxWidth: .infinity)
            .padding(.vertical, 18)
            .background {
                RumpusGlassBackground(shape: RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous),
                                      tint: enabled ? colors.first : nil) {
                    RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                        .fill(enabled ? PhonePlayDesign.gradient(colors)
                                      : PhonePlayDesign.gradient([Color.white.opacity(0.08),
                                                                  Color.white.opacity(0.08)]))
                }
            }
            .shadow(color: (colors.first ?? .clear).opacity(enabled ? 0.35 : 0), radius: 14, y: 6)
        }
        .buttonStyle(PhonePlayPressStyle())
        .disabled(!enabled)
    }
}

/// A quieter secondary button.
struct PhonePlayGhostButton: View {
    let title: String
    let symbol: String
    let action: () -> Void

    var body: some View {
        Button {
            PhonePlayHaptics.tap()
            action()
        } label: {
            HStack(spacing: 8) {
                Image(systemName: symbol)
                    .font(.scaled(size: 16, weight: .bold, design: .rounded))
                Text(title)
                    .font(.scaled(size: 17, weight: .bold, design: .rounded))
            }
            .foregroundStyle(Color.white.opacity(0.85))
            .frame(maxWidth: .infinity)
            .padding(.vertical, 15)
            .background {
                RumpusGlassBackground(shape: RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)) {
                    RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                        .fill(Color.white.opacity(0.07))
                        .overlay(
                            RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                                .strokeBorder(Color.white.opacity(0.12), lineWidth: 1)
                        )
                }
            }
        }
        .buttonStyle(PhonePlayPressStyle())
    }
}

/// Small rounded label used for section headings.
struct PhonePlaySectionLabel: View {
    let text: String

    var body: some View {
        Text(text.uppercased())
            .font(.scaled(size: 12, weight: .heavy, design: .rounded))
            .tracking(2)
            .foregroundStyle(PhonePlayDesign.text3)
            .frame(maxWidth: .infinity, alignment: .leading)
    }
}

// MARK: - Surface card

/// The quiet dark card every non-game Phone Play surface sits on (join
/// sheet, lobby, results, one-stop panels). `tint` adds a soft wash and
/// a matching hairline.
struct PhonePlaySurfaceCard: ViewModifier {
    var tint: Color? = nil
    var padding: CGFloat = 16

    func body(content: Content) -> some View {
        content
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                    .fill(PhonePlayDesign.surface)
                    .overlay(
                        RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                            .fill(PhonePlayDesign.gradient([(tint ?? .clear).opacity(0.16), Color.clear]))
                    )
            )
            .overlay(
                RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                    .strokeBorder((tint ?? .white).opacity(tint == nil ? 0.06 : 0.3), lineWidth: 1)
            )
    }
}

extension View {
    func phonePlaySurfaceCard(tint: Color? = nil, padding: CGFloat = 16) -> some View {
        modifier(PhonePlaySurfaceCard(tint: tint, padding: padding))
    }
}

// MARK: - Card flip

/// Two faces on one card, turned about the vertical axis. The faces swap
/// exactly halfway through the turn (a near-instant opacity change delayed
/// to the midpoint of an ease-in-out turn), so neither face is ever seen
/// mirrored. No Animatable conformance needed.
struct PhonePlayFlip<Front: View, Back: View>: View {
    let flipped: Bool
    let front: Front
    let back: Back
    var duration: Double = 0.45

    var body: some View {
        ZStack {
            front
                .opacity(flipped ? 0 : 1)
                .animation(.linear(duration: 0.01).delay(duration / 2), value: flipped)
                .rotation3DEffect(.degrees(flipped ? 180 : 0), axis: (x: 0, y: 1, z: 0), perspective: 0.45)
            back
                .opacity(flipped ? 1 : 0)
                .animation(.linear(duration: 0.01).delay(duration / 2), value: flipped)
                .rotation3DEffect(.degrees(flipped ? 0 : -180), axis: (x: 0, y: 1, z: 0), perspective: 0.45)
        }
        .animation(.easeInOut(duration: duration), value: flipped)
    }
}

// MARK: - Idle motion

/// A gentle forever back-and-forth (bob, sway, tilt, breathe) for icons.
struct PhonePlayIdleMotion: ViewModifier {
    var dx: CGFloat = 0
    var dy: CGFloat = 0
    var degrees: Double = 0
    var tilt: Double = 0
    var scale: CGFloat = 0
    var duration: Double = 1.4

    @State private var on: Bool = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func body(content: Content) -> some View {
        content
            .rotation3DEffect(.degrees(on ? tilt : -tilt), axis: (x: 1, y: 0, z: 0))
            .rotationEffect(.degrees(on ? degrees : -degrees))
            .scaleEffect(on ? 1 + scale : 1 - scale)
            .offset(x: on ? dx : -dx, y: on ? dy : -dy)
            .onAppear {
                // Idle wobble is decoration; skip it when Reduce Motion is on.
                guard !reduceMotion else { return }
                withAnimation(.easeInOut(duration: duration).repeatForeverUnlessReduced(autoreverses: true)) {
                    on = true
                }
            }
    }
}

extension View {
    func phonePlayIdle(dx: CGFloat = 0, dy: CGFloat = 0, degrees: Double = 0, tilt: Double = 0,
                       scale: CGFloat = 0, duration: Double = 1.4) -> some View {
        modifier(PhonePlayIdleMotion(dx: dx, dy: dy, degrees: degrees, tilt: tilt,
                                     scale: scale, duration: duration))
    }
}

// MARK: - Tap-and-hold to reveal

/// Hold a finger on the card to flip it and see the secret; let go and it
/// flips back. `onRevealed` fires the first time it is held.
struct HoldToRevealCard<Secret: View>: View {
    let accent: Color
    let prompt: String
    let onRevealed: () -> Void
    let secret: Secret

    @State private var holding: Bool = false

    init(accent: Color, prompt: String = "Hold to reveal",
         onRevealed: @escaping () -> Void, @ViewBuilder secret: () -> Secret) {
        self.accent = accent
        self.prompt = prompt
        self.onRevealed = onRevealed
        self.secret = secret()
    }

    var body: some View {
        PhonePlayFlip(flipped: holding, front: frontFace, back: backFace, duration: 0.36)
            .frame(maxWidth: .infinity)
            .frame(height: 320)
            .contentShape(Rectangle())
            .gesture(
                DragGesture(minimumDistance: 0)
                    .onChanged { _ in
                        if !holding {
                            holding = true
                            PhonePlayHaptics.rigid()
                            onRevealed()
                        }
                    }
                    .onEnded { _ in
                        holding = false
                    }
            )
    }

    private var frontFace: some View {
        RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
            .fill(PhonePlayDesign.gradient([accent.opacity(0.9), accent.opacity(0.45)]))
            .overlay(
                VStack(spacing: 16) {
                    Image(systemName: "hand.tap.fill")
                        .font(.scaled(size: 54, weight: .bold, design: .rounded))
                        .foregroundStyle(Color.white)
                        .symbolEffect(.pulse, options: .repeating)
                    Text(prompt)
                        .font(.scaled(size: 26, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white)
                    Text("Keep it hidden from everyone else")
                        .font(.scaled(size: 15, weight: .semibold, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.75))
                }
                .padding(24)
            )
            .shadow(color: accent.opacity(0.4), radius: 20, y: 10)
    }

    private var backFace: some View {
        RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
            .fill(PhonePlayDesign.surface2)
            .overlay(
                RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                    .strokeBorder(accent.opacity(0.7), lineWidth: 2)
            )
            .overlay(secret.padding(24))
    }
}

// MARK: - Pass the phone, then reveal

/// "Pass to NAME" -> "I'm NAME" -> hold to reveal -> "Hide and pass on".
/// The caller should give this view `.id(index)` so its state resets for
/// every player.
struct PassAndRevealView<Secret: View>: View {
    let name: String
    let index: Int
    let total: Int
    let accent: Color
    let doneTitle: String
    let onDone: () -> Void
    let secret: Secret

    @State private var confirmed: Bool = false
    @State private var peeked: Bool = false

    init(name: String, index: Int, total: Int, accent: Color,
         doneTitle: String = "Hide it and pass on",
         onDone: @escaping () -> Void, @ViewBuilder secret: () -> Secret) {
        self.name = name
        self.index = index
        self.total = total
        self.accent = accent
        self.doneTitle = doneTitle
        self.onDone = onDone
        self.secret = secret()
    }

    var body: some View {
        VStack(spacing: 22) {
            Text("PLAYER \(index + 1) OF \(total)")
                .font(.scaled(size: 13, weight: .heavy, design: .rounded))
                .tracking(2)
                .foregroundStyle(PhonePlayDesign.text3)

            if confirmed {
                revealStep
                    .transition(.asymmetric(insertion: .scale(scale: 0.85).combined(with: .opacity),
                                            removal: .opacity))
            } else {
                passStep
                    .transition(.opacity)
            }
        }
        .padding(.horizontal, 24)
        .animation(PhonePlayDesign.pop, value: confirmed)
        .animation(PhonePlayDesign.pop, value: peeked)
    }

    private var passStep: some View {
        VStack(spacing: 26) {
            Spacer(minLength: 10)
            Image(systemName: "iphone.and.arrow.forward")
                .font(.scaled(size: 64, weight: .bold, design: .rounded))
                .foregroundStyle(PhonePlayDesign.gradient([accent, .white]))
                .phonePlayIdle(dx: 10, duration: 0.9)
            VStack(spacing: 6) {
                Text("Pass the phone to")
                    .font(.scaled(size: 20, weight: .semibold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text2)
                Text(name)
                    .font(.scaled(size: 48, weight: .black, design: .rounded))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                    .minimumScaleFactor(0.4)
            }
            Spacer(minLength: 10)
            PhonePlayBigButton(title: "I am \(name)", symbol: "hand.raised.fill",
                               colors: [accent, accent.opacity(0.6)]) {
                confirmed = true
            }
        }
    }

    private var revealStep: some View {
        VStack(spacing: 24) {
            Text(name)
                .font(.scaled(size: 30, weight: .black, design: .rounded))
                .foregroundStyle(Color.white)
                .lineLimit(1)
                .minimumScaleFactor(0.5)
            HoldToRevealCard(accent: accent, onRevealed: { peeked = true }) {
                secret
            }
            if peeked {
                PhonePlayBigButton(title: doneTitle, symbol: "eye.slash.fill",
                                   colors: [PhonePlayDesign.surface2, PhonePlayDesign.surface2]) {
                    onDone()
                }
                .transition(.move(edge: .bottom).combined(with: .opacity))
            } else {
                Text("Only \(name) should be looking")
                    .font(.scaled(size: 15, weight: .semibold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text3)
            }
        }
    }
}

// MARK: - Player names editor

/// Add, remove and reorder-free list of names, clamped to `range`.
struct PhonePlayNamesEditor: View {
    @Binding var names: [String]
    let range: ClosedRange<Int>
    let accent: Color

    @State private var draft: String = ""
    @FocusState private var focused: Bool

    var body: some View {
        VStack(spacing: 12) {
            HStack {
                PhonePlaySectionLabel(text: "Players")
                Text("\(names.count) / \(range.upperBound)")
                    .font(.scaled(size: 13, weight: .bold, design: .rounded))
                    .foregroundStyle(names.count >= range.lowerBound ? accent : PhonePlayDesign.text3)
            }

            ForEach(Array(names.enumerated()), id: \.offset) { pair in
                nameRow(index: pair.offset, name: pair.element)
            }

            if names.count < range.upperBound {
                addRow
            }

            if names.count < range.lowerBound {
                Text("Add at least \(range.lowerBound) players")
                    .font(.scaled(size: 14, weight: .semibold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text3)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
        .animation(PhonePlayDesign.smooth, value: names)
    }

    private func nameRow(index: Int, name: String) -> some View {
        HStack(spacing: 12) {
            Text("\(index + 1)")
                .font(.scaled(size: 15, weight: .heavy, design: .rounded))
                .foregroundStyle(Color.black)
                .frame(width: 30, height: 30)
                .background(Circle().fill(accent))
            Text(name)
                .font(.scaled(size: 18, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white)
                .lineLimit(1)
            Spacer()
            Button {
                PhonePlayHaptics.tap()
                remove(at: index)
            } label: {
                Image(systemName: "minus.circle.fill")
                    .font(.scaled(size: 22, weight: .regular, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.35))
                    .frame(width: 44, height: 44)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .padding(.vertical, -11) // bigger tap area, same row height
            .accessibilityLabel("Remove")
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
        .background(RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
            .fill(PhonePlayDesign.surface))
        .transition(.asymmetric(insertion: .move(edge: .top).combined(with: .opacity),
                                removal: .scale(scale: 0.8).combined(with: .opacity)))
    }

    private var addRow: some View {
        HStack(spacing: 10) {
            TextField("", text: $draft)
                .placeholder(when: draft.isEmpty) {
                    Text("Add a name")
                        .foregroundStyle(Color.white.opacity(0.25))
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                .font(.scaled(size: 18, weight: .semibold, design: .rounded))
                .foregroundStyle(Color.white)
                .textInputAutocapitalization(.words)
                .autocorrectionDisabled()
                .submitLabel(.done)
                .focused($focused)
                .onSubmit { add() }
                .onChange(of: draft) { _, newValue in
                    if newValue.count > 16 { draft = String(newValue.prefix(16)) }
                }
            Button {
                add()
            } label: {
                Image(systemName: "plus.circle.fill")
                    .font(.scaled(size: 30, weight: .regular, design: .rounded))
                    .foregroundStyle(canAdd ? accent : Color.white.opacity(0.2))
                    .frame(width: 44, height: 44)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .padding(.vertical, -7) // bigger tap area, same row height
            .accessibilityLabel("Add")
            .disabled(!canAdd)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 8)
        .background(
            RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
                .strokeBorder(Color.white.opacity(0.14), style: StrokeStyle(lineWidth: 1.5, dash: [6, 5]))
        )
    }

    private var trimmedDraft: String {
        draft.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private var canAdd: Bool {
        let name = trimmedDraft
        guard !name.isEmpty, names.count < range.upperBound else { return false }
        return !names.contains(where: { $0.lowercased() == name.lowercased() })
    }

    private func add() {
        guard canAdd else { return }
        PhonePlayHaptics.tap()
        names.append(trimmedDraft)
        draft = ""
        focused = true
    }

    private func remove(at index: Int) {
        guard names.indices.contains(index) else { return }
        names.remove(at: index)
    }
}

// MARK: - Choice chip

/// One option in a row of mutually exclusive choices (levels, modes).
struct PhonePlayChip: View {
    let title: String
    var subtitle: String? = nil
    let selected: Bool
    let colors: [Color]
    let action: () -> Void

    var body: some View {
        Button {
            PhonePlayHaptics.tap()
            action()
        } label: {
            VStack(spacing: 2) {
                Text(title)
                    .font(.scaled(size: 16, weight: .heavy, design: .rounded))
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
                if let subtitle {
                    Text(subtitle)
                        .font(.scaled(size: 11, weight: .bold, design: .rounded))
                        .lineLimit(1)
                        .minimumScaleFactor(0.7)
                        .opacity(0.8)
                }
            }
            .foregroundStyle(selected ? Color.white : PhonePlayDesign.text2)
            .frame(maxWidth: .infinity)
            .padding(.vertical, subtitle == nil ? 14 : 10)
            .padding(.horizontal, 6)
            .background {
                RumpusGlassBackground(shape: RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous),
                                      tint: selected ? colors.first : nil) {
                    RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
                        .fill(selected ? PhonePlayDesign.gradient(colors)
                                       : PhonePlayDesign.gradient([PhonePlayDesign.surface,
                                                                   PhonePlayDesign.surface]))
                }
            }
        }
        .buttonStyle(PhonePlayPressStyle())
        .animation(PhonePlayDesign.pop, value: selected)
    }
}

// MARK: - Fresh AI cards button

/// Asks the server for a few AI-written cards. Offline it just spins for
/// a moment and settles back; the bundled cards always work.
struct PhonePlayAIButton: View {
    let state: PhonePlayAIState
    let accent: Color
    var title: String = "Fresh AI cards"
    let action: () -> Void

    private var label: String {
        switch state {
        case .idle:           return title
        case .loading:        return "Writing new cards..."
        case .added(let n):   return n == 1 ? "1 new card added" : "\(n) new cards added"
        }
    }

    private var symbol: String {
        switch state {
        case .idle:    return "sparkles"
        case .loading: return "hourglass"
        case .added:   return "checkmark.seal.fill"
        }
    }

    var body: some View {
        Button {
            guard state != .loading else { return }
            PhonePlayHaptics.tap()
            action()
        } label: {
            HStack(spacing: 8) {
                if state == .loading {
                    ProgressView()
                        .tint(accent)
                        .controlSize(.small)
                } else {
                    Image(systemName: symbol)
                        .font(.scaled(size: 15, weight: .bold, design: .rounded))
                        .foregroundStyle(accent)
                }
                Text(label)
                    .font(.scaled(size: 15, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.85))
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 13)
            .background(
                RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
                    .fill(accent.opacity(0.1))
                    .overlay(
                        RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
                            .strokeBorder(accent.opacity(0.35), lineWidth: 1)
                    )
            )
        }
        .buttonStyle(PhonePlayPressStyle())
        .disabled(state == .loading)
        .animation(PhonePlayDesign.smooth, value: state)
    }
}

// MARK: - Time formatting

enum PhonePlayTime {
    static func clock(_ seconds: Int) -> String {
        let s = max(0, seconds)
        return String(format: "%d:%02d", s / 60, s % 60)
    }
}


// MARK: - How to play card

/// A short numbered "how it plays" list for a game's setup screen.
struct PhonePlayHowToCard: View {
    let steps: [String]
    var accent: Color = PhonePlayDesign.cyan

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Label("How it plays", systemImage: "questionmark.circle.fill")
                .font(.scaled(size: 15, weight: .heavy, design: .rounded))
                .foregroundStyle(accent)
            ForEach(Array(steps.enumerated()), id: \.offset) { pair in
                HStack(alignment: .top, spacing: 10) {
                    Text("\(pair.offset + 1)")
                        .font(.scaled(size: 12, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.black)
                        .frame(width: 22, height: 22)
                        .background(Circle().fill(accent))
                    Text(pair.element)
                        .font(.scaled(size: 14, weight: .semibold, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.85))
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(16)
        .background(RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
            .fill(Color.white.opacity(0.06)))
    }
}
