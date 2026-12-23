import SwiftUI

/// A staged big-screen reveal for party games.
///
/// The engine broadcasts the whole reveal payload at once, but the fun of a
/// reveal is the drumroll: each player's answer or vote appears one by one,
/// then the winner gets a spotlight. Any game whose reveal is "a list of
/// entries plus a winner" feeds this view from its own board state — the
/// boards in `TVPartyGameBoards.swift` switch to it when their phase flips to
/// `reveal`.
///
/// Pacing adapts to the room: twenty rows still finish well inside the
/// reveal window, so the spotlight always gets its moment.

// MARK: - Model

/// One staged row: a player's answer or vote.
struct TVRevealRow: Identifiable, Equatable {
    let id: String
    let name: String            // player name, cluster text, lie owner...
    let detail: String          // the answer, the vote count, the emoji...
    var sublabel: String? = nil // points, member names, the revealed title...
    var isWinner = false
}

/// The final spotlight card, shown after every row has appeared.
struct TVRevealSpotlight: Equatable {
    let title: String           // e.g. "Most voted"
    let name: String            // the winner's name, large
    var detail: String? = nil   // e.g. "7 votes"
}

// MARK: - View

struct TVRevealBoardView: View {
    /// Unique per reveal (round + prompt); a change restarts the animation.
    let roundKey: String
    /// The prompt, letter, or lot being revealed.
    let headline: String
    let rows: [TVRevealRow]
    /// Nil for games with no single winner (e.g. Emoji Charades titles).
    let spotlight: TVRevealSpotlight?
    let emptyMessage: String

    @State private var revealedCount = 0
    @State private var spotlightShown = false
    @State private var elapsed = 0.0
    /// Goes up when the winner is shown: Rumpo jumps and the confetti flies.
    @State private var cheers = 0

    private let tick = 0.12
    /// Fixed-rate ticker; the stagger interval is derived from the row count
    /// so a full room of rows still finishes inside the reveal phase.
    private let ticker = Timer.publish(every: 0.12, on: .main, in: .common).autoconnect()

    /// Seconds between rows, clamped so even a 20-player reveal lands in ~6s.
    private var stagger: Double {
        guard !rows.isEmpty else { return 0.5 }
        return min(0.5, max(tick, 6.0 / Double(rows.count)))
    }

    private var columns: Int { rows.count <= 5 ? 1 : (rows.count <= 10 ? 2 : 3) }

    var body: some View {
        VStack(spacing: 30) {
            VStack(spacing: 10) {
                Text(headline)
                    .font(.system(size: 60, weight: .black, design: .rounded))
                    .foregroundStyle(Color.white)
                    .multilineTextAlignment(.center)
                    .lineLimit(2)
                    .minimumScaleFactor(0.6)
                    .padding(.horizontal, 120)
            }

            if rows.isEmpty && spotlight == nil {
                Text(emptyMessage)
                    .font(.system(.title2, design: .rounded)).foregroundStyle(Color.white.opacity(0.5))
            } else {
                // Side by side in a bigger room, so the winner's card still fits.
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 14), count: columns),
                          spacing: 14) {
                    ForEach(Array(rows.enumerated()), id: \.element.id) { index, row in
                        if index < revealedCount {
                            revealRow(row)
                                .transition(.move(edge: .trailing).combined(with: .opacity))
                        }
                    }
                }
                .padding(.horizontal, columns == 1 ? 160 : 70)
            }

            if spotlightShown, let spotlight {
                spotlightCard(spotlight)
                    .transition(.scale(scale: 0.6).combined(with: .opacity))
            }
        }
        .onAppear(perform: reset)
        .onChange(of: roundKey) { _, _ in reset() }
        .onReceive(ticker) { _ in advance() }
    }

    private func reset() {
        revealedCount = 0
        spotlightShown = false
        elapsed = 0
    }

    private func advance() {
        if revealedCount < rows.count {
            elapsed += tick
            if elapsed >= stagger {
                elapsed = 0
                withAnimation(.easeOut(duration: 0.3)) { revealedCount += 1 }
            }
        } else if !spotlightShown, spotlight != nil {
            withAnimation(.spring(response: 0.5, dampingFraction: 0.55)) {
                spotlightShown = true
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { cheers += 1 }
        }
    }

    private func revealRow(_ row: TVRevealRow) -> some View {
        HStack(spacing: 20) {
            if row.isWinner {
                Image(systemName: "crown.fill")
                    .font(.system(.title2, design: .rounded)).foregroundStyle(TVTheme.yellow)
                    .frame(width: 44)
            }
            VStack(alignment: .leading, spacing: 4) {
                Text(row.name)
                    .font(.system(size: 32, weight: .bold, design: .rounded))
                    .foregroundStyle(row.isWinner ? RumpusLook.accent : Color.white)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
                if let sublabel = row.sublabel {
                    Text(sublabel)
                        .font(.system(.body, design: .rounded)).foregroundStyle(Color.white.opacity(0.55))
                        .lineLimit(2)
                }
            }
            Spacer()
            Text(row.detail)
                .font(.system(.title2, design: .rounded))
                .foregroundStyle(row.isWinner ? RumpusLook.accent : Color.white.opacity(0.9))
                .multilineTextAlignment(.trailing)
                .lineLimit(2)
        }
        .padding(.horizontal, 30).padding(.vertical, 16)
        .tvPanel(lit: row.isWinner)
    }

    /// The winner on solid yellow, with Rumpo in his crown beside it.
    private func spotlightCard(_ spotlight: TVRevealSpotlight) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(spotlight.title)
                .font(ShellTheme.display(28, weight: .bold))
                .foregroundStyle(RumpusLook.ink.opacity(0.7))
            Text(spotlight.name)
                .font(ShellTheme.display(68, weight: .black))
                .foregroundStyle(RumpusLook.ink)
                .lineLimit(1)
                .minimumScaleFactor(0.5)
            if let detail = spotlight.detail {
                Text(detail)
                    .font(ShellTheme.display(28, weight: .bold))
                    .foregroundStyle(RumpusLook.ink.opacity(0.8))
            }
        }
        .padding(.leading, 230).padding(.trailing, 60).padding(.vertical, 26)
        .background {
            RoundedRectangle(cornerRadius: ShellTheme.cardRadius, style: .continuous)
                .fill(RumpusLook.accent)
        }
        .overlay(alignment: .bottomLeading) {
            RumpoView(art: .crown, cheers: cheers)
                .frame(width: 230, height: 220, alignment: .bottom)
                .padding(.leading, 4)
        }
        .background {
            TVConfettiBurst(trigger: cheers, origin: UnitPoint(x: 0.5, y: 0.5))
                .frame(width: 1500, height: 900)
        }
    }
}
