import SwiftUI

// MARK: - The daily shelf: screens

private let shelfColors: [Color] = [PhonePlayDesign.indigo, PhonePlayDesign.cyan]

struct ShelfDailyRootView: View {
    @ObservedObject var game: ShelfDailyViewModel
    let onExit: () -> Void

    var body: some View {
        ZStack {
            RumpusStage()
            VStack(spacing: 0) {
                PhonePlayTopBar(title: barTitle, backTitle: "Games", onBack: onExit)
                screen
            }
        }
        .environment(\.sceneRumpo, .spy)
        .animation(PhonePlayDesign.smooth, value: game.stage)
    }

    private var barTitle: String {
        switch game.stage {
        case .intro, .done: return ""
        default:            return "Shelf \(game.index + 1) of \(game.puzzles.count)"
        }
    }

    @ViewBuilder
    private var screen: some View {
        switch game.stage {
        case .intro:
            intro
        case .look:
            VStack {
                Spacer(minLength: 0)
                MemoryLookView(items: game.puzzle.shelf, cols: game.puzzle.cols,
                               seconds: game.lookSeconds, onEnd: game.hide)
                    .id(game.index)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 20)
        case .gap:
            VStack(spacing: 16) {
                Spacer()
                Image(systemName: "eye.slash.fill")
                    .font(.scaled(size: 60, weight: .bold, design: .rounded))
                Text("Something is changing")
                    .font(.scaled(size: 26, weight: .black, design: .rounded))
                Spacer()
            }
            .foregroundStyle(Color.white)
        case .spot, .checked:
            spotting
        case .done:
            done
        }
    }

    private var intro: some View {
        ScrollView {
            VStack(spacing: 22) {
                RumpusGameIntro(title: "Today's shelf",
                                line: "Look, then spot what changed. Three shelves, about two minutes.")
                PhonePlayHowToCard(steps: [
                    "Remember the shelf: the things, their colours, how many and where.",
                    "It goes away and comes back with details changed.",
                    "Tap the spots that are different. The shelves get harder.",
                ], accent: PhonePlayDesign.cyan)
            }
            .padding(.horizontal, 22)
            .padding(.bottom, 30)
        }
        .rumpusPinned {
            PhonePlayBigButton(title: "Start", symbol: "eye.fill", colors: shelfColors) {
                game.start()
            }
        }
    }

    // MARK: Spot the changes

    /// Picks while choosing; once checked, yellow for right, red for a wrong
    /// pick and white for a change that was missed.
    private var rings: [Int: Color] {
        var out: [Int: Color] = [:]
        let changed: Set<Int> = game.puzzle.changedSlots
        for slot in game.picked {
            let wrong: Bool = game.stage == .checked && !changed.contains(slot)
            out[slot] = wrong ? PhonePlayDesign.red : RumpusLook.accent
        }
        if game.stage == .checked {
            for slot in changed where !game.picked.contains(slot) { out[slot] = Color.white }
        }
        return out
    }

    private var spotting: some View {
        ScrollView {
            VStack(spacing: 16) {
                Text(game.stage == .spot ? (game.wanted == 1 ? "Tap the spot that changed"
                                                             : "Tap the \(game.wanted) spots that changed")
                                         : (game.hits == game.wanted ? "You saw it all"
                                                                     : "\(game.hits) of \(game.wanted)"))
                    .font(.scaled(size: 26, weight: .black, design: .rounded))
                    .foregroundStyle(game.stage == .spot ? Color.white : RumpusLook.accent)
                    .multilineTextAlignment(.center)
                MemoryShelfView(items: game.puzzle.copy, cols: game.puzzle.cols, rings: rings,
                                onTap: { game.tap($0) })
                if game.stage == .checked {
                    PhonePlaySectionLabel(text: "How it was")
                    MemoryShelfView(items: game.puzzle.shelf, cols: game.puzzle.cols)
                        .padding(.horizontal, 50)
                    Text(game.changeLines.joined(separator: ". ") + ".")
                        .font(.scaled(size: 16, weight: .bold, design: .rounded))
                        .foregroundStyle(Color.white)
                        .multilineTextAlignment(.center)
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 12)
        }
        .rumpusPinned {
            if game.stage == .spot {
                PhonePlayBigButton(title: "Check", symbol: "checkmark", colors: shelfColors,
                                   enabled: game.canCheck) { game.check() }
            } else {
                PhonePlayBigButton(title: game.isLast ? "See how you did" : "Next shelf",
                                   symbol: "arrow.right", colors: shelfColors) { game.next() }
            }
        }
    }

    // MARK: Done for today

    private var done: some View {
        VStack(spacing: 18) {
            Spacer(minLength: 0)
            RumpoView(art: .spy)
                .frame(maxHeight: 210)
            Text("\(game.right) of \(game.spots)")
                .font(.scaled(size: 64, weight: .black, design: .rounded))
                .foregroundStyle(RumpusLook.accent)
            Text("changes spotted today")
                .font(.scaled(size: 19, weight: .bold, design: .rounded))
                .foregroundStyle(Color.white)
            Text(game.streak > 1 ? "\(game.streak) days in a row. Missing one day won't break it."
                                 : "Three new shelves tomorrow.")
                .font(.scaled(size: 16, weight: .semibold, design: .rounded))
                .foregroundStyle(PhonePlayDesign.text2)
                .multilineTextAlignment(.center)
            Spacer(minLength: 0)
            ShareLink(item: game.shareText) {
                Label("Share", systemImage: "square.and.arrow.up")
                    .font(.scaled(size: 17, weight: .heavy, design: .rounded))
                    .foregroundStyle(Color.white)
                    .padding(.vertical, 12)
            }
            PhonePlayBigButton(title: "Back to games", symbol: "house.fill", colors: shelfColors,
                               action: onExit)
        }
        .padding(.horizontal, 22)
        .padding(.bottom, 22)
    }
}
