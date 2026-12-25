#if DEBUG
import Foundation

/// Opens the app on one game screen with a made-up state, so a pull request's
/// CI run can take a picture of a screen that would otherwise need a table of
/// people. Debug builds only; nothing here is in the app people install.
///
///     RUMPUS_DEMO_GAME    a game id, e.g. "altered_memory"
///     RUMPUS_DEMO_STATE   that screen's state as the server would send it
///                         (JSON; see ios/demo-states and tools/demo_states.py)
///     RUMPUS_DEMO_PHONE   a Phone Play screen (PhonePlayViewModel.openDemo)
enum DemoState {
    private static var environment: [String: String] { ProcessInfo.processInfo.environment }

    static var phoneScreen: String? { environment["RUMPUS_DEMO_PHONE"] }

    static var room: Room? {
        guard let id = environment["RUMPUS_DEMO_GAME"], let game = GameID(rawValue: id) else { return nil }
        return Room(code: "DEMO42", gameID: game, players: [], state: .playing, phase: "play", tvConnected: true)
    }

    static var state: [String: AnyCodable]? {
        guard let text = environment["RUMPUS_DEMO_STATE"], let data = text.data(using: .utf8) else { return nil }
        return try? JSONDecoder().decode([String: AnyCodable].self, from: data)
    }
}
#endif
