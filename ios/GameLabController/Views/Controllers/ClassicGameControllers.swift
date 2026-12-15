import SwiftUI
import UIKit

// MARK: - Shared chrome (Phone Play look)
//
// The classic controllers predate ControllerShell and several of them need
// a trailing item in the header (a disc, a score, a chip count), which
// ControllerShell has no slot for. ClassicShell is the same header card,
// backdrop and type as ControllerShell, plus that trailing slot.

private struct ClassicShell<Trailing: View, Content: View>: View {
    let title: String
    var subtitle: String? = nil
    /// A soft wash of colour from the top of the screen (Mafia's day/night).
    var glow: Color = .clear
    @ViewBuilder let trailing: () -> Trailing
    @ViewBuilder let content: () -> Content

    var body: some View {
        VStack(spacing: 0) {
            HStack(alignment: .center, spacing: 12) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(title)
                        .font(.scaled(size: 20, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white)
                        .lineLimit(1)
                        .minimumScaleFactor(0.7)
                    if let subtitle {
                        Text(subtitle)
                            .font(.scaled(size: 13, weight: .semibold, design: .rounded))
                            .foregroundStyle(PhonePlayDesign.text2)
                            .lineLimit(1)
                            .minimumScaleFactor(0.8)
                    }
                }
                Spacer(minLength: 8)
                trailing()
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 14)
            .background(
                RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                    .fill(PhonePlayDesign.surface)
                    .padding(.horizontal, 10)
            )
            .padding(.top, 6)

            content()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .background(
            ZStack {
                PhonePlayDesign.bg
                LinearGradient(colors: [glow.opacity(0.16), Color.clear],
                               startPoint: .top, endPoint: .center)
            }
            .ignoresSafeArea()
        )
    }
}

/// A rounded status capsule: "Your move", "Waiting for Priya", hints.
private struct ClassicPill: View {
    let text: String
    var systemImage: String? = nil
    var tint: Color = PhonePlayDesign.text2

    var body: some View {
        HStack(spacing: 8) {
            if let systemImage {
                Image(systemName: systemImage)
                    .font(.scaled(size: 14, weight: .bold, design: .rounded))
            }
            Text(text)
                .font(.scaled(size: 15, weight: .bold, design: .rounded))
                .multilineTextAlignment(.center)
                .lineLimit(2)
                .minimumScaleFactor(0.8)
        }
        .foregroundStyle(tint)
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .background(Capsule().fill(tint.opacity(0.14)))
    }
}

/// Small number-over-label badge for the header's trailing slot.
private struct ClassicStatBadge: View {
    let value: String
    let label: String
    var tint: Color = PhonePlayDesign.cyan

    var body: some View {
        VStack(spacing: 0) {
            Text(value)
                .font(.scaled(size: 20, weight: .heavy, design: .rounded).monospacedDigit())
                .foregroundStyle(tint)
                .contentTransition(.numericText())
            Text(label)
                .font(.scaled(size: 10, weight: .heavy, design: .rounded))
                .tracking(1)
                .foregroundStyle(PhonePlayDesign.text3)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
        .background(
            RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
                .fill(tint.opacity(0.12))
        )
        .animation(PhonePlayDesign.pop, value: value)
    }
}

/// The big gently-bobbing icon used for "sleeping", "eliminated", "won".
private struct ClassicHero: View {
    let systemImage: String
    let tint: Color
    var size: CGFloat = 110

    var body: some View {
        ZStack {
            Circle()
                .fill(PhonePlayDesign.gradient([tint.opacity(0.6), tint.opacity(0.25)]))
                .frame(width: size, height: size)
            Image(systemName: systemImage)
                .font(.scaled(size: size * 0.44, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white)
        }
        .shadow(color: tint.opacity(0.35), radius: 18, y: 8)
        .phonePlayIdle(dy: 4, scale: 0.03, duration: 1.6)
    }
}

/// A full-width pick-one row (vote, target, accuse) with a tint per role.
private struct ClassicPickRow: View {
    let text: String
    let tint: Color
    var selected: Bool = false
    /// Shown next to the check mark when selected ("Your vote").
    var badge: String? = nil
    /// Trailing icon when not selected.
    var systemImage: String? = nil
    let action: () -> Void

    var body: some View {
        Button {
            PhonePlayHaptics.tap()
            action()
        } label: {
            HStack(spacing: 12) {
                Text(text)
                    .font(.scaled(size: 17, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
                Spacer(minLength: 8)
                if selected {
                    HStack(spacing: 5) {
                        Image(systemName: "checkmark.circle.fill")
                        if let badge {
                            Text(badge)
                        }
                    }
                    .font(.scaled(size: 14, weight: .heavy, design: .rounded))
                    .foregroundStyle(tint)
                    .transition(.scale.combined(with: .opacity))
                } else if let systemImage {
                    Image(systemName: systemImage)
                        .font(.scaled(size: 16, weight: .bold, design: .rounded))
                        .foregroundStyle(tint.opacity(0.85))
                }
            }
            .padding(.horizontal, 18)
            .padding(.vertical, 16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(
                RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                    .fill(selected ? tint.opacity(0.2) : PhonePlayDesign.surface)
            )
            .overlay(
                RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                    .strokeBorder(selected ? tint : Color.white.opacity(0.06),
                                  lineWidth: selected ? 2 : 1)
            )
            .animation(PhonePlayDesign.pop, value: selected)
        }
        .buttonStyle(PhonePlayPressStyle())
    }
}

/// Scrolls when the content is taller than the screen (a long player list,
/// a long guess history) and centres it vertically when it is not.
private struct ClassicCenteredScroll<Content: View>: View {
    @ViewBuilder let content: () -> Content

    var body: some View {
        GeometryReader { geo in
            ScrollView {
                content()
                    .frame(maxWidth: .infinity, minHeight: geo.size.height)
            }
            .scrollBounceBehavior(.basedOnSize)
        }
    }
}

private extension View {
    /// The standard Phone Play surface card behind a panel.
    func classicCard(_ fill: Color = PhonePlayDesign.surface) -> some View {
        background(
            RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                .fill(fill)
        )
    }
}

// MARK: - Four in a Row Controller

/// Phone palette for the server's disc colour ids (matches the TV board).
private struct Connect4PhonePalette {
    let base: Color
    let light: Color
    let dark: Color

    static func of(_ id: String) -> Connect4PhonePalette {
        switch id {
        case "red":
            return Connect4PhonePalette(base: Color(hex: "e8283b"), light: Color(hex: "ff8a8f"), dark: Color(hex: "7a0b16"))
        case "yellow":
            return Connect4PhonePalette(base: Color(hex: "ffc61a"), light: Color(hex: "fff1a8"), dark: Color(hex: "9a6a00"))
        case "green":
            return Connect4PhonePalette(base: Color(hex: "1fc96b"), light: Color(hex: "9cf5c2"), dark: Color(hex: "0a6634"))
        case "blue":
            return Connect4PhonePalette(base: Color(hex: "35b4ff"), light: Color(hex: "c4ecff"), dark: Color(hex: "0b5c9e"))
        default:
            return Connect4PhonePalette(base: Color(hex: "8a94a6"), light: Color(hex: "d5dbe6"), dark: Color(hex: "3c4454"))
        }
    }
}

/// Small glossy disc, same look as the TV's.
private struct Connect4PhoneDisc: View {
    let colorID: String
    let size: CGFloat

    var body: some View {
        let palette = Connect4PhonePalette.of(colorID)
        return ZStack {
            Circle()
                .fill(
                    RadialGradient(colors: [palette.light, palette.base, palette.dark],
                                   center: UnitPoint(x: 0.36, y: 0.30),
                                   startRadius: 0, endRadius: size * 0.72)
                )
            Circle()
                .strokeBorder(palette.dark.opacity(0.75), lineWidth: max(1, size * 0.05))
            Ellipse()
                .fill(
                    LinearGradient(colors: [Color.white.opacity(0.75), Color.white.opacity(0.0)],
                                   startPoint: .top, endPoint: .bottom)
                )
                .frame(width: size * 0.52, height: size * 0.30)
                .offset(x: -size * 0.09, y: -size * 0.23)
        }
        .frame(width: size, height: size)
        .shadow(color: Color.black.opacity(0.4), radius: size * 0.06, x: 0, y: size * 0.05)
    }
}

/// Aim by dragging (or tapping) across the column strip; the disc drops
/// when you let go. The strip sizes itself to however many columns the
/// board has (7, 9 or 10) and is disabled while it isn't your turn.
struct Connect4ControllerView: View {
    let privateData: [String: Any]
    let onAction: (String, [String: Any]) -> Void

    @State private var aimedCol: Int? = nil
    /// The column this phone just dropped into. The disc falls down that
    /// column at once, so the player sees the move land without waiting for
    /// the TV round trip; the strip is locked until it has finished.
    @State private var droppingCol: Int? = nil
    @State private var dropToken = 0

    private var isMyTurn: Bool { privateData["isMyTurn"] as? Bool ?? false }
    private var myColor: String { privateData["color"] as? String ?? "red" }
    private var columnCount: Int {
        let cols: Int = privateData["cols"] as? Int ?? 7
        return min(max(cols, 1), 16)
    }
    private var columnsFull: Set<Int> {
        Set((privateData["fullColumns"] as? [Int]) ?? [])
    }
    private var currentName: String { privateData["currentPlayerName"] as? String ?? "" }
    private var currentColor: String { privateData["currentColor"] as? String ?? "" }
    private var turnOrder: [String] { privateData["turnOrder"] as? [String] ?? [] }
    private var colors: [String: String] { privateData["colors"] as? [String: String] ?? [:] }
    private var currentID: String { privateData["currentPlayerID"] as? String ?? "" }

    var body: some View {
        ClassicShell(title: "Four in a Row",
                     subtitle: "You are \(myColor.capitalized)",
                     trailing: {
                         Connect4PhoneDisc(colorID: myColor, size: 32)
                             .phonePlayIdle(dy: 2, duration: 1.4)
                     }) {
            VStack(spacing: 0) {
                Spacer(minLength: 12)
                statusLine
                    .padding(.bottom, 18)
                columnPicker
                    .padding(12)
                    .classicCard()
                    .padding(.horizontal, 14)
                turnOrderStrip
                    .padding(.top, 18)
                Spacer(minLength: 12)
            }
            .animation(PhonePlayDesign.pop, value: isMyTurn)
        }
        .onChange(of: isMyTurn) { _, mine in
            if !mine { aimedCol = nil }
            if mine { PhonePlayHaptics.thump() }
        }
    }

    // MARK: Status

    @ViewBuilder
    private var statusLine: some View {
        if droppingCol != nil {
            Text("Dropped!")
                .font(.scaled(size: 30, weight: .black, design: .rounded))
                .foregroundStyle(Connect4PhonePalette.of(myColor).light)
                .transition(.opacity)
        } else if isMyTurn {
            VStack(spacing: 4) {
                Text("Your move!")
                    .font(.scaled(size: 30, weight: .black, design: .rounded))
                    .foregroundStyle(Connect4PhonePalette.of(myColor).light)
                Text("Touch a column, slide to aim, lift to drop")
                    .font(.scaled(size: 14, weight: .semibold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text3)
            }
            .transition(.scale(scale: 0.85).combined(with: .opacity))
        } else if !currentName.isEmpty {
            HStack(spacing: 10) {
                if !currentColor.isEmpty {
                    Connect4PhoneDisc(colorID: currentColor, size: 20)
                }
                Text("Waiting for \(currentName)")
                    .font(.scaled(size: 15, weight: .bold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text2)
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .background(Capsule().fill(PhonePlayDesign.surface))
            .transition(.opacity)
        } else {
            ClassicPill(text: "Waiting...", systemImage: "hourglass")
                .transition(.opacity)
        }
    }

    // MARK: Column picker

    private var columnPicker: some View {
        GeometryReader { geo in
            pickerStrip(width: geo.size.width)
        }
        .frame(height: 260)
        .opacity(isMyTurn || droppingCol != nil ? 1.0 : 0.35)
        .allowsHitTesting(isMyTurn && droppingCol == nil)
        .animation(.easeInOut(duration: 0.2), value: isMyTurn)
    }

    private func pickerStrip(width: CGFloat) -> some View {
        let count: Int = columnCount
        let spacing: CGFloat = count > 8 ? 4 : 6
        let totalSpacing: CGFloat = spacing * CGFloat(max(count - 1, 0))
        let colWidth: CGFloat = max(10, (width - totalSpacing) / CGFloat(max(count, 1)))
        return HStack(spacing: spacing) {
            ForEach(0..<count, id: \.self) { col in
                columnView(col: col, width: colWidth)
            }
        }
        .frame(width: width, height: 260, alignment: .center)
        .contentShape(Rectangle())
        .gesture(
            DragGesture(minimumDistance: 0)
                .onChanged { value in
                    aim(at: value.location.x, colWidth: colWidth, spacing: spacing)
                }
                .onEnded { value in
                    aim(at: value.location.x, colWidth: colWidth, spacing: spacing)
                    releaseDrop()
                }
        )
    }

    private func columnView(col: Int, width: CGFloat) -> some View {
        let full: Bool = columnsFull.contains(col)
        let aimed: Bool = aimedCol == col && !full
        let palette = Connect4PhonePalette.of(myColor)
        let discSize: CGFloat = min(width * 0.9, 34)
        let radius: CGFloat = min(12, width * 0.32)
        return VStack(spacing: 6) {
            ZStack {
                if aimed {
                    Connect4PhoneDisc(colorID: myColor, size: discSize)
                        .transition(.move(edge: .top).combined(with: .opacity))
                }
            }
            .frame(height: 36)
            RoundedRectangle(cornerRadius: radius, style: .continuous)
                .fill(columnFill(full: full, aimed: aimed, palette: palette))
                .overlay(
                    RoundedRectangle(cornerRadius: radius, style: .continuous)
                        .strokeBorder(aimed ? palette.light.opacity(0.9) : Color.white.opacity(0.08),
                                      lineWidth: aimed ? 2 : 1)
                )
                .overlay(
                    full ? Image(systemName: "xmark")
                        .font(.scaled(size: 11, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white.opacity(0.25)) : nil
                )
                .shadow(color: aimed ? palette.base.opacity(0.45) : .clear, radius: 10, y: 4)
                .overlay(alignment: .top) {
                    if droppingCol == col {
                        Connect4FallingDisc(colorID: myColor, size: discSize, distance: 260 - 36 - 6 - 18 - discSize)
                            .id(dropToken)
                    }
                }
            Text("\(col + 1)")
                .font(.scaled(size: 12, weight: .heavy, design: .rounded))
                .foregroundStyle(aimed ? Color.white : PhonePlayDesign.text3)
        }
        .frame(width: width)
        .animation(PhonePlayDesign.pop, value: aimed)
    }

    private func columnFill(full: Bool, aimed: Bool, palette: Connect4PhonePalette) -> LinearGradient {
        if full {
            return LinearGradient(colors: [Color.white.opacity(0.03), Color.white.opacity(0.03)],
                                  startPoint: .top, endPoint: .bottom)
        }
        if aimed {
            return LinearGradient(colors: [palette.base.opacity(0.75), palette.dark.opacity(0.55)],
                                  startPoint: .top, endPoint: .bottom)
        }
        return LinearGradient(colors: [PhonePlayDesign.blue.opacity(0.32), PhonePlayDesign.indigo.opacity(0.18)],
                              startPoint: .top, endPoint: .bottom)
    }

    // MARK: Turn order

    @ViewBuilder
    private var turnOrderStrip: some View {
        if !turnOrder.isEmpty {
            HStack(spacing: 12) {
                ForEach(Array(turnOrder.enumerated()), id: \.offset) { item in
                    turnDot(playerID: item.element)
                }
            }
            .padding(.horizontal, 18)
            .padding(.vertical, 10)
            .background(Capsule().fill(PhonePlayDesign.surface))
            .animation(PhonePlayDesign.pop, value: currentID)
        }
    }

    private func turnDot(playerID: String) -> some View {
        let isCurrent: Bool = playerID == currentID
        let colorID: String = colors[playerID] ?? ""
        return Connect4PhoneDisc(colorID: colorID, size: isCurrent ? 26 : 18)
            .opacity(isCurrent ? 1.0 : 0.5)
            .overlay(
                Circle()
                    .strokeBorder(Color.white.opacity(isCurrent ? 0.9 : 0.0), lineWidth: 2)
                    .padding(-4)
            )
    }

    // MARK: Actions

    private func aim(at x: CGFloat, colWidth: CGFloat, spacing: CGFloat) {
        let pitch: CGFloat = colWidth + spacing
        guard pitch > 0 else { return }
        let raw: Int = Int((x / pitch).rounded(.down))
        let col: Int = min(max(raw, 0), columnCount - 1)
        if col != aimedCol {
            aimedCol = col
            UISelectionFeedbackGenerator().selectionChanged()
        }
    }

    private func releaseDrop() {
        guard isMyTurn, let col = aimedCol, !columnsFull.contains(col) else {
            aimedCol = nil
            return
        }
        aimedCol = nil
        PhonePlayHaptics.rigid()
        dropToken += 1
        let token: Int = dropToken
        droppingCol = col
        onAction("drop", ["column": col])
        // Unlock again shortly, even if the server turned the move down.
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.1) {
            if dropToken == token { droppingCol = nil }
        }
    }
}

/// A disc that drops down its column the instant a move is sent.
private struct Connect4FallingDisc: View {
    let colorID: String
    let size: CGFloat
    let distance: CGFloat

    @State private var y: CGFloat = 0
    @State private var opacity: Double = 1

    var body: some View {
        Connect4PhoneDisc(colorID: colorID, size: size)
            .offset(y: y)
            .opacity(opacity)
            .onAppear {
                withAnimation(.easeIn(duration: 0.28)) { y = max(distance, 40) }
                withAnimation(.easeOut(duration: 0.25).delay(0.3)) { opacity = 0 }
            }
    }
}

// MARK: - Roulette Controller

/// Reported directly from on-device testing: "controls on the adding the bets
/// is little cropped where delete options is not highlighted."
///
/// The cause was a fixed-width row that could not fit on a narrow phone. The
/// chip selector laid out four `.frame(width: 64)` buttons plus 3×10pt of
/// spacing (286pt), a `Spacer()`, and the Clear button — all inside a
/// `.padding(.horizontal, 20)`, with the Clear button carrying a *further*
/// `.padding(.trailing, 20)` of its own. On a 375pt-wide phone only 335pt is
/// available, so the Spacer collapsed to zero and Clear was pushed off the
/// right edge: cropped, and (as a 12pt red-at-70% caption with no background)
/// unreadable and effectively untappable even where it wasn't.
///
/// The layout is now built so nothing can overflow at any width:
///   * Chips share the row equally (`maxWidth: .infinity`) instead of each
///     claiming a fixed 64pt, so four of them fit any iPhone down to an SE.
///   * Clear gets its own full-width row — a real destructive button with a
///     44pt-plus tap target, an icon, a label and the amount it will refund —
///     so it can never be squeezed out by a neighbour again.
///   * Exactly one horizontal padding is applied, on the scroll content, so
///     no child can double up and push itself past the edge.
///   * Spin lives in a fixed bottom bar outside the ScrollView, so it stays
///     reachable without scrolling past nine bet tiles, and sits above the
///     home indicator rather than under it.
struct RouletteControllerView: View {
    let privateData: [String: Any]
    let onAction: (String, [String: Any]) -> Void

    private var chips: Int { privateData["chips"] as? Int ?? 100 }

    /// Defensive about the wire type: a JSON object arrives as `[String: Any]`
    /// holding bridged `NSNumber`s, and a straight `as? [String: Int]` is the
    /// kind of cast that fails silently and would leave Spin permanently
    /// disabled with no clue why.
    private var currentBets: [String: Int] {
        if let typed = privateData["bets"] as? [String: Int] { return typed }
        guard let raw = privateData["bets"] as? [String: Any] else { return [:] }
        return raw.compactMapValues { $0 as? Int }
    }

    private var isSpinning: Bool { privateData["isSpinning"] as? Bool ?? false }
    private var lastResult: Int? { privateData["lastResult"] as? Int }

    private var stakedTotal: Int { currentBets.values.reduce(0, +) }
    private var hasBets: Bool { stakedTotal > 0 }

    @State private var selectedChip = 5

    private let chipValues = [1, 5, 25, 100]
    // These ids are the server's contract: RouletteEngine only accepts a
    // `target` that is a key of ROULETTE_PAYOUTS, and an `amount` that is a
    // positive Int no larger than the player's chips.
    private let betTargets: [(String, String)] = [
        ("red", "Red"), ("black", "Black"),
        ("odd", "Odd"), ("even", "Even"),
        ("1-12", "1st 12"), ("13-24", "2nd 12"), ("25-36", "3rd 12"),
        ("low", "1–18"), ("high", "19–36"),
    ]

    var body: some View {
        ClassicShell(title: "Roulette",
                     subtitle: isSpinning ? "The wheel is spinning"
                                          : (hasBets ? "Staked $\(stakedTotal)" : "Place your bets"),
                     trailing: { headerTrailing }) {
            VStack(spacing: 0) {
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        chipSelector
                        clearButton
                        numberGrid
                        betGrid
                    }
                    // The one and only horizontal inset in this screen. Every row
                    // below is width-flexible, so nothing can extend past it.
                    .padding(.horizontal, 20)
                    .padding(.top, 16)
                    .padding(.bottom, 24)
                }
                // Never bounce past the top on a screen this short — the header is
                // pinned, so a rubber-band there just looks like a glitch.
                .scrollBounceBehavior(.basedOnSize)

                spinBar
            }
        }
    }

    // MARK: Sections

    private var headerTrailing: some View {
        HStack(spacing: 10) {
            if let result = lastResult {
                Text("Last \(result)")
                    .font(.scaled(size: 13, weight: .heavy, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.yellow)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(Capsule().fill(PhonePlayDesign.yellow.opacity(0.15)))
                    .lineLimit(1)
                    .fixedSize()
                    .transition(.scale.combined(with: .opacity))
            }

            Text("$\(chips)")
                .font(.scaled(size: 20, weight: .heavy, design: .rounded).monospacedDigit())
                .foregroundStyle(PhonePlayDesign.green)
                .contentTransition(.numericText())
                .lineLimit(1)
                .fixedSize()
        }
        .animation(PhonePlayDesign.pop, value: chips)
        .animation(PhonePlayDesign.pop, value: lastResult)
    }

    private var chipSelector: some View {
        VStack(alignment: .leading, spacing: 8) {
            PhonePlaySectionLabel(text: "Chip value")

            HStack(spacing: 10) {
                ForEach(chipValues, id: \.self) { val in
                    let affordable = val <= chips && !isSpinning
                    let selected = selectedChip == val
                    Button(action: {
                        PhonePlayHaptics.tap()
                        selectedChip = val
                    }) {
                        Text("$\(val)")
                            .font(.scaled(size: 17, weight: .heavy, design: .rounded))
                            // Equal shares of whatever width the phone has —
                            // this is what stops the row overflowing at all.
                            .frame(maxWidth: .infinity, minHeight: 48)
                            .background(
                                RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
                                    .fill(selected
                                          ? PhonePlayDesign.gradient([PhonePlayDesign.yellow, PhonePlayDesign.orange])
                                          : PhonePlayDesign.gradient([PhonePlayDesign.surface, PhonePlayDesign.surface]))
                            )
                            .overlay(
                                RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
                                    .strokeBorder(Color.white.opacity(selected ? 0 : 0.08), lineWidth: 1)
                            )
                            .shadow(color: PhonePlayDesign.yellow.opacity(selected ? 0.3 : 0), radius: 8, y: 3)
                            .foregroundStyle(selected ? Color.black : Color.white)
                            .opacity(affordable ? 1 : 0.35)
                    }
                    .buttonStyle(PhonePlayPressStyle())
                    // Mirrors the server rule (`amount > chips` is ignored), so
                    // a denomination you can't cover reads as unavailable
                    // instead of as a dead tap.
                    .disabled(!affordable)
                }
            }
            .animation(PhonePlayDesign.pop, value: selectedChip)
        }
    }

    /// Deliberately its own full-width row rather than a trailing item on the
    /// chip row: that is exactly the arrangement that cropped it before.
    private var clearButton: some View {
        Button(action: {
            PhonePlayHaptics.warning()
            clearBets()
        }) {
            HStack(spacing: 8) {
                Image(systemName: "trash.fill")
                    .font(.scaled(size: 15, weight: .bold, design: .rounded))
                Text(hasBets ? "Clear bets · $\(stakedTotal)" : "Clear bets")
                    .font(.scaled(size: 16, weight: .bold, design: .rounded))
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
                Spacer(minLength: 0)
                if hasBets {
                    Text("refunds your stake")
                        .font(.scaled(size: 12, weight: .semibold, design: .rounded))
                        .foregroundStyle(PhonePlayDesign.red.opacity(0.7))
                        .lineLimit(1)
                }
            }
            .foregroundStyle(hasBets ? PhonePlayDesign.red : Color.white.opacity(0.3))
            .frame(maxWidth: .infinity, minHeight: 50)
            .padding(.horizontal, 16)
            .background(
                RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                    .fill(hasBets ? PhonePlayDesign.red.opacity(0.14) : PhonePlayDesign.surface)
                    .overlay(
                        RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                            .strokeBorder(hasBets ? PhonePlayDesign.red.opacity(0.5) : Color.white.opacity(0.06),
                                          lineWidth: 1.5)
                    )
            )
            .animation(PhonePlayDesign.pop, value: hasBets)
        }
        .buttonStyle(PhonePlayPressStyle())
        .disabled(!hasBets || isSpinning)
    }

    /// Straight-up bets on a single pocket, "0" through "36" -- the actual
    /// numbers a real roulette table lets you stake, and the reason a placed
    /// bet was never showing up as a chip on the TV's number grid: there was
    /// no way to bet on a number at all before RouletteEngine grew this.
    private var numberGrid: some View {
        VStack(alignment: .leading, spacing: 8) {
            PhonePlaySectionLabel(text: "Bet on a number")

            LazyVGrid(
                columns: Array(repeating: GridItem(.flexible(), spacing: 6), count: 6),
                spacing: 6
            ) {
                ForEach(0...36, id: \.self) { number in
                    NumberBetTile(
                        number: number,
                        betAmount: currentBets["\(number)"] ?? 0,
                        isEnabled: !isSpinning && selectedChip <= chips,
                        onTap: { placeBet(on: "\(number)") }
                    )
                }
            }
            .padding(10)
            .classicCard()
        }
    }

    private var betGrid: some View {
        VStack(alignment: .leading, spacing: 8) {
            PhonePlaySectionLabel(text: "Or an outside bet")

            LazyVGrid(
                columns: Array(repeating: GridItem(.flexible(), spacing: 10), count: 3),
                spacing: 10
            ) {
                ForEach(betTargets, id: \.0) { id, label in
                    BetTile(
                        label: label,
                        betAmount: currentBets[id] ?? 0,
                        isEnabled: !isSpinning && selectedChip <= chips,
                        onTap: { placeBet(on: id) }
                    )
                }
            }
        }
    }

    /// Pinned outside the ScrollView so it is always visible and always above
    /// the home indicator, rather than being the ninth thing you have to
    /// scroll to on a small phone.
    private var isReady: Bool { privateData["isReady"] as? Bool ?? false }
    private var readyCount: Int { privateData["readyCount"] as? Int ?? 0 }
    private var readyNeeded: Int { privateData["readyNeeded"] as? Int ?? 0 }
    private var betSecondsLeft: Int { privateData["betSecondsLeft"] as? Int ?? 0 }

    /// "Spin" is now "I'm done betting": the wheel goes once everyone still
    /// in is done, or when the betting clock runs out.
    private var spinLabel: String {
        if isSpinning { return "Spinning…" }
        if isReady {
            let clock = betSecondsLeft > 0 ? " · \(betSecondsLeft)s" : ""
            return "Waiting for others (\(readyCount)/\(readyNeeded))\(clock)"
        }
        return betSecondsLeft > 0 ? "Done betting · \(betSecondsLeft)s" : "Done betting - spin!"
    }

    private var spinIcon: String {
        if isSpinning { return "arrow.triangle.2.circlepath" }
        return isReady ? "hourglass" : "checkmark.circle.fill"
    }

    private var spinBar: some View {
        let canSpin = !isSpinning && hasBets && !isReady
        return VStack(spacing: 0) {
            Rectangle()
                .fill(Color.white.opacity(0.06))
                .frame(height: 1)

            BigButton(title: spinLabel, systemImage: spinIcon,
                      tint: PhonePlayDesign.green, enabled: canSpin) {
                spin()
            }
            .padding(.top, 12)
            .padding(.bottom, 12)

            if !hasBets && !isSpinning {
                Text("Tap a bet above to stake your $\(selectedChip) chip")
                    .font(.scaled(size: 13, weight: .semibold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text3)
                    .padding(.bottom, 10)
                    .transition(.opacity)
            }
        }
        .background(PhonePlayDesign.surface.opacity(0.7).ignoresSafeArea(edges: .bottom))
        .animation(PhonePlayDesign.pop, value: hasBets)
    }

    // MARK: Actions — these match RouletteEngine.handle_action exactly.

    private func placeBet(on target: String) {
        guard !isSpinning, selectedChip <= chips else { return }
        onAction("place_bet", ["target": target, "amount": selectedChip])
    }

    private func clearBets() {
        guard !isSpinning else { return }
        onAction("clear_bets", [:])
    }

    private func spin() {
        guard !isSpinning else { return }
        onAction("spin", [:])
    }
}

private struct BetTile: View {
    let label: String
    let betAmount: Int
    let isEnabled: Bool
    let onTap: () -> Void

    var body: some View {
        Button(action: {
            PhonePlayHaptics.tap()
            onTap()
        }) {
            VStack(spacing: 2) {
                Text(label)
                    .font(.scaled(size: 16, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.white)
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)

                // Always present (empty when unstaked) so a landing bet can't
                // change the tile's height and reflow the whole grid under
                // the thumb that just tapped it.
                Text(betAmount > 0 ? "$\(betAmount)" : " ")
                    .font(.scaled(size: 13, weight: .heavy, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.green)
                    .lineLimit(1)
            }
            .frame(maxWidth: .infinity, minHeight: 62)
            .padding(.horizontal, 6)
            .background(
                RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
                    .fill(betAmount > 0 ? PhonePlayDesign.green.opacity(0.18) : PhonePlayDesign.surface)
                    .overlay(
                        RoundedRectangle(cornerRadius: PhonePlayDesign.chipRadius, style: .continuous)
                            .strokeBorder(betAmount > 0 ? PhonePlayDesign.green.opacity(0.6) : Color.white.opacity(0.06),
                                          lineWidth: 1.5)
                    )
            )
            .opacity(isEnabled ? 1 : 0.4)
            .animation(PhonePlayDesign.pop, value: betAmount)
        }
        .buttonStyle(PhonePlayPressStyle())
        .disabled(!isEnabled)
    }
}

/// One pocket in the number grid, coloured to match its real felt colour so
/// the 37-cell grid reads at a glance the same way the TV's wheel does.
private struct NumberBetTile: View {
    let number: Int
    let betAmount: Int
    let isEnabled: Bool
    let onTap: () -> Void

    // Same 18 numbers as RouletteWheel.redNumbers / RED_NUMBERS on the
    // engine -- kept local rather than shared across targets, matching how
    // this file already keeps its own small colour/rule duplicates.
    private static let redNumbers: Set<Int> = [
        1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36,
    ]

    private var fill: Color {
        if number == 0 { return Color(hex: "0b7a3b") }
        return Self.redNumbers.contains(number) ? Color(hex: "c0202a") : Color(hex: "15161a")
    }

    var body: some View {
        Button(action: {
            PhonePlayHaptics.tap()
            onTap()
        }) {
            VStack(spacing: 1) {
                Text("\(number)")
                    .font(.scaled(size: 14, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white)
                Text(betAmount > 0 ? "$\(betAmount)" : " ")
                    .font(.scaled(size: 9, weight: .heavy, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.yellow)
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
            }
            .frame(maxWidth: .infinity, minHeight: 38)
            .background(
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .fill(fill)
                    .overlay(
                        RoundedRectangle(cornerRadius: 8, style: .continuous)
                            .strokeBorder(betAmount > 0 ? PhonePlayDesign.yellow : Color.white.opacity(0.15),
                                          lineWidth: betAmount > 0 ? 2 : 1)
                    )
            )
            .opacity(isEnabled ? 1 : 0.4)
            .animation(PhonePlayDesign.pop, value: betAmount)
        }
        .buttonStyle(PhonePlayPressStyle())
        .disabled(!isEnabled)
    }
}

// MARK: - Mafia Controller

struct MafiaControllerView: View {
    let privateData: [String: Any]
    let onAction: (String, [String: Any]) -> Void

    private var role: String { privateData["role"] as? String ?? "town" }
    private var phase: String { privateData["phase"] as? String ?? "day" }
    private var isAlive: Bool { privateData["isAlive"] as? Bool ?? true }
    private var players: [[String: Any]] { privateData["players"] as? [[String: Any]] ?? [] }
    private var myVote: String? { privateData["myVote"] as? String }
    private var investigateResult: String? { privateData["investigateResult"] as? String }
    private var investigateIsMafia: Bool {
        // Text matching misread "X is not Mafia." as a hit; prefer the flag.
        privateData["investigateIsMafia"] as? Bool
            ?? (investigateResult.map { $0.hasSuffix("is Mafia!") } ?? false)
    }
    private var myNightTarget: String? { privateData["myNightTarget"] as? String }
    private var mafiaTeam: [String] {
        (privateData["mafiaTeam"] as? [Any] ?? []).compactMap { $0 as? String }
    }

    private var isDay: Bool { phase == "day" }
    private var ghostBet: String? { privateData["ghostBet"] as? String }
    private var ghostPoints: Int { privateData["ghostPoints"] as? Int ?? 0 }

    var body: some View {
        ClassicShell(title: "Mafia",
                     subtitle: isDay ? "Discuss, then vote" : "Eyes closed, phones low",
                     glow: isDay ? PhonePlayDesign.yellow : PhonePlayDesign.indigo,
                     trailing: { phaseChip }) {
            VStack(spacing: 0) {
                // Role card
                roleCard
                    .padding(.horizontal, 14)
                    .padding(.top, 10)

                ClassicCenteredScroll {
                    Group {
                        if !isAlive {
                            eliminatedView
                        } else if isDay {
                            dayPhaseView
                        } else {
                            nightPhaseView
                        }
                    }
                    .padding(.vertical, 20)
                }
            }
            .animation(PhonePlayDesign.pop, value: phase)
            .animation(PhonePlayDesign.pop, value: isAlive)
        }
    }

    private var phaseChip: some View {
        HStack(spacing: 6) {
            Image(systemName: isDay ? "sun.max.fill" : "moon.stars.fill")
                .font(.scaled(size: 13, weight: .bold, design: .rounded))
            Text(isDay ? "Day" : "Night")
                .font(.scaled(size: 14, weight: .heavy, design: .rounded))
        }
        .foregroundStyle(isDay ? PhonePlayDesign.yellow : PhonePlayDesign.cyan)
        .padding(.horizontal, 12)
        .padding(.vertical, 7)
        .background(Capsule().fill((isDay ? PhonePlayDesign.yellow : PhonePlayDesign.cyan).opacity(0.15)))
    }

    private var roleInfo: (symbol: String, color: Color, desc: String) {
        switch role {
        case "mafia":   return ("moon.stars.fill", PhonePlayDesign.red, "Eliminate town at night")
        case "sheriff": return ("magnifyingglass", PhonePlayDesign.yellow, "Investigate one player per night")
        case "doctor":  return ("cross.fill", PhonePlayDesign.green, "Save one player per night")
        default:        return ("person.fill", PhonePlayDesign.blue, "Vote out Mafia during the day")
        }
    }

    private var roleCard: some View {
        let info = roleInfo
        return HStack(spacing: 14) {
            ZStack {
                Circle()
                    .fill(PhonePlayDesign.gradient([info.color.opacity(0.75), info.color.opacity(0.3)]))
                    .frame(width: 54, height: 54)
                Image(systemName: info.symbol)
                    .font(.scaled(size: 24, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.white)
            }
            .phonePlayIdle(dy: 2, scale: 0.03, duration: 1.6)
            VStack(alignment: .leading, spacing: 3) {
                Text(role.capitalized)
                    .font(.scaled(size: 20, weight: .heavy, design: .rounded))
                    .foregroundStyle(info.color)
                Text(info.desc)
                    .font(.scaled(size: 13, weight: .semibold, design: .rounded))
                    .foregroundStyle(PhonePlayDesign.text2)
            }
            Spacer(minLength: 0)
        }
        .padding(16)
        .classicCard()
        .overlay(
            RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                .strokeBorder(info.color.opacity(0.35), lineWidth: 1.5)
        )
    }

    private var dayPhaseView: some View {
        VStack(spacing: 12) {
            // The night can now end the moment everyone has acted, so the
            // Sheriff's finding has to stay visible into the day.
            if role == "sheriff", let result = investigateResult {
                ClassicPill(text: "Last night: \(result)", systemImage: "magnifyingglass",
                            tint: investigateIsMafia ? PhonePlayDesign.red : PhonePlayDesign.green)
                    .padding(.horizontal, 20)
            }
            if role == "mafia" && !mafiaTeam.isEmpty {
                ClassicPill(text: "Fellow Mafia: \(mafiaTeam.joined(separator: ", "))",
                            systemImage: "person.2.fill", tint: PhonePlayDesign.red)
                    .padding(.horizontal, 20)
            }
            PhonePlaySectionLabel(text: "Vote to eliminate")
                .padding(.horizontal, 24)
                .padding(.top, 4)
            ForEach(alivePlayers, id: \.0) { id, name in
                ClassicPickRow(text: name, tint: PhonePlayDesign.red,
                               selected: myVote == id, badge: "Your vote") {
                    vote(for: id)
                }
            }
            .padding(.horizontal, 20)
        }
    }

    private var nightPhaseView: some View {
        VStack(spacing: 12) {
            switch role {
            case "mafia":
                nightTitle("Choose your target", tint: PhonePlayDesign.red)
                if !mafiaTeam.isEmpty {
                    ClassicPill(text: "Your fellow Mafia: \(mafiaTeam.joined(separator: ", "))",
                                systemImage: "person.2.fill", tint: PhonePlayDesign.red)
                        .padding(.horizontal, 20)
                }
                ForEach(alivePlayers.filter { $0.0 != (privateData["myID"] as? String ?? "") }, id: \.0) { id, name in
                    ClassicPickRow(text: name, tint: PhonePlayDesign.red,
                                   selected: myNightTarget == id, systemImage: "scope") {
                        nightAction(action: "eliminate", targetID: id)
                    }
                }
                .padding(.horizontal, 20)

            case "doctor":
                nightTitle("Save someone tonight", tint: PhonePlayDesign.green)
                ForEach(alivePlayers, id: \.0) { id, name in
                    ClassicPickRow(text: name, tint: PhonePlayDesign.green,
                                   selected: myNightTarget == id, systemImage: "cross.fill") {
                        nightAction(action: "save", targetID: id)
                    }
                }
                .padding(.horizontal, 20)

            case "sheriff":
                nightTitle("Investigate a player", tint: PhonePlayDesign.yellow)
                if let result = investigateResult {
                    ClassicPill(text: "Result: \(result)", systemImage: "magnifyingglass",
                                tint: investigateIsMafia ? PhonePlayDesign.red : PhonePlayDesign.green)
                        .padding(.horizontal, 20)
                }
                if myNightTarget == nil {
                    ForEach(alivePlayers.filter { $0.0 != (privateData["myID"] as? String ?? "") }, id: \.0) { id, name in
                        ClassicPickRow(text: name, tint: PhonePlayDesign.yellow,
                                       systemImage: "magnifyingglass") {
                            nightAction(action: "investigate", targetID: id)
                        }
                    }
                    .padding(.horizontal, 20)
                } else {
                    ClassicPill(text: "One investigation per night. Sleep now.",
                                systemImage: "moon.zzz.fill")
                }

            default:
                VStack(spacing: 18) {
                    ClassicHero(systemImage: "moon.fill", tint: PhonePlayDesign.indigo)
                    Text("Sleep tight…")
                        .font(.scaled(size: 24, weight: .heavy, design: .rounded))
                        .foregroundStyle(Color.white)
                    Text("Mafia is choosing their target.")
                        .font(.scaled(size: 15, weight: .medium, design: .rounded))
                        .foregroundStyle(PhonePlayDesign.text2)
                        .multilineTextAlignment(.center)
                }
                .padding(.horizontal, 30)
            }
        }
    }

    private func nightTitle(_ text: String, tint: Color) -> some View {
        Text(text)
            .font(.scaled(size: 22, weight: .heavy, design: .rounded))
            .foregroundStyle(tint)
            .multilineTextAlignment(.center)
            .padding(.horizontal, 20)
    }

    /// Out of the game, but not out of the fun: a ghost bets on each day's
    /// vote and sends reactions to the TV. Nothing a ghost does names anyone
    /// on the TV, so a dead sheriff can't give the Mafia away.
    private var eliminatedView: some View {
        VStack(spacing: 16) {
            ClassicHero(systemImage: "eye.slash.fill", tint: PhonePlayDesign.purple)
            Text("You're a ghost now")
                .font(.scaled(size: 26, weight: .heavy, design: .rounded))
                .foregroundStyle(PhonePlayDesign.purple)
            Text(ghostPoints > 0 ? "Ghost calls so far: \(ghostPoints)" : "Keep quiet out loud. Your phone still plays.")
                .font(.scaled(size: 15, weight: .medium, design: .rounded))
                .foregroundStyle(PhonePlayDesign.text2)
                .multilineTextAlignment(.center)
            HStack(spacing: 10) {
                ghostReact("spooky", "moon.stars.fill", "Spooky")
                ghostReact("sus", "eye.fill", "Sus")
                ghostReact("laugh", "face.smiling.inverse", "Ha")
            }
            if isDay {
                Text("Who goes today? Bet on it")
                    .font(.scaled(size: 15, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white)
                    .padding(.top, 6)
                ForEach(alivePlayers, id: \.0) { id, name in
                    Button {
                        PhonePlayHaptics.tap()
                        onAction("ghost_bet", ["targetID": id])
                    } label: {
                        HStack {
                            Text(name).font(.scaled(size: 16, weight: .bold, design: .rounded))
                            Spacer()
                            if ghostBet == id { Image(systemName: "checkmark.circle.fill") }
                        }
                        .foregroundStyle(ghostBet == id ? Color.black : Color.white)
                        .padding(.horizontal, 16).padding(.vertical, 12)
                        .background(RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                            .fill(ghostBet == id ? PhonePlayDesign.purple : PhonePlayDesign.surface2))
                    }
                    .buttonStyle(PhonePlayPressStyle())
                }
            }
        }
        .padding(.horizontal, 24)
    }

    private func ghostReact(_ kind: String, _ symbol: String, _ title: String) -> some View {
        Button {
            PhonePlayHaptics.tap()
            onAction("ghost_react", ["kind": kind])
        } label: {
            VStack(spacing: 4) {
                Image(systemName: symbol).font(.scaled(size: 22, weight: .bold))
                Text(title).font(.scaled(size: 13, weight: .heavy, design: .rounded))
            }
            .foregroundStyle(PhonePlayDesign.purple)
            .frame(maxWidth: .infinity).padding(.vertical, 12)
            .background(RoundedRectangle(cornerRadius: PhonePlayDesign.buttonRadius, style: .continuous)
                .fill(PhonePlayDesign.surface2))
        }
        .buttonStyle(PhonePlayPressStyle())
    }

    private var alivePlayers: [(String, String)] {
        players.compactMap { d -> (String, String)? in
            guard let id = d["id"] as? String,
                  let name = d["name"] as? String,
                  d["isAlive"] as? Bool ?? true else { return nil }
            return (id, name)
        }
    }

    private func vote(for targetID: String) {
        onAction("vote", ["targetID": targetID])
    }

    private func nightAction(action: String, targetID: String) {
        onAction(action, ["targetID": targetID])
    }
}

// MARK: - Raja Mantri Controller

struct RajaMantriControllerView: View {
    let privateData: [String: Any]
    let onAction: (String, [String: Any]) -> Void

    private var role: String { privateData["role"] as? String ?? "" }
    private var phase: String { privateData["phase"] as? String ?? "deal" }
    private var players: [(String, String)] {
        let raw = privateData["players"] as? [[String: Any]] ?? []
        return raw.compactMap { d -> (String, String)? in
            guard let id = d["id"] as? String, let name = d["name"] as? String else { return nil }
            return (id, name)
        }
    }
    private var myScore: Int { privateData["score"] as? Int ?? 0 }
    private var hasGuessed: Bool { privateData["hasGuessed"] as? Bool ?? false }

    var body: some View {
        ClassicShell(title: "Raja Mantri",
                     trailing: { ClassicStatBadge(value: "\(myScore)", label: "SCORE") }) {
            ClassicCenteredScroll {
                VStack(spacing: 24) {
                    // Role card
                    if !role.isEmpty {
                        roleCard
                            .transition(.scale(scale: 0.85).combined(with: .opacity))
                    }

                    // Sipahi guesses who is the Chor
                    if role == "Sipahi" && phase == "guess" && !hasGuessed {
                        VStack(spacing: 10) {
                            Text("Catch the Chor!")
                                .font(.scaled(size: 24, weight: .heavy, design: .rounded))
                                .foregroundStyle(PhonePlayDesign.yellow)
                            Text("Who is the thief?")
                                .font(.scaled(size: 15, weight: .semibold, design: .rounded))
                                .foregroundStyle(PhonePlayDesign.text2)
                                .padding(.bottom, 4)
                            ForEach(players, id: \.0) { id, name in
                                ClassicPickRow(text: name, tint: PhonePlayDesign.yellow,
                                               systemImage: "hand.point.right.fill") {
                                    onAction("accuse", ["targetID": id])
                                }
                            }
                        }
                        .padding(.horizontal, 20)
                    } else if phase == "wait" || hasGuessed {
                        ClassicPill(text: "Wait for the round to end", systemImage: "hourglass")
                    }
                }
                .padding(.vertical, 20)
            }
            .animation(PhonePlayDesign.pop, value: role)
            .animation(PhonePlayDesign.pop, value: phase)
        }
    }

    private var roleCard: some View {
        let tint: Color = roleColor(role)
        return VStack(spacing: 10) {
            Text(roleInitial(role))
                .font(.scaled(size: 54, weight: .black, design: .rounded))
                .foregroundStyle(Color.white)
                .frame(width: 104, height: 104)
                .background(Circle().fill(PhonePlayDesign.gradient([tint, tint.opacity(0.55)])))
                .shadow(color: tint.opacity(0.4), radius: 16, y: 8)
                .phonePlayIdle(dy: 4, scale: 0.03, duration: 1.6)
            Text(role)
                .font(.scaled(size: 34, weight: .black, design: .rounded))
                .foregroundStyle(tint)
            Text(roleDesc(role))
                .font(.scaled(size: 15, weight: .semibold, design: .rounded))
                .foregroundStyle(PhonePlayDesign.text2)
                .multilineTextAlignment(.center)
                .padding(.horizontal, 12)
        }
        .padding(24)
        .frame(maxWidth: .infinity)
        .classicCard()
        .overlay(
            RoundedRectangle(cornerRadius: PhonePlayDesign.cardRadius, style: .continuous)
                .strokeBorder(tint.opacity(0.35), lineWidth: 1.5)
        )
        .padding(.horizontal, 20)
    }

    private func roleInitial(_ r: String) -> String {
        switch r { case "Raja": return "R"; case "Mantri": return "M"; case "Chor": return "C"; default: return "?" }
    }
    private func roleColor(_ r: String) -> Color {
        switch r {
        case "Raja":   return PhonePlayDesign.yellow
        case "Mantri": return PhonePlayDesign.purple
        case "Chor":   return PhonePlayDesign.red
        default:       return PhonePlayDesign.cyan
        }
    }
    private func roleDesc(_ r: String) -> String {
        switch r {
        case "Raja":   return "You are the King. Stay safe."
        case "Mantri": return "You are the Minister. Protect the Raja."
        case "Chor":   return "You are the Thief. Hide your identity!"
        default:       return "You are the Guard. Find the Chor!"
        }
    }
}
