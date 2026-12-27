import Foundation

// MARK: - Knot Alone: the ropes
//
// Loose ropes in a tray, over and under each other. A rope is a row of points
// in three dimensions, three apart, on a tray 100 wide and 126 high. A phone
// works out how they bend (static/play/js/ropes/sim.js); this is only what the
// server and the saved levels say about where they lie.

struct RopePoint: Equatable {
    var x: Double
    var y: Double
    /// How high it lies. The higher rope of two is drawn over the other.
    var z: Double
}

/// One rope: where it lies, and in a room whose it is.
struct RopeLine: Equatable {
    var points: [RopePoint] = []
    /// Nothing crossed it, so it has wound back into its screw.
    var gone = false
    /// Which of its two ends are screwed down.
    var screws: [Bool] = [true, false]
    var owner = ""
    var name = ""
    /// Each person's own number, for their colour.
    var colour = 0

    var initial: String { String(name.prefix(1)).uppercased() }

    /// Ropes travel as base64: x, y and z of each point, 16 bits each, in hundredths.
    static func points(from text: String) -> [RopePoint] {
        guard let data = Data(base64Encoded: text) else { return [] }
        let bytes = [UInt8](data)
        let values: [Double] = stride(from: 0, to: bytes.count - 1, by: 2).map { at in
            let raw = UInt16(bytes[at]) | UInt16(bytes[at + 1]) << 8
            return Double(Int16(bitPattern: raw)) / 100
        }
        return stride(from: 0, to: values.count - 2, by: 3).map {
            RopePoint(x: values[$0], y: values[$0 + 1], z: values[$0 + 2])
        }
    }
}

// MARK: - The room's knot

/// One knot as the server sends it: the room's, or one team's in a race.
struct RopeSide: Equatable {
    var team = ""
    var wins = 0
    var ropes: [RopeLine] = []
    var pulls = 0
    /// Who pulled last.
    var lastBy: String? = nil
    /// Changes when the ropes are laid out anew.
    var deal = ""

    /// The ropes that have come out.
    var out: Int { ropes.filter(\.gone).count }

    init() {}

    init(_ value: Any?) {
        guard let d = value as? [String: Any] else { return }
        team = d["team"] as? String ?? ""
        wins = d["wins"] as? Int ?? 0
        pulls = d["pulls"] as? Int ?? 0
        deal = d["deal"] as? String ?? ""
        lastBy = (d["last"] as? [String: Any])?["by"] as? String
        ropes = (d["ropes"] as? [Any] ?? []).compactMap { $0 as? [String: Any] }.map { rope in
            RopeLine(points: RopeLine.points(from: rope["points"] as? String ?? ""),
                     gone: rope["gone"] as? Bool ?? false,
                     screws: (rope["screws"] as? [Any] ?? []).compactMap { $0 as? Bool },
                     owner: rope["owner"] as? String ?? "", name: rope["name"] as? String ?? "",
                     colour: rope["colour"] as? Int ?? 0)
        }
    }

    /// What moved since (the game_frame event).
    mutating func take(_ frame: [String: AnyCodable]) {
        guard frame["deal"]?.value as? String == deal else { return }
        for (key, value) in frame["ropes"]?.value as? [String: Any] ?? [:] {
            guard let at = Int(key), ropes.indices.contains(at), let text = value as? String else { continue }
            let points = RopeLine.points(from: text)
            if points.count == ropes[at].points.count { ropes[at].points = points }
        }
        for (at, value) in (frame["gone"]?.value as? [Any] ?? []).enumerated() {
            if ropes.indices.contains(at), let gone = value as? Bool { ropes[at].gone = gone }
        }
    }
}
