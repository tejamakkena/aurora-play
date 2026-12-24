import SwiftUI

// MARK: - Shared helpers

struct PlaceholderBoardView: View {
    let game: GameID
    var body: some View {
        TVRumpoMoment(art: game.rumpo, headline: game.displayName,
                      detail: "No longer available. Pick another game.", color: .white)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

// Shared score row used by multiple board views, leader first
private struct TVScoreHeader: View {
    let players: [Player]

    var body: some View {
        TVScoreStrip(players: players.map { BoardPlayer(id: $0.id, name: $0.name, score: $0.score) })
    }
}

// MARK: - Poker Board
//
// Moved to TVPokerBoardView.swift.

// MARK: - Four in a Row Board
//
// 2-4 players on a board that grows with the table (6x7, 7x9, 8x10). The
// playfield is built like the real toy: a glassy blue front panel with holes
// punched through it (an even-odd filled shape), with the discs living on a
// layer *behind* it. A dropped disc therefore falls behind the panel and
// flashes past each hole on its way down, then bounces as it lands.

/// Largest cell the board ever uses (a classic 6x7 game on a big screen).
private let connect4MaxCellSize: CGFloat = 104
/// Gap between holes and the panel margin, as fractions of a cell.
private let connect4GapRatio: CGFloat = 0.16
private let connect4MarginRatio: CGFloat = 0.32

/// How long a disc takes to fall into row `row` (0 = top row; deeper rows
/// fall further and take longer) -- drives the fall animation and times the
/// landing sound so the "clack" plays when the disc visually lands.
private func connect4DropDuration(forRow row: Int) -> Double {
    0.14 + Double(row + 1) * 0.045
}

/// Display palette for a disc colour id from the server.
private struct Connect4Palette {
    let base: Color
    let light: Color
    let dark: Color
    let glow: Color

    static func of(_ id: String) -> Connect4Palette {
        switch id {
        case "red":
            return Connect4Palette(base: Color(hex: "e8283b"), light: Color(hex: "ff8a8f"),
                                   dark: Color(hex: "7a0b16"), glow: Color(hex: "ff4d5e"))
        case "yellow":
            return Connect4Palette(base: Color(hex: "ffc61a"), light: Color(hex: "fff1a8"),
                                   dark: Color(hex: "9a6a00"), glow: Color(hex: "ffd84d"))
        case "green":
            return Connect4Palette(base: Color(hex: "1fc96b"), light: Color(hex: "9cf5c2"),
                                   dark: Color(hex: "0a6634"), glow: Color(hex: "3dff8f"))
        case "blue":
            // Brighter than the cabinet so blue discs still pop on a blue board.
            return Connect4Palette(base: Color(hex: "35b4ff"), light: Color(hex: "c4ecff"),
                                   dark: Color(hex: "0b5c9e"), glow: Color(hex: "6fd0ff"))
        default:
            return Connect4Palette(base: Color(hex: "8a94a6"), light: Color(hex: "d5dbe6"),
                                   dark: Color(hex: "3c4454"), glow: Color(hex: "b8c2d4"))
        }
    }

    static let fallbackOrder: [String] = ["red", "yellow", "green", "blue"]
}

/// Board geometry shared by the panel shape, the disc layer and the win
/// overlay so every layer lines up exactly.
private struct Connect4Layout {
    let rows: Int
    let cols: Int
    let cell: CGFloat

    var gap: CGFloat { cell * connect4GapRatio }
    var margin: CGFloat { cell * connect4MarginRatio }
    var width: CGFloat {
        margin * 2 + CGFloat(cols) * cell + CGFloat(max(cols - 1, 0)) * gap
    }
    var height: CGFloat {
        margin * 2 + CGFloat(rows) * cell + CGFloat(max(rows - 1, 0)) * gap
    }

    func center(row: Int, col: Int) -> CGPoint {
        let x: CGFloat = margin + CGFloat(col) * (cell + gap) + cell / 2
        let y: CGFloat = margin + CGFloat(row) * (cell + gap) + cell / 2
        return CGPoint(x: x, y: y)
    }

    /// Biggest cell that fits `rows` x `cols` (plus margins) in `size`.
    static func fitting(rows: Int, cols: Int, in size: CGSize) -> Connect4Layout {
        let r = CGFloat(max(rows, 1))
        let c = CGFloat(max(cols, 1))
        let unitsWide: CGFloat = c + (c - 1) * connect4GapRatio + 2 * connect4MarginRatio
        let unitsHigh: CGFloat = r + (r - 1) * connect4GapRatio + 2 * connect4MarginRatio
        let byWidth: CGFloat = max(size.width, 1) / unitsWide
        let byHeight: CGFloat = max(size.height, 1) / unitsHigh
        let cell: CGFloat = max(32, min(connect4MaxCellSize, min(byWidth, byHeight)))
        return Connect4Layout(rows: max(rows, 1), cols: max(cols, 1), cell: cell.rounded(.down))
    }
}

struct TVConnect4BoardView: View {
    let room: Room
    @StateObject private var vm = Connect4BoardViewModel()

    /// Space reserved around the panel for the cabinet bezel, the drop rail
    /// above it and the feet below it.
    private let bezel: CGFloat = 18
    private let railHeight: CGFloat = 30
    private let feetHeight: CGFloat = 34

    var body: some View {
        ZStack {
            Connect4AmbientBackground(accent: Connect4Palette.of(currentColorID).glow)
            VStack(spacing: 16) {
                topBar
                HStack(alignment: .center, spacing: 44) {
                    sidebar
                    boardArea
                }
            }
            .padding(.horizontal, 64)
            .padding(.vertical, 20)
        }
        .onAppear { vm.bind(roomCode: room.code) }
        // Timed to land when the disc itself visually reaches the bottom
        // of its fall, not the instant the server tells us about it.
        .onChange(of: vm.justDropped?.counter) { _, _ in
            guard let drop = vm.justDropped else { return }
            let delay = connect4DropDuration(forRow: drop.row)
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) {
                SoundPlayer.shared.play(.connect4Drop)
            }
        }
        .onChange(of: vm.state.winner) { _, newWinner in
            guard newWinner != nil else { return }
            SoundPlayer.shared.play(.winFanfare)
        }
    }

    // MARK: Top bar

    private var topBar: some View {
        HStack(alignment: .center, spacing: 24) {
            TVBoardTitle(title: "Four in a Row", detail: subtitle, pulse: vm.state.filledCount, rumpoHeight: 112)
            Spacer(minLength: 20)
            Connect4TurnBanner(
                bannerKey: bannerKey,
                text: bannerText,
                colorID: bannerColorID,
                isFinal: vm.state.winner != nil || vm.state.isDraw
            )
        }
        .frame(height: 84)
    }

    private var subtitle: String {
        // The real seat count, not a floor of two: it used to read "2
        // players" whatever the server had actually seated, which hid the
        // bug where two phones sharing a device id shared one seat.
        let count = seats.count
        let who = count == 1 ? "1 player" : "\(count) players"
        return "\(who), \(vm.state.rows) by \(vm.state.cols) board"
    }

    private var winnerName: String {
        guard let winner = vm.state.winner else { return "" }
        // `winner` is the winning player's name (older servers) -- prefer
        // the explicit `winnerID` when the server sends it.
        if let id = vm.state.winnerID,
           let seat = seats.first(where: { $0.id == id }) {
            return seat.name
        }
        if let seat = seats.first(where: { $0.id == winner }) {
            return seat.name
        }
        return winner
    }

    private var bannerKey: String {
        if vm.state.winner != nil { return "win" }
        if vm.state.isDraw { return "draw" }
        return "turn-" + vm.state.currentPlayerID
    }

    private var bannerText: String {
        if vm.state.winner != nil { return "\(winnerName) wins!" }
        if vm.state.isDraw { return "Board full, it's a draw" }
        if vm.state.currentPlayerName.isEmpty { return "Get ready" }
        return "\(vm.state.currentPlayerName)'s turn"
    }

    private var bannerColorID: String {
        if vm.state.winner != nil {
            if !vm.state.winnerColorID.isEmpty { return vm.state.winnerColorID }
            return seats.first(where: { isWinner($0) })?.colorID ?? ""
        }
        if vm.state.isDraw { return "" }
        return currentColorID
    }

    /// The mover's colour; older servers omit `currentColor`/`colors`, so
    /// fall back to the seat-order colour.
    private var currentColorID: String {
        if !vm.state.currentColorID.isEmpty { return vm.state.currentColorID }
        let current = vm.state.currentPlayerID
        guard !current.isEmpty else { return "" }
        return seats.first(where: { $0.id == current })?.colorID ?? ""
    }

    // MARK: Sidebar

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 16) {
            ForEach(seats) { seat in
                Connect4PlayerChip(
                    seat: seat,
                    isCurrent: seat.id == vm.state.currentPlayerID
                        && vm.state.winner == nil && !vm.state.isDraw,
                    isWinner: isWinner(seat),
                    discCount: vm.state.discCount(of: seat.colorID)
                )
            }
            Spacer(minLength: 0)
            moveCounter
        }
        .frame(width: 380)
        .frame(maxHeight: .infinity, alignment: .top)
    }

    private var moveCounter: some View {
        HStack(spacing: 10) {
            Image(systemName: "circle.grid.3x3.fill")
                .font(.system(size: 22, weight: .regular, design: .rounded))
                .foregroundStyle(Color.white.opacity(0.7))
            Text("\(vm.state.filledCount) / \(vm.state.rows * vm.state.cols) discs played")
                .font(.system(size: 22, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white.opacity(0.75))
        }
        .padding(.horizontal, 18)
        .padding(.vertical, 12)
        .background(Capsule().fill(RumpusLook.sceneBottom.opacity(0.85)))
    }

    private func isWinner(_ seat: Connect4Seat) -> Bool {
        guard vm.state.winner != nil else { return false }
        if let id = vm.state.winnerID { return id == seat.id }
        return vm.state.winner == seat.name || vm.state.winner == seat.id
    }

    // MARK: Board

    private var boardArea: some View {
        GeometryReader { geo in
            let available = CGSize(
                width: geo.size.width - bezel * 2,
                height: geo.size.height - bezel * 2 - railHeight - feetHeight
            )
            let layout = Connect4Layout.fitting(rows: vm.state.rows, cols: vm.state.cols, in: available)
            boardStack(layout: layout)
                .frame(width: geo.size.width, height: geo.size.height)
        }
    }

    private func boardStack(layout: Connect4Layout) -> some View {
        VStack(spacing: 0) {
            Connect4DropRail(layout: layout, lastMove: vm.state.lastMove)
                .frame(width: layout.width, height: railHeight)
            Connect4Cabinet(layout: layout, bezel: bezel, feetHeight: feetHeight) {
                playfield(layout: layout)
            }
        }
    }

    private func playfield(layout: Connect4Layout) -> some View {
        ZStack(alignment: .topLeading) {
            Connect4BackWell(cornerRadius: layout.cell * 0.28)
            Connect4DiscLayer(layout: layout, state: vm.state, justDropped: vm.justDropped)
            Connect4FrontPanel(layout: layout)
            Connect4WinOverlay(layout: layout, cells: vm.state.winCellPoints,
                               colorID: bannerColorID)
        }
        .frame(width: layout.width, height: layout.height)
    }

    // MARK: Seats

    /// Players in turn order, each with their colour.
    private var seats: [Connect4Seat] {
        let known: [Connect4Seat] = vm.state.players.isEmpty
            ? room.players.map { Connect4Seat(id: $0.id, name: $0.name, score: $0.score, colorID: "") }
            : vm.state.players
        var ordered: [Connect4Seat] = []
        for id in vm.state.turnOrder {
            if let seat = known.first(where: { $0.id == id }) {
                ordered.append(seat)
            }
        }
        for seat in known where !ordered.contains(where: { $0.id == seat.id }) {
            ordered.append(seat)
        }
        var result: [Connect4Seat] = []
        for (index, seat) in ordered.enumerated() {
            var copy = seat
            copy.colorID = colorID(for: seat.id, fallbackIndex: index)
            result.append(copy)
        }
        return result
    }

    private func colorID(for playerID: String, fallbackIndex: Int = 0) -> String {
        if let id = vm.state.colors[playerID] { return id }
        if let index = vm.state.turnOrder.firstIndex(of: playerID) {
            return Connect4Palette.fallbackOrder[index % Connect4Palette.fallbackOrder.count]
        }
        return Connect4Palette.fallbackOrder[fallbackIndex % Connect4Palette.fallbackOrder.count]
    }
}

struct Connect4Seat: Identifiable, Equatable {
    let id: String
    let name: String
    let score: Int
    var colorID: String
}

// MARK: Four in a Row -- pieces

/// A glossy, 3D-looking disc: radial body, darker rim, an embossed inner
/// ring like the real toy, and a soft specular highlight up and to the left.
private struct Connect4Disc: View {
    let colorID: String
    let size: CGFloat

    var body: some View {
        let palette = Connect4Palette.of(colorID)
        return ZStack {
            Circle()
                .fill(
                    RadialGradient(colors: [palette.light, palette.base, palette.dark],
                                   center: UnitPoint(x: 0.36, y: 0.30),
                                   startRadius: 0, endRadius: size * 0.72)
                )
            Circle()
                .strokeBorder(palette.dark.opacity(0.75), lineWidth: max(1, size * 0.05))
            Circle()
                .strokeBorder(
                    LinearGradient(colors: [palette.dark.opacity(0.55), palette.light.opacity(0.55)],
                                   startPoint: .topLeading, endPoint: .bottomTrailing),
                    lineWidth: max(1, size * 0.035)
                )
                .padding(size * 0.17)
            Ellipse()
                .fill(
                    LinearGradient(colors: [Color.white.opacity(0.8), Color.white.opacity(0.0)],
                                   startPoint: .top, endPoint: .bottom)
                )
                .frame(width: size * 0.52, height: size * 0.30)
                .offset(x: -size * 0.09, y: -size * 0.23)
        }
        .frame(width: size, height: size)
        .shadow(color: Color.black.opacity(0.45), radius: size * 0.06, x: 0, y: size * 0.05)
    }
}

/// One disc slot on the layer behind the panel. Owns its own drop animation,
/// keyed off `dropToken` (0 unless this exact cell just filled) so only the
/// single new disc animates; every other disc simply sits at rest.
private struct Connect4DiscSlot: View {
    let cell: String
    let dropToken: Int
    let row: Int
    let layout: Connect4Layout

    @State private var displayedCell = ""
    @State private var offsetY: CGFloat = 0
    @State private var hasAppeared = false
    @State private var animatedToken = 0

    var body: some View {
        ZStack {
            if !displayedCell.isEmpty {
                Connect4Disc(colorID: displayedCell, size: layout.cell * 0.98)
                    .offset(y: offsetY)
            }
        }
        .frame(width: layout.cell, height: layout.cell)
        .onAppear {
            guard !hasAppeared else { return }
            hasAppeared = true
            // Whatever the slot holds when it first mounts (joining a game
            // in progress) is shown at rest -- only a disc landing while
            // this view is watching animates.
            displayedCell = cell
            animatedToken = dropToken
        }
        .onChange(of: cell) { _, _ in sync() }
        .onChange(of: dropToken) { _, _ in sync() }
    }

    /// Reconciles the shown disc with `cell`/`dropToken`. Safe whichever of
    /// the two changes SwiftUI delivers first (or if they arrive in
    /// separate updates): the drop animates exactly once per token, and
    /// everything else (rematch clears, catch-up pushes) just snaps.
    private func sync() {
        if dropToken > 0, !cell.isEmpty, dropToken != animatedToken {
            animatedToken = dropToken
            animateDrop()
        } else if dropToken == 0 || cell.isEmpty {
            displayedCell = cell
            offsetY = 0
        }
    }

    private func animateDrop() {
        displayedCell = cell
        // Start just above the panel so the disc visibly enters from the top.
        let travel: CGFloat = CGFloat(row + 1) * (layout.cell + layout.gap) + layout.margin
        offsetY = -travel
        let duration = connect4DropDuration(forRow: row)
        withAnimation(.easeIn(duration: duration)) {
            offsetY = 0
        }
        // Two diminishing bounces after the landing.
        let first: CGFloat = -layout.cell * 0.20
        let second: CGFloat = -layout.cell * 0.07
        DispatchQueue.main.asyncAfter(deadline: .now() + duration) {
            withAnimation(.easeOut(duration: 0.08)) { offsetY = first }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + duration + 0.08) {
            withAnimation(.easeIn(duration: 0.08)) { offsetY = 0 }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + duration + 0.16) {
            withAnimation(.easeOut(duration: 0.05)) { offsetY = second }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + duration + 0.21) {
            withAnimation(.easeIn(duration: 0.05)) { offsetY = 0 }
        }
    }
}

/// Every disc slot, positioned on the shared layout.
private struct Connect4DiscLayer: View {
    let layout: Connect4Layout
    let state: Connect4BoardState
    let justDropped: Connect4DropEvent?

    var body: some View {
        ZStack(alignment: .topLeading) {
            ForEach(0..<(layout.rows * layout.cols), id: \.self) { index in
                slot(index: index)
            }
        }
        .frame(width: layout.width, height: layout.height, alignment: .topLeading)
    }

    private func slot(index: Int) -> some View {
        let row: Int = index / layout.cols
        let col: Int = index % layout.cols
        let point: CGPoint = layout.center(row: row, col: col)
        var token: Int = 0
        if let drop = justDropped, drop.row == row, drop.col == col {
            token = drop.counter
        }
        return Connect4DiscSlot(cell: state.cell(row: row, col: col), dropToken: token,
                                row: row, layout: layout)
            .position(x: point.x, y: point.y)
    }
}

// MARK: Four in a Row -- cabinet

/// The panel outline with every hole punched out (filled even-odd).
private struct Connect4PanelShape: Shape {
    let layout: Connect4Layout
    let includeOutline: Bool

    func path(in rect: CGRect) -> Path {
        var p = Path()
        if includeOutline {
            p.addRoundedRect(in: rect, cornerSize: CGSize(width: layout.cell * 0.28,
                                                          height: layout.cell * 0.28))
        }
        for row in 0..<layout.rows {
            for col in 0..<layout.cols {
                let c = layout.center(row: row, col: col)
                let r = layout.cell / 2
                p.addEllipse(in: CGRect(x: c.x - r, y: c.y - r, width: r * 2, height: r * 2))
            }
        }
        return p
    }
}

/// Dark recess behind the discs, seen through empty holes.
private struct Connect4BackWell: View {
    let cornerRadius: CGFloat

    var body: some View {
        RoundedRectangle(cornerRadius: cornerRadius)
            .fill(
                LinearGradient(colors: [Color(hex: "020817"), Color(hex: "06123a")],
                               startPoint: .top, endPoint: .bottom)
            )
    }
}

/// The glassy blue front panel: gradient body, a glass sheen across the
/// top, an inner shadow around every hole and a bright lip on each hole's
/// lower edge where light catches it.
private struct Connect4FrontPanel: View {
    let layout: Connect4Layout

    private var panel: Connect4PanelShape { Connect4PanelShape(layout: layout, includeOutline: true) }
    private var holes: Connect4PanelShape { Connect4PanelShape(layout: layout, includeOutline: false) }

    var body: some View {
        ZStack {
            panel
                .fill(
                    LinearGradient(colors: [Color(hex: "2f6bff"), Color(hex: "1a44c9"), Color(hex: "0f2a86")],
                                   startPoint: .top, endPoint: .bottom),
                    style: FillStyle(eoFill: true)
                )
            sheen
            holeShading
        }
        .frame(width: layout.width, height: layout.height)
        .allowsHitTesting(false)
    }

    private var sheen: some View {
        LinearGradient(
            stops: [
                .init(color: Color.white.opacity(0.28), location: 0.0),
                .init(color: Color.white.opacity(0.06), location: 0.42),
                .init(color: Color.clear, location: 0.55),
                .init(color: Color.black.opacity(0.18), location: 1.0),
            ],
            startPoint: .top, endPoint: .bottom
        )
        .mask { panel.fill(style: FillStyle(eoFill: true)) }
    }

    private var holeShading: some View {
        ZStack {
            // Inner shadow: a dark stroke blurred and clipped inside each hole.
            holes
                .stroke(Color.black.opacity(0.75), lineWidth: max(4, layout.cell * 0.10))
                .blur(radius: max(2, layout.cell * 0.05))
                .clipShape(holes)
            // Light catching the lower lip of each hole: the ring shifted up
            // and clipped to the holes leaves a crescent on each lower edge.
            holes
                .stroke(Color(hex: "a9c8ff").opacity(0.55), lineWidth: lipWidth)
                .offset(y: -lipWidth)
                .blur(radius: 1)
                .clipShape(holes)
            // A crisp dark rim so every hole reads cleanly at any size.
            holes
                .stroke(Color.black.opacity(0.4), lineWidth: 1.5)
        }
    }

    private var lipWidth: CGFloat { max(2, layout.cell * 0.045) }
}

/// Outer cabinet: a deep glassy frame around the panel, with an inner
/// shadow, a highlighted rim, a long soft drop shadow and two feet.
private struct Connect4Cabinet<Content: View>: View {
    let layout: Connect4Layout
    let bezel: CGFloat
    let feetHeight: CGFloat
    @ViewBuilder let content: () -> Content

    var body: some View {
        VStack(spacing: 0) {
            content()
                .padding(bezel)
                .background(cabinetBody)
            feet
        }
    }

    private var cabinetBody: some View {
        let shape = RoundedRectangle(cornerRadius: bezel + layout.cell * 0.28)
        return shape
            .fill(
                LinearGradient(colors: [Color(hex: "1b3fae"), Color(hex: "0c2170"), Color(hex: "06143f")],
                               startPoint: .topLeading, endPoint: .bottomTrailing)
            )
            .overlay(
                shape
                    .stroke(Color.black.opacity(0.6), lineWidth: 10)
                    .blur(radius: 8)
                    .clipShape(shape)
            )
            .overlay(
                shape.strokeBorder(
                    LinearGradient(colors: [Color(hex: "8fb4ff").opacity(0.75), Color(hex: "0a1a55").opacity(0.4)],
                                   startPoint: .top, endPoint: .bottom),
                    lineWidth: 2.5
                )
            )
            .shadow(color: Color(hex: "1d4ed8").opacity(0.35), radius: 40, x: 0, y: 0)
            .shadow(color: Color.black.opacity(0.6), radius: 26, x: 0, y: 22)
    }

    private var feet: some View {
        HStack {
            Connect4Foot()
            Spacer()
            Connect4Foot()
        }
        .padding(.horizontal, bezel + layout.cell * 0.4)
        .frame(width: layout.width + bezel * 2, height: feetHeight, alignment: .top)
    }
}

private struct Connect4Foot: View {
    var body: some View {
        Connect4Trapezoid()
            .fill(
                LinearGradient(colors: [Color(hex: "0c2170"), Color(hex: "040b26")],
                               startPoint: .top, endPoint: .bottom)
            )
            .frame(width: 92, height: 34)
            .shadow(color: Color.black.opacity(0.55), radius: 10, x: 0, y: 8)
    }
}

private struct Connect4Trapezoid: Shape {
    func path(in rect: CGRect) -> Path {
        var p = Path()
        let inset = rect.width * 0.22
        p.move(to: CGPoint(x: rect.minX + inset, y: rect.minY))
        p.addLine(to: CGPoint(x: rect.maxX - inset, y: rect.minY))
        p.addLine(to: CGPoint(x: rect.maxX, y: rect.maxY))
        p.addLine(to: CGPoint(x: rect.minX, y: rect.maxY))
        p.closeSubpath()
        return p
    }
}

/// The strip above the board that discs fall in from (kept for spacing).
private struct Connect4DropRail: View {
    let layout: Connect4Layout
    let lastMove: Connect4Move?

    var body: some View {
        ZStack(alignment: .topLeading) {
            Color.clear
            // No arrow any more. It stayed parked over the last column through
            // the whole next turn, which read as "drop here now". The disc
            // itself falls in from the top of the board, and that is the cue.
        }
    }
}

// MARK: Four in a Row -- win, banner, chips, background

/// Pulsing glow rings over the winning four, drawn above the panel.
private struct Connect4WinOverlay: View {
    let layout: Connect4Layout
    let cells: [Connect4CellPoint]
    let colorID: String

    var body: some View {
        ZStack(alignment: .topLeading) {
            Color.clear
            ForEach(cells) { cell in
                Connect4WinRing(colorID: colorID, size: layout.cell)
                    .position(layout.center(row: cell.row, col: cell.col))
            }
        }
        .frame(width: layout.width, height: layout.height)
        .allowsHitTesting(false)
    }
}

private struct Connect4WinRing: View {
    let colorID: String
    let size: CGFloat
    @State private var pulse = false

    var body: some View {
        let palette = Connect4Palette.of(colorID)
        // The pulse is a fade of a still, blurred glow plus a scale: a
        // shadow whose radius animated was re-blurred every frame.
        return ZStack {
            Circle()
                .fill(palette.glow)
                .frame(width: size * 1.3, height: size * 1.3)
                .blur(radius: size * 0.16)
                .opacity(pulse ? 0.9 : 0.3)
            Circle()
                .fill(palette.glow.opacity(0.2))
                .frame(width: size * 1.06, height: size * 1.06)
            Circle()
                .strokeBorder(Color.white.opacity(0.95), lineWidth: max(3, size * 0.06))
                .frame(width: size * 1.06, height: size * 1.06)
                .shadow(color: Color.white.opacity(0.4), radius: size * 0.06)
        }
            .scaleEffect(pulse ? 1.10 : 0.96)
            .onAppear {
                // Next runloop, so the forever-animation never captures the
                // view's own initial layout.
                DispatchQueue.main.async {
                    withAnimation(.easeInOut(duration: 0.75).repeatForeverUnlessReduced(autoreverses: true)) {
                        pulse = true
                    }
                }
            }
    }
}

/// "Name's turn" capsule in the mover's colour. Each new turn slides in.
private struct Connect4TurnBanner: View {
    let bannerKey: String
    let text: String
    let colorID: String
    let isFinal: Bool

    var body: some View {
        ZStack {
            Connect4TurnBannerCapsule(text: text, colorID: colorID, isFinal: isFinal)
                .id(bannerKey)
                .transition(
                    .asymmetric(insertion: .move(edge: .top).combined(with: .opacity),
                                removal: .opacity)
                )
        }
        .animation(.spring(response: 0.45, dampingFraction: 0.75), value: bannerKey)
    }
}

private struct Connect4TurnBannerCapsule: View {
    let text: String
    let colorID: String
    let isFinal: Bool
    @State private var glow = false

    var body: some View {
        let palette = Connect4Palette.of(colorID)
        let tint: Color = colorID.isEmpty ? Color.white.opacity(0.6) : palette.glow
        return HStack(spacing: 18) {
            if isFinal && !colorID.isEmpty {
                Image(systemName: "crown.fill")
                    .font(.system(size: 30, weight: .bold, design: .rounded))
                    .foregroundStyle(palette.light)
            }
            if colorID.isEmpty {
                Image(systemName: "equal.circle.fill")
                    .font(.system(size: 36, weight: .regular, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.8))
            } else {
                Connect4Disc(colorID: colorID, size: 46)
            }
            Text(text)
                .font(.system(size: 36, weight: .heavy, design: .rounded))
                .foregroundStyle(Color.white)
                .lineLimit(1)
                .minimumScaleFactor(0.6)
        }
        .padding(.leading, 18)
        .padding(.trailing, 32)
        .padding(.vertical, 12)
        .background(
            Capsule()
                .fill(
                    LinearGradient(colors: [palette.base.opacity(colorID.isEmpty ? 0.15 : 0.45),
                                            palette.dark.opacity(colorID.isEmpty ? 0.15 : 0.55)],
                                   startPoint: .top, endPoint: .bottom)
                )
        )
        .overlay(Capsule().strokeBorder(tint.opacity(glow ? 0.95 : 0.45), lineWidth: 3))
        // The breathing glow is a still, blurred capsule that only fades. It
        // used to be a shadow whose radius animated for the whole game, which
        // re-blurred the banner every frame.
        .background {
            Capsule()
                .fill(tint)
                .blur(radius: 18)
                .opacity(glow ? 0.6 : 0.18)
        }
        .onAppear {
            // Next runloop, so the forever-animation never captures the
            // view's own initial layout.
            DispatchQueue.main.async {
                withAnimation(.easeInOut(duration: isFinal ? 0.6 : 1.1).repeatForeverUnlessReduced(autoreverses: true)) {
                    glow = true
                }
            }
        }
    }
}

private struct Connect4PlayerChip: View {
    let seat: Connect4Seat
    let isCurrent: Bool
    let isWinner: Bool
    let discCount: Int

    var body: some View {
        let palette = Connect4Palette.of(seat.colorID)
        let highlighted: Bool = isCurrent || isWinner
        return HStack(spacing: 16) {
            Connect4Disc(colorID: seat.colorID, size: 50)
            VStack(alignment: .leading, spacing: 2) {
                Text(seat.name)
                    .font(.system(size: 28, weight: .bold, design: .rounded))
                    .foregroundStyle(highlighted ? Color.white : Color.white.opacity(0.7))
                    .lineLimit(1)
                Text(statusText)
                    .font(.system(size: 18, weight: .semibold, design: .rounded))
                    .foregroundStyle(highlighted ? palette.light : Color.white.opacity(0.4))
            }
            Spacer(minLength: 8)
            scoreBadge
        }
        .padding(.horizontal, 18)
        .padding(.vertical, 14)
        .background(
            RoundedRectangle(cornerRadius: ShellTheme.cardRadius)
                .fill(highlighted ? RumpusLook.sceneTop : RumpusLook.sceneBottom.opacity(0.8))
        )
        .overlay(
            RoundedRectangle(cornerRadius: ShellTheme.cardRadius)
                .strokeBorder(highlighted ? RumpusLook.accent : Color.white.opacity(0.13),
                              lineWidth: highlighted ? 3 : 1)
        )
        .scaleEffect(isCurrent ? 1.04 : 1.0)
        .animation(.spring(response: 0.4, dampingFraction: 0.7), value: isCurrent)
    }

    private var statusText: String {
        if isWinner { return "Winner" }
        if isCurrent { return "Dropping now" }
        return discCount == 1 ? "1 disc" : "\(discCount) discs"
    }

    private var scoreBadge: some View {
        VStack(spacing: 0) {
            Text("\(seat.score)")
                .font(.system(size: 30, weight: .black, design: .rounded))
                .foregroundStyle(Color.white)
            Text(seat.score == 1 ? "win" : "wins")
                .font(.system(size: 18, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white.opacity(0.7))
        }
        .frame(width: 66)
        .padding(.vertical, 6)
        .background(RoundedRectangle(cornerRadius: ShellTheme.chipRadius).fill(Color.black.opacity(0.25)))
    }
}

/// One soft light behind the board, in the colour of the player to move. The
/// party room itself is behind every board already.
private struct Connect4AmbientBackground: View {
    let accent: Color

    var body: some View {
        RadialGradient(colors: [accent.opacity(0.3), Color.clear], center: .center,
                       startRadius: 0, endRadius: 760)
            .animation(.easeInOut(duration: 0.8), value: accent)
            .ignoresSafeArea()
            .allowsHitTesting(false)
    }
}

// MARK: Four in a Row -- state

struct Connect4DropEvent {
    let row: Int
    let col: Int
    /// Monotonically increasing so SwiftUI's `onChange` fires even if a
    /// later drop happens to land in a cell with the same (row, col) as a
    /// previous one (a new game reusing the same grid, say).
    let counter: Int
}

struct Connect4Move: Equatable {
    let row: Int
    let col: Int
    let colorID: String
}

struct Connect4CellPoint: Identifiable, Equatable {
    let row: Int
    let col: Int
    var id: String { "\(row),\(col)" }
}

struct Connect4BoardState {
    var rows: Int = 6
    var cols: Int = 7
    var grid: [[String]] = Array(repeating: Array(repeating: "", count: 7), count: 6)
    var currentPlayerID = ""
    var currentPlayerName = ""
    var currentColorID = ""
    /// Older servers send the winner's *name* here; newer ones also send
    /// `winnerID` and `winnerColor`.
    var winner: String? = nil
    var winnerID: String? = nil
    var winnerColorID = ""
    var winCells: Set<String> = []
    var isDraw = false
    var colors: [String: String] = [:]
    var turnOrder: [String] = []
    var players: [Connect4Seat] = []
    var lastMove: Connect4Move? = nil

    mutating func update(from data: [String: AnyCodable]) {
        if let g = data["grid"]?.value as? [[String]] { grid = g }
        updateDimensions(from: data)
        if let v = data["currentPlayerID"]?.value as? String { currentPlayerID = v }
        if let v = data["currentPlayerName"]?.value as? String { currentPlayerName = v }
        if let v = data["currentColor"]?.value as? String { currentColorID = v }
        if data["winner"] != nil { winner = data["winner"]?.value as? String }
        if data["winnerID"] != nil { winnerID = data["winnerID"]?.value as? String }
        if let v = data["winnerColor"]?.value as? String { winnerColorID = v }
        if let v = data["winCells"]?.value as? [String] { winCells = Set(v) }
        if let v = data["isDraw"]?.value as? Bool { isDraw = v }
        if let v = data["colors"]?.value as? [String: String] { colors = v }
        if let v = data["turnOrder"]?.value as? [String] { turnOrder = v }
        if let v = data["players"]?.value as? [[String: Any]] { players = Self.parsePlayers(v) }
        if data["lastMove"] != nil { lastMove = Self.parseMove(data["lastMove"]?.value) }
        if currentColorID.isEmpty, let c = colors[currentPlayerID] { currentColorID = c }
    }

    private mutating func updateDimensions(from data: [String: AnyCodable]) {
        let gridRows: Int = grid.count
        let gridCols: Int = grid.first?.count ?? 0
        if let r = data["rows"]?.value as? Int, r > 0 {
            rows = r
        } else if gridRows > 0 {
            rows = gridRows
        }
        if let c = data["cols"]?.value as? Int, c > 0 {
            cols = c
        } else if gridCols > 0 {
            cols = gridCols
        }
    }

    private static func parsePlayers(_ raw: [[String: Any]]) -> [Connect4Seat] {
        var seats: [Connect4Seat] = []
        for entry in raw {
            guard let id = entry["id"] as? String else { continue }
            let name: String = entry["name"] as? String ?? "Player"
            let score: Int = entry["score"] as? Int ?? 0
            seats.append(Connect4Seat(id: id, name: name, score: score, colorID: ""))
        }
        return seats
    }

    private static func parseMove(_ raw: Any?) -> Connect4Move? {
        guard let dict = raw as? [String: Any],
              let row = dict["row"] as? Int,
              let col = dict["col"] as? Int else { return nil }
        return Connect4Move(row: row, col: col, colorID: dict["color"] as? String ?? "")
    }

    /// Safe lookup: "" for anything outside the grid the server sent.
    func cell(row: Int, col: Int) -> String {
        guard row >= 0, row < grid.count else { return "" }
        let line = grid[row]
        guard col >= 0, col < line.count else { return "" }
        return line[col]
    }

    func discCount(of colorID: String) -> Int {
        guard !colorID.isEmpty else { return 0 }
        var count = 0
        for line in grid {
            for value in line where value == colorID { count += 1 }
        }
        return count
    }

    var filledCount: Int {
        var count = 0
        for line in grid {
            for value in line where !value.isEmpty { count += 1 }
        }
        return count
    }

    var winCellPoints: [Connect4CellPoint] {
        var points: [Connect4CellPoint] = []
        for key in winCells.sorted() {
            let parts = key.split(separator: ",")
            guard parts.count == 2, let r = Int(parts[0]), let c = Int(parts[1]) else { continue }
            points.append(Connect4CellPoint(row: r, col: c))
        }
        return points
    }
}

@MainActor final class Connect4BoardViewModel: ObservableObject {
    @Published var state = Connect4BoardState()
    /// The single cell (if any) that just went from empty to filled on the
    /// most recent state push -- nil means either nothing changed or this
    /// is the very first push since `bind()` was called (no prior grid to
    /// diff against).
    @Published var justDropped: Connect4DropEvent?

    private let socket = GameSocketManager.shared
    private var hasReceivedState = false
    private var dropCounter = 0

    func bind(roomCode: String) {
        socket.on(.gameState) { [weak self] (r: GameStateResponse) in
            guard let self, r.roomCode == roomCode else { return }
            if self.hasReceivedState, let newGrid = r.boardState["grid"]?.value as? [[String]] {
                if let changed = Self.firstNewlyFilledCell(old: self.state.grid, new: newGrid) {
                    self.dropCounter += 1
                    self.justDropped = Connect4DropEvent(row: changed.row, col: changed.col, counter: self.dropCounter)
                }
            }
            self.state.update(from: r.boardState)
            self.hasReceivedState = true
        }
    }

    /// Diffs two grids -- the same "what just changed between two
    /// consecutive state pushes" pattern used by the other TV board view
    /// models in this file -- and returns the first cell that went from
    /// empty to non-empty. Four in a Row only ever drops one disc per turn, so
    /// there is at most one such cell in practice.
    private static func firstNewlyFilledCell(old: [[String]], new: [[String]]) -> (row: Int, col: Int)? {
        guard old.count == new.count else { return nil }
        for r in 0..<new.count {
            guard r < old.count, old[r].count == new[r].count else { continue }
            for c in 0..<new[r].count where old[r][c].isEmpty && !new[r][c].isEmpty {
                return (r, c)
            }
        }
        return nil
    }
}

// MARK: - Mafia Board

struct TVMafiaBoardView: View {
    let room: Room
    @StateObject private var vm = MafiaBoardViewModel()

    var body: some View {
        VStack(spacing: 26) {
            HStack(spacing: 24) {
                TVBoardTitle(title: "Mafia",
                             detail: isDay ? "Vote on your phone" : "The mafia is choosing",
                             pulse: vm.state.round)
                Spacer()
                TVAccentPill(text: isDay ? "Day \(vm.state.round)" : "Night",
                             symbol: isDay ? "sun.max.fill" : "moon.stars.fill")
                if vm.state.secondsLeft > 0 {
                    TVBoardClock(secondsLeft: vm.state.secondsLeft)
                }
            }
            .padding(.horizontal, 60).padding(.top, 40)

            Spacer(minLength: 0)

            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 22),
                                     count: vm.state.players.count > 8 ? 6 : 4), spacing: 22) {
                ForEach(Array(vm.state.players.enumerated()), id: \.element.id) { index, p in
                    MafiaPlayerTile(player: p, votes: isDay ? (vm.state.votes[p.name] ?? 0) : 0,
                                    leads: isDay && topVotes > 0 && vm.state.votes[p.name] == topVotes,
                                    asleep: !isDay)
                        .tvStaggeredAppear(index: index, step: 0.05)
                }
            }
            .padding(.horizontal, 60)

            if let eliminated = vm.state.lastEliminated, !eliminated.isEmpty {
                TVAccentPill(text: "\(eliminated) is out", symbol: "person.fill.xmark", size: 36)
                    .id(eliminated)
                    .transition(.scale.combined(with: .opacity))
            }

            MafiaGhostStrip(reactions: vm.state.ghostReactions, seq: vm.state.ghostReactSeq,
                            betsToday: isDay ? vm.state.ghostBets : 0,
                            right: vm.state.ghostRight, lastCount: vm.state.ghostBetCount)

            Spacer(minLength: 24)
        }
        // Night dims the party room; the players stay readable on top of it.
        .background {
            Color.black.opacity(isDay ? 0 : 0.55)
                .ignoresSafeArea()
                .animation(.easeInOut(duration: 1.2), value: isDay)
        }
        .animation(.spring(response: 0.5, dampingFraction: 0.7), value: vm.state.lastEliminated)
        .onAppear { vm.bind(roomCode: room.code) }
    }

    private var isDay: Bool { vm.state.phase == "day" }
    private var topVotes: Int { vm.state.votes.values.max() ?? 0 }
}

/// What the eliminated players are up to: their reactions, and who of them
/// called the last vote. Counts only, so a ghost can't point at anyone.
private struct MafiaGhostStrip: View {
    let reactions: [String: Int]
    let seq: Int
    let betsToday: Int
    let right: [String]
    let lastCount: Int

    private var total: Int { reactions.values.reduce(0, +) }

    var body: some View {
        if total > 0 || betsToday > 0 || lastCount > 0 {
            HStack(spacing: 28) {
                Label("Ghosts", systemImage: "eye.slash.fill")
                    .font(.system(.title3, design: .rounded, weight: .heavy))
                    .foregroundStyle(Color.white.opacity(0.75))
                if total > 0 {
                    HStack(spacing: 18) {
                        Label("\(reactions["spooky"] ?? 0)", systemImage: "moon.stars.fill")
                        Label("\(reactions["sus"] ?? 0)", systemImage: "eye.fill")
                        Label("\(reactions["laugh"] ?? 0)", systemImage: "face.smiling.inverse")
                    }
                    .font(.system(.title3, design: .rounded, weight: .bold))
                    .foregroundStyle(Color.white)
                    .scaleEffect(seq % 2 == 0 ? 1 : 1.06)
                    .animation(.spring(response: 0.25, dampingFraction: 0.5), value: seq)
                }
                if betsToday > 0 {
                    Text("\(betsToday) ghost bet\(betsToday == 1 ? "" : "s") on today's vote")
                        .font(.system(.title3, design: .rounded)).foregroundStyle(Color.white.opacity(0.85))
                } else if lastCount > 0 {
                    Text(right.isEmpty ? "No ghost called it" : "\(right.joined(separator: ", ")) called it")
                        .font(.system(.title3, design: .rounded)).foregroundStyle(Color.white.opacity(0.85))
                }
            }
            .padding(.horizontal, 28).padding(.vertical, 14)
            .background(Capsule().fill(RumpusLook.sceneBottom.opacity(0.88)))
        }
    }
}

struct MafiaPlayer: Identifiable {
    let id: String
    let name: String
    var isAlive: Bool
    var revealedRole: String?
}

private struct MafiaPlayerTile: View {
    let player: MafiaPlayer
    /// Votes against them today.
    let votes: Int
    /// They have the most votes right now.
    let leads: Bool
    let asleep: Bool

    var body: some View {
        VStack(spacing: 12) {
            ShellAvatarToken(id: player.id, name: player.name, size: 88)
                .grayscale(player.isAlive ? 0 : 1)
                .opacity(asleep && player.isAlive ? 0.8 : 1)
            Text(player.name)
                .font(ShellTheme.display(28, weight: .bold))
                .foregroundStyle(Color.white)
                .strikethrough(!player.isAlive)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
            if let role = player.revealedRole {
                Text(role)
                    .font(ShellTheme.display(24, weight: .bold))
                    .foregroundStyle(Color.white.opacity(0.75))
            }
        }
        .padding(.horizontal, 14).padding(.vertical, 20)
        .frame(maxWidth: .infinity)
        .tvPanel(lit: leads)
        .overlay(alignment: .topTrailing) {
            if votes > 0 {
                TVPopNumber(value: votes, size: 34, color: RumpusLook.ink)
                    .frame(width: 60, height: 60)
                    .background(Circle().fill(RumpusLook.accent))
                    .offset(x: 12, y: -14)
                    .transition(.scale)
                    .accessibilityLabel("\(votes) votes")
            }
        }
        .opacity(player.isAlive ? 1 : 0.45)
        .animation(.spring(response: 0.4, dampingFraction: 0.6), value: votes)
        .animation(.easeOut(duration: 0.4), value: player.isAlive)
    }
}

struct MafiaBoardState {
    var players: [MafiaPlayer] = []
    var phase = "day"
    var round = 1
    var secondsLeft = 60
    var votes: [String: Int] = [:]
    var lastEliminated: String? = nil
    /// Ghosts: eliminated players' reactions and their day bets.
    var ghostReactions: [String: Int] = [:]
    var ghostReactSeq = 0
    var ghostBets = 0
    var ghostRight: [String] = []
    var ghostBetCount = 0

    mutating func update(from data: [String: AnyCodable]) {
        if let v = data["ghostReactions"]?.value as? [String: Any] { ghostReactions = v.compactMapValues { $0 as? Int } }
        if let v = data["ghostReactSeq"]?.value as? Int { ghostReactSeq = v }
        ghostBets = data["ghostBets"]?.value as? Int ?? 0
        if let g = data["ghostLast"]?.value as? [String: Any] {
            ghostRight = g["right"] as? [String] ?? []
            ghostBetCount = g["count"] as? Int ?? 0
        } else {
            ghostRight = []; ghostBetCount = 0
        }
        if let v = data["phase"]?.value as? String        { phase = v }
        if let v = data["round"]?.value as? Int           { round = v }
        if let v = data["secondsLeft"]?.value as? Int     { secondsLeft = v }
        if let v = data["lastEliminated"]?.value as? String { lastEliminated = v }
        if let v = data["votes"]?.value as? [String: Int] { votes = v }
        if let ps = data["players"]?.value as? [[String: Any]] {
            players = ps.compactMap { d -> MafiaPlayer? in
                guard let id = d["id"] as? String, let name = d["name"] as? String else { return nil }
                return MafiaPlayer(id: id, name: name,
                                   isAlive: d["isAlive"] as? Bool ?? true,
                                   revealedRole: d["revealedRole"] as? String)
            }
        }
    }
}

@MainActor final class MafiaBoardViewModel: ObservableObject {
    @Published var state = MafiaBoardState()
    private let socket = GameSocketManager.shared
    func bind(roomCode: String) {
        socket.on(.gameState) { [weak self] (r: GameStateResponse) in
            guard r.roomCode == roomCode else { return }
            self?.state.update(from: r.boardState)
        }
    }
}

// MARK: - Roulette Board

// The Roulette board lives in its own file (TVRouletteBoardView.swift):
// the animated wheel, ball physics and felt layout are far too much to
// keep wedged in among the other classic boards.

// MARK: - Raja Mantri Board

struct TVRajaMantriBoard: View {
    let room: Room
    @StateObject private var vm = RajaMantriViewModel()

    var body: some View {
        VStack(spacing: 28) {
            HStack(spacing: 24) {
                TVBoardTitle(title: "Raja Mantri", detail: vm.state.phaseLabel, pulse: vm.state.round)
                Spacer()
                TVRoundPill(round: vm.state.round, total: vm.state.totalRounds)
                if vm.state.secondsLeft > 0 {
                    TVBoardClock(secondsLeft: vm.state.secondsLeft)
                }
            }
            .padding(.horizontal, 60).padding(.top, 40)

            Spacer(minLength: 0)

            // Player role cards (revealed after round ends)
            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 24),
                                     count: max(1, min(room.players.count, 4))),
                      spacing: 24) {
                ForEach(Array(vm.state.playerRoles.enumerated()), id: \.element.id) { index, p in
                    RajaMantriPlayerCard(player: p, badge: room.players.count > 4 ? 96 : 150)
                        .tvStaggeredAppear(index: index)
                }
            }
            .padding(.horizontal, 60)

            if let result = vm.state.roundResult, !result.isEmpty {
                Text(result)
                    .font(ShellTheme.display(44, weight: .black))
                    .foregroundStyle(RumpusLook.accent)
                    .multilineTextAlignment(.center)
                    .id(result)
                    .tvStaggeredAppear(index: 0)
            }

            Spacer(minLength: 0)
            TVScoreHeader(players: room.players)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }
}

struct RajaPlayer: Identifiable {
    let id: String
    let name: String
    var revealedRole: String?
    var isAccused: Bool
}

/// A role card that turns over when the role is revealed.
private struct RajaMantriPlayerCard: View {
    let player: RajaPlayer
    let badge: CGFloat

    private var isOpen: Bool { player.revealedRole != nil }

    var body: some View {
        VStack(spacing: 14) {
            Image(systemName: roleSymbol)
                .font(.system(size: badge * 0.48, weight: .black, design: .rounded))
                .foregroundStyle(isOpen ? RumpusLook.ink : Color.white)
                .frame(width: badge, height: badge)
                .background(Circle().fill(isOpen ? RumpusLook.accent : RumpusLook.sceneGlow))
            Text(player.revealedRole ?? "?")
                .font(ShellTheme.display(42, weight: .black))
                .foregroundStyle(Color.white)
            Text(player.name)
                .font(ShellTheme.display(28, weight: .bold))
                .foregroundStyle(Color.white.opacity(0.8))
                .lineLimit(1)
        }
        .padding(28)
        .frame(maxWidth: .infinity)
        .tvPanel(radius: ShellTheme.cardRadius, lit: player.isAccused)
        .overlay(alignment: .top) {
            if player.isAccused {
                TVAccentPill(text: "Accused", symbol: "hand.point.down.fill", size: 26)
                    .offset(y: -26)
                    .transition(.scale)
            }
        }
        .rotation3DEffect(.degrees(isOpen ? 360 : 0), axis: (x: 0, y: 1, z: 0), perspective: 0.4)
        .animation(.spring(response: 0.7, dampingFraction: 0.75), value: isOpen)
        .animation(.spring(response: 0.4, dampingFraction: 0.6), value: player.isAccused)
    }

    private var roleSymbol: String {
        switch player.revealedRole {
        case "Raja":   return "crown.fill"
        case "Mantri": return "scroll.fill"
        case "Chor":   return "theatermasks.fill"
        case "Sipahi": return "shield.fill"
        default:       return "questionmark"
        }
    }
}

struct RajaMantriState {
    var round = 1
    var phase = "deal"
    var playerRoles: [RajaPlayer] = []
    var roundResult: String? = nil
    var totalRounds = 0
    var secondsLeft = 0
    var sipahiName = ""

    var phaseLabel: String {
        switch phase {
        case "deal":    return "Roles are being dealt…"
        case "guess":   return sipahiName.isEmpty ? "Who is the Chor?" : "\(sipahiName) is the Sipahi. Who is the Chor?"
        case "reveal":  return "Roles revealed!"
        default:        return phase
        }
    }

    mutating func update(from data: [String: AnyCodable]) {
        if let v = data["round"]?.value as? Int           { round = v }
        if let v = data["phase"]?.value as? String        { phase = v }
        // Cleared for each new round, or last round's result sits there.
        roundResult = data["roundResult"]?.value as? String
        totalRounds = data["totalRounds"]?.value as? Int ?? 0
        secondsLeft = data["secondsLeft"]?.value as? Int ?? 0
        sipahiName = data["sipahiName"]?.value as? String ?? ""
        if let ps = data["players"]?.value as? [[String: Any]] {
            playerRoles = ps.compactMap { d -> RajaPlayer? in
                guard let id = d["id"] as? String, let name = d["name"] as? String else { return nil }
                return RajaPlayer(id: id, name: name,
                                  revealedRole: d["role"] as? String,
                                  isAccused: d["isAccused"] as? Bool ?? false)
            }
        }
    }
}

@MainActor final class RajaMantriViewModel: ObservableObject {
    @Published var state = RajaMantriState()
    private let socket = GameSocketManager.shared
    func bind(roomCode: String) {
        socket.on(.gameState) { [weak self] (r: GameStateResponse) in
            guard r.roomCode == roomCode else { return }
            self?.state.update(from: r.boardState)
        }
    }
}

// MARK: - Tambola Board

struct TVTambolaBoardView: View {
    let room: Room
    @StateObject private var vm = TambolaBoardViewModel()

    var body: some View {
        VStack(spacing: 20) {
            HStack(spacing: 24) {
                TVBoardTitle(title: "Tambola",
                             detail: vm.state.calledNumbers.isEmpty ? "Eyes on your ticket"
                                 : "\(vm.state.calledNumbers.count) numbers called",
                             pulse: vm.state.calledNumbers.count)
                Spacer()
            }
            HStack(alignment: .top, spacing: 56) {
                callerColumn.frame(width: 440)
                numberGrid
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 60).padding(.top, 40)
        .onAppear { vm.bind(roomCode: room.code) }
    }

    /// The number just called, then every prize and who took it.
    private var callerColumn: some View {
        VStack(spacing: 28) {
            if let last = vm.state.lastCalled {
                Text("\(last)")
                    .font(ShellTheme.display(150, weight: .black))
                    .foregroundStyle(RumpusLook.ink)
                    .frame(width: 270, height: 270)
                    .background {
                        Circle().fill(RumpusLook.accent)
                            .overlay { Circle().strokeBorder(Color.white.opacity(0.55), lineWidth: 10) }
                    }
                    .id(last)
                    .transition(.asymmetric(insertion: .scale(scale: 0.2).combined(with: .opacity),
                                            removal: .opacity))
                    .accessibilityLabel("Last called, \(last)")
            }
            VStack(alignment: .leading, spacing: 14) {
                if vm.state.prizes.isEmpty {
                    ForEach(vm.state.claims, id: \.self) { claim in
                        Text("\(claim)")
                            .font(ShellTheme.display(26, weight: .bold)).foregroundStyle(Color.white)
                    }
                } else {
                    ForEach(vm.state.prizes, id: \.label) { prize in
                        HStack(spacing: 12) {
                            Image(systemName: prize.winner == nil ? "gift.fill" : "crown.fill")
                                .foregroundStyle(prize.winner == nil ? Color.white.opacity(0.6) : RumpusLook.accent)
                            Text(prize.label).foregroundStyle(Color.white)
                            Spacer(minLength: 8)
                            Text(prize.winner ?? "Open")
                                .foregroundStyle(prize.winner == nil ? Color.white.opacity(0.6) : RumpusLook.accent)
                        }
                        .font(ShellTheme.display(26, weight: .bold))
                        .lineLimit(1)
                        .minimumScaleFactor(0.6)
                    }
                }
            }
            .padding(24)
            .frame(maxWidth: .infinity, alignment: .leading)
            .tvPanel()
            .opacity(vm.state.prizes.isEmpty && vm.state.claims.isEmpty ? 0 : 1)
        }
        .animation(.spring(response: 0.5, dampingFraction: 0.55), value: vm.state.lastCalled)
    }

    /// 1 to 90; called numbers light up yellow and pop.
    private var numberGrid: some View {
        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 10), count: 10), spacing: 10) {
            ForEach(1...90, id: \.self) { num in
                let called: Bool = vm.state.calledNumbers.contains(num)
                Text("\(num)")
                    .font(ShellTheme.display(30, weight: .black))
                    .foregroundStyle(called ? RumpusLook.ink : Color.white.opacity(0.7))
                    .frame(maxWidth: .infinity)
                    .frame(height: 72)
                    .background {
                        RoundedRectangle(cornerRadius: 16, style: .continuous)
                            .fill(called ? RumpusLook.accent : RumpusLook.sceneBottom.opacity(0.85))
                    }
                    .scaleEffect(num == vm.state.lastCalled ? 1.18 : 1)
                    .zIndex(num == vm.state.lastCalled ? 1 : 0)
                    .animation(.spring(response: 0.45, dampingFraction: 0.5), value: called)
                    .animation(.spring(response: 0.45, dampingFraction: 0.5), value: vm.state.lastCalled)
            }
        }
    }
}

struct TambolaBoardState {
    var calledNumbers: Set<Int> = []
    var lastCalled: Int? = nil
    var claims: [String] = []
    var prizes: [(label: String, winner: String?)] = []

    mutating func update(from data: [String: AnyCodable]) {
        prizes = (data["prizes"]?.value as? [Any] ?? []).compactMap {
            guard let d = $0 as? [String: Any], let label = d["label"] as? String else { return nil }
            return (label, d["winnerName"] as? String)
        }
        if let v = data["called"]?.value as? [Int]       { calledNumbers = Set(v) }
        if let v = data["lastCalled"]?.value as? Int      { lastCalled = v }
        if let v = data["claims"]?.value as? [String]     { claims = v }
    }
}

@MainActor final class TambolaBoardViewModel: ObservableObject {
    @Published var state = TambolaBoardState()
    private let socket = GameSocketManager.shared
    func bind(roomCode: String) {
        socket.on(.gameState) { [weak self] (r: GameStateResponse) in
            guard r.roomCode == roomCode else { return }
            self?.state.update(from: r.boardState)
        }
    }
}

// MARK: - Mind Meld Board

struct TVMindMeldBoardView: View {
    let room: Room
    @StateObject private var vm = MindMeldBoardViewModel()

    var body: some View {
        VStack(spacing: 24) {
            HStack(spacing: 24) {
                TVBoardTitle(title: "Mind Meld",
                             detail: vm.state.showReveal ? "Who thought alike?" : "Think of the same word")
                Spacer()
            }
            .padding(.horizontal, 60).padding(.top, 40)

            Spacer(minLength: 0)

            if let category = vm.state.category {
                VStack(spacing: 4) {
                    Text("Name something in")
                        .font(ShellTheme.display(32, weight: .bold))
                        .foregroundStyle(Color.white.opacity(0.75))
                    Text(category)
                        .font(ShellTheme.display(vm.state.showReveal ? 64 : 110, weight: .black))
                        .foregroundStyle(vm.state.showReveal ? Color.white : RumpusLook.accent)
                        .lineLimit(1)
                        .minimumScaleFactor(0.4)
                }
                .padding(.horizontal, 100)
                .animation(.spring(response: 0.5, dampingFraction: 0.75), value: vm.state.showReveal)
            }

            if vm.state.showReveal {
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 22),
                                         count: vm.state.submissions.count > 9 ? 5 : 3), spacing: 22) {
                    ForEach(Array(vm.state.submissions.enumerated()), id: \.element.id) { index, sub in
                        VStack(spacing: 6) {
                            Text(sub.word)
                                .font(ShellTheme.display(42, weight: .black)).foregroundStyle(Color.white)
                                .lineLimit(1).minimumScaleFactor(0.5)
                            Text(sub.playerName)
                                .font(ShellTheme.display(24, weight: .bold))
                                .foregroundStyle(Color.white.opacity(0.75))
                            if sub.isMeld {
                                TVAccentPill(text: "Meld +\(sub.meldCount)", size: 24)
                            }
                        }
                        .padding(20)
                        .frame(maxWidth: .infinity)
                        .tvPanel(lit: sub.isMeld)
                        .tvStaggeredAppear(index: index, step: 0.12)
                    }
                }
                .padding(.horizontal, 60)
            } else {
                TVWaitingRow(players: room.players.map { ($0.id, $0.name) },
                             done: vm.state.submittedIDs, verb: "answered")
                    .padding(.top, 30)
            }

            Spacer(minLength: 0)
            TVScoreHeader(players: room.players)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }
}

struct MeldSubmission: Identifiable {
    let id: String
    let playerName: String
    let word: String
    var isMeld: Bool
    var meldCount: Int
}

struct MindMeldBoardState {
    var category: String? = nil
    var submittedIDs: Set<String> = []
    var submissions: [MeldSubmission] = []
    var showReveal = false

    mutating func update(from data: [String: AnyCodable]) {
        if let v = data["category"]?.value as? String        { category = v }
        if let v = data["showReveal"]?.value as? Bool        { showReveal = v }
        if let v = data["submittedIDs"]?.value as? [String]  { submittedIDs = Set(v) }
        if let subs = data["submissions"]?.value as? [[String: Any]] {
            submissions = subs.compactMap { d -> MeldSubmission? in
                guard let id = d["id"] as? String,
                      let name = d["playerName"] as? String,
                      let word = d["word"] as? String else { return nil }
                return MeldSubmission(id: id, playerName: name, word: word,
                                      isMeld: d["isMeld"] as? Bool ?? false,
                                      meldCount: d["meldCount"] as? Int ?? 0)
            }
        }
    }
}

@MainActor final class MindMeldBoardViewModel: ObservableObject {
    @Published var state = MindMeldBoardState()
    private let socket = GameSocketManager.shared
    func bind(roomCode: String) {
        socket.on(.gameState) { [weak self] (r: GameStateResponse) in
            guard r.roomCode == roomCode else { return }
            self?.state.update(from: r.boardState)
        }
    }
}

// MARK: - Speed Sculptor Board

struct TVSpeedSculptorBoardView: View {
    let room: Room
    @StateObject private var vm = SpeedSculptorBoardViewModel()

    var body: some View {
        VStack(spacing: 24) {
            HStack(spacing: 24) {
                TVBoardTitle(title: "Speed Sculptor",
                             detail: vm.state.showingResult ? "The votes are in"
                                : (vm.state.votingPhase ? "Vote for your favorite" : "Everyone is drawing"),
                             pulse: vm.state.submittedCount)
                Spacer()
                if vm.state.votingPhase, let prompt = vm.state.prompt {
                    TVAccentPill(text: prompt, symbol: "pencil.tip", size: 34)
                }
                if vm.state.totalRounds > 0 {
                    TVRoundPill(round: vm.state.round, total: vm.state.totalRounds)
                }
                if vm.state.votingPhase, !vm.state.showingResult, vm.state.secondsLeft > 0 {
                    TVBoardClock(secondsLeft: vm.state.secondsLeft)
                }
            }
            .padding(.horizontal, 60).padding(.top, 40)

            Spacer(minLength: 0)

            if vm.state.votingPhase {
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 26),
                                         count: max(1, min(room.players.count, 3))),
                          spacing: 26) {
                    ForEach(Array(vm.state.drawings.enumerated()), id: \.element.id) { index, drawing in
                        DrawingCard(drawing: drawing, leads: bestVotes > 0 && drawing.voteCount == bestVotes,
                                    showsVotes: vm.state.showingResult,
                                    height: vm.state.drawings.count > 6 ? 130 : 260)
                            .tvStaggeredAppear(index: index)
                    }
                }
                .padding(.horizontal, 60)
            } else {
                // Countdown while players draw
                VStack(spacing: 34) {
                    if let prompt = vm.state.prompt {
                        Text(prompt)
                            .font(ShellTheme.display(120, weight: .black))
                            .foregroundStyle(RumpusLook.accent)
                            .lineLimit(1).minimumScaleFactor(0.4)
                    }
                    TVBoardClock(secondsLeft: vm.state.secondsLeft, size: 260)
                    HStack(alignment: .firstTextBaseline, spacing: 12) {
                        TVPopNumber(value: vm.state.submittedCount, size: 48, color: RumpusLook.accent)
                        Text("of \(room.players.count) drawings in")
                            .font(ShellTheme.display(30, weight: .bold))
                            .foregroundStyle(Color.white.opacity(0.75))
                    }
                }
                .padding(.horizontal, 100)
            }

            Spacer(minLength: 0)
        }
        .onAppear { vm.bind(roomCode: room.code) }
    }

    private var bestVotes: Int { vm.state.drawings.map(\.voteCount).max() ?? 0 }
}

struct PlayerDrawing: Identifiable {
    let id: String
    let playerName: String
    let lines: [[[Double]]]  // simplified line arrays from server
    var voteCount: Int
}

private struct DrawingCard: View {
    let drawing: PlayerDrawing
    let leads: Bool
    let showsVotes: Bool
    let height: CGFloat

    var body: some View {
        VStack(spacing: 8) {
            Canvas { ctx, size in
                for line in drawing.lines {
                    var path = Path()
                    let pts = line.compactMap { p -> CGPoint? in
                        guard p.count >= 2 else { return nil }
                        return CGPoint(x: p[0] * size.width, y: p[1] * size.height)
                    }
                    guard let first = pts.first else { continue }
                    path.move(to: first)
                    for pt in pts.dropFirst() { path.addLine(to: pt) }
                    ctx.stroke(path, with: .color(.black), lineWidth: 3)
                }
            }
            .background(Color.white)
            .frame(height: height)
            .clipShape(RoundedRectangle(cornerRadius: ShellTheme.chipRadius, style: .continuous))

            HStack {
                Text(drawing.playerName)
                    .font(ShellTheme.display(28, weight: .bold)).foregroundStyle(Color.white)
                    .lineLimit(1)
                Spacer()
                // The count waits for the reveal.
                if showsVotes {
                    HStack(spacing: 8) {
                        Image(systemName: "hand.thumbsup.fill").foregroundStyle(Color.white)
                        TVPopNumber(value: drawing.voteCount, size: 32,
                                    color: leads ? RumpusLook.accent : Color.white)
                    }
                    .transition(.scale)
                }
            }
            .padding(.horizontal, 6)
        }
        .padding(16)
        .tvPanel(lit: leads)
        .animation(.spring(response: 0.4, dampingFraction: 0.65), value: leads)
    }
}

struct SpeedSculptorBoardState {
    var prompt: String? = nil
    var secondsLeft = 20
    var votingPhase = false
    var submittedCount = 0
    var round = 0
    var totalRounds = 0
    var showingResult = false
    var drawings: [PlayerDrawing] = []

    mutating func update(from data: [String: AnyCodable]) {
        if let v = data["prompt"]?.value as? String       { prompt = v }
        if let v = data["secondsLeft"]?.value as? Int     { secondsLeft = v }
        if let v = data["votingPhase"]?.value as? Bool    { votingPhase = v }
        if let v = data["submittedCount"]?.value as? Int  { submittedCount = v }
        if let v = data["round"]?.value as? Int           { round = v }
        if let v = data["totalRounds"]?.value as? Int     { totalRounds = v }
        showingResult = data["showingResult"]?.value as? Bool ?? false
        if let ds = data["drawings"]?.value as? [[String: Any]] {
            drawings = ds.compactMap { d -> PlayerDrawing? in
                guard let id = d["id"] as? String, let name = d["playerName"] as? String else { return nil }
                return PlayerDrawing(id: id, playerName: name,
                                     lines: d["lines"] as? [[[Double]]] ?? [],
                                     voteCount: d["voteCount"] as? Int ?? 0)
            }
        }
    }
}

@MainActor final class SpeedSculptorBoardViewModel: ObservableObject {
    @Published var state = SpeedSculptorBoardState()
    private let socket = GameSocketManager.shared
    func bind(roomCode: String) {
        socket.on(.gameState) { [weak self] (r: GameStateResponse) in
            guard r.roomCode == roomCode else { return }
            self?.state.update(from: r.boardState)
        }
    }
}

// MARK: - Array safe subscript

extension Array {
    subscript(safe index: Int) -> Element? {
        guard index >= 0, index < count else { return nil }
        return self[index]
    }
}

// MARK: - TimerRing (shared across board views)

struct TimerRing: View {
    let secondsLeft: Int
    let total: Int

    var body: some View {
        TVBoardClock(secondsLeft: secondsLeft)
    }
}
