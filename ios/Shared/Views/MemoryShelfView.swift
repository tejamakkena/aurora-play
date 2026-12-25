import SwiftUI

// MARK: - Altered Memory: drawing the shelf
//
// The same drawings as the web page (static/play/js/games/altered.js), from
// the same table (MemoryArtData), so a detail never looks changed only because
// two people are on different screens.

/// One thing, in one of the six colours, or in plain lilac when a question is
/// asking what colour it was.
struct MemoryThingView: View {
    let thing: String
    var colour: String? = nil

    private struct Layer {
        let paint: String
        let path: Path
    }

    /// Every drawing, read once from its text.
    private static let art: [String: [Layer]] = MemoryArtData.things.mapValues { shapes in
        shapes.map { Layer(paint: $0.0, path: MemoryThingView.path(from: $0.1)) }
    }

    var body: some View {
        Canvas { context, size in
            // The drawings are 100 square, with a little room at the sides.
            let scale: CGFloat = min(size.width / 106, size.height / 100)
            context.translateBy(x: (size.width - 100 * scale) / 2, y: (size.height - 100 * scale) / 2)
            context.scaleBy(x: scale, y: scale)
            let ink = Color(hex: MemoryArtData.ink)
            let fill = Color(hex: MemoryArtData.colours[colour ?? ""] ?? "9C86E0")
            let line = StrokeStyle(lineWidth: 4, lineCap: .round, lineJoin: .round)
            for layer in Self.art[thing] ?? [] {
                switch layer.paint {
                case "main":
                    context.fill(layer.path, with: .color(fill))
                    context.stroke(layer.path, with: .color(ink), style: line)
                case "ink":
                    context.fill(layer.path, with: .color(ink))
                case "shade":
                    context.fill(layer.path, with: .color(Color.black.opacity(0.18)))
                case "light":
                    context.fill(layer.path, with: .color(Color.white.opacity(0.55)))
                default:
                    context.stroke(layer.path, with: .color(ink), style: line)
                }
            }
        }
        .aspectRatio(1.06, contentMode: .fit)
        .accessibilityHidden(true)
    }

    /// Reads "M12 52 C12 31 29 14 50 14 Z": absolute M, L, C, Q and Z only.
    private static func path(from text: String) -> Path {
        var path = Path()
        var command: Character = "M"
        var numbers: [CGFloat] = []
        for word in text.split(separator: " ") {
            var digits: Substring = word
            if let first = word.first, first.isLetter {
                command = first
                digits = word.dropFirst()
                if command == "Z" { path.closeSubpath() }
            }
            if let number = Double(digits) { numbers.append(CGFloat(number)) }
            let n: [CGFloat] = numbers
            switch (command, n.count) {
            case ("M", 2):
                path.move(to: CGPoint(x: n[0], y: n[1]))
                numbers = []
            case ("L", 2):
                path.addLine(to: CGPoint(x: n[0], y: n[1]))
                numbers = []
            case ("Q", 4):
                path.addQuadCurve(to: CGPoint(x: n[2], y: n[3]), control: CGPoint(x: n[0], y: n[1]))
                numbers = []
            case ("C", 6):
                path.addCurve(to: CGPoint(x: n[4], y: n[5]), control1: CGPoint(x: n[0], y: n[1]),
                              control2: CGPoint(x: n[2], y: n[3]))
                numbers = []
            default:
                break
            }
        }
        return path
    }
}

/// The lilac tile everything stands on: every colour, white included, shows
/// up against it.
struct MemoryTile: View {
    var ring: Color? = nil

    var body: some View {
        GeometryReader { geo in
            let shape = RoundedRectangle(cornerRadius: geo.size.width * 0.16, style: .continuous)
            shape
                .fill(Color(hex: "CBBAF5"))
                .overlay {
                    if let ring {
                        shape.strokeBorder(ring, lineWidth: max(4, geo.size.width * 0.045))
                    }
                }
        }
    }
}

/// One spot: a single thing, a pair, a triangle or a square of them.
struct MemorySpotView: View {
    let item: MemoryItem
    var ring: Color? = nil

    private var rows: [Int] {
        switch item.count {
        case 1:  return [1]
        case 2:  return [2]
        case 3:  return [2, 1]
        default: return [2, 2]
        }
    }

    var body: some View {
        GeometryReader { geo in
            let side: CGFloat = geo.size.width
            let each: CGFloat = side * (item.count == 1 ? 0.72 : 0.4)
            VStack(spacing: side * 0.03) {
                ForEach(Array(rows.enumerated()), id: \.offset) { row in
                    HStack(spacing: side * 0.03) {
                        ForEach(0..<row.element, id: \.self) { _ in
                            MemoryThingView(thing: item.thing, colour: item.colour)
                                .frame(width: each, height: each)
                        }
                    }
                }
            }
            .frame(width: geo.size.width, height: geo.size.height)
        }
        .background { MemoryTile(ring: ring) }
        .aspectRatio(1, contentMode: .fit)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(item.spoken)
    }
}

/// The whole shelf. `rings` marks spots (what changed, what was picked).
struct MemoryShelfView: View {
    let items: [MemoryItem]
    let cols: Int
    var spacing: CGFloat = 8
    var rings: [Int: Color] = [:]
    var onTap: ((Int) -> Void)? = nil

    private var rows: Int { max(1, (items.count + cols - 1) / max(1, cols)) }

    var body: some View {
        VStack(spacing: spacing) {
            ForEach(0..<rows, id: \.self) { row in
                HStack(spacing: spacing) {
                    ForEach(0..<cols, id: \.self) { col in
                        spot(row * cols + col)
                    }
                }
            }
        }
        .aspectRatio(CGFloat(cols) / CGFloat(rows), contentMode: .fit)
    }

    @ViewBuilder
    private func spot(_ slot: Int) -> some View {
        if items.indices.contains(slot) {
            if let onTap {
                Button { onTap(slot) } label: {
                    MemorySpotView(item: items[slot], ring: rings[slot])
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(rings[slot] == nil ? [] : .isSelected)
            } else {
                MemorySpotView(item: items[slot], ring: rings[slot])
            }
        }
    }
}

/// What to draw beside an answer: the thing, or a blob of the colour.
struct MemoryOptionFace: View {
    let option: MemoryOption
    let size: CGFloat

    var body: some View {
        if let thing = option.thing {
            MemoryThingView(thing: thing)
                .padding(size * 0.1)
                .frame(width: size, height: size)
                .background { MemoryTile() }
        } else if let colour = option.colour {
            Circle()
                .fill(Color(hex: MemoryArtData.colours[colour] ?? "9C86E0"))
                .overlay { Circle().strokeBorder(Color(hex: MemoryArtData.ink), lineWidth: size * 0.07) }
                .frame(width: size * 0.8, height: size * 0.8)
        }
    }
}
