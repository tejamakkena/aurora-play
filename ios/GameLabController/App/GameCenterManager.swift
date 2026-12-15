import SwiftUI
import GameKit
import CryptoKit

// MARK: - Game Center sign-in
//
// Game Center is the only login Rumpus has: Apple shows its own prompt,
// the app never sees a password, and a player who says no (or has no Game
// Center) still plays exactly as before on the device id. Signing in adds
// two things:
//
//   * the Game Center name is used as the player's name until they pick one;
//   * the join message carries `gcID`, so the TV's house leaderboard
//     (Shared/Models/HouseBoard.swift) can count the same person across
//     rooms and nights.
//
// `gcID` is a short salted hash of Apple's team player id. The server and the
// other phones only ever see the hash, never Apple's id.
//
// Scores and the profile are only saved on the server for a signed-in player.
// The phone asks Game Center for a signature Apple makes over its team player
// id, posts it to /api/auth/gamecenter (games/gc_auth.py), which checks it
// against Apple's published key, and gets back a token that every save then
// carries (ServerAuth in Shared/Constants.swift). A guest still plays every
// game; their Daily and NeuroPulse results just stay on the phone.

@MainActor
final class GameCenterManager: ObservableObject {
    static let shared = GameCenterManager()

    enum State: Equatable {
        /// Asked Apple, no answer yet.
        case unknown
        /// Not signed in, or the player declined.
        case signedOut
        case signedIn
    }

    @Published private(set) var state: State = .unknown
    /// The Game Center name ("" until signed in).
    @Published private(set) var alias = ""
    /// 16 hex characters, or nil for a guest.
    @Published private(set) var gcID: String? = nil

    private var started = false
    private static let nameKey = "aurora_player_name"

    /// The server's sign-in token, and when to fetch a fresh one.
    private struct ServerToken {
        let value: String
        let refreshAfter: Date
    }
    private var serverTokenCache: ServerToken?
    private var serverTokenTask: Task<ServerToken?, Never>?

    var isSignedIn: Bool { state == .signedIn }

    /// Starts the sign-in. Safe to call more than once; Apple shows its own
    /// prompt the first time, and at most a few more times if it is dismissed.
    func start() {
        guard !started else { return }
        started = true
        ServerAuth.tokenProvider = { await GameCenterManager.shared.serverToken() }
        GKLocalPlayer.local.authenticateHandler = { [weak self] viewController, _ in
            Task { @MainActor in
                self?.handle(viewController)
            }
        }
    }

    /// Asks again (the profile's "Try again" row), after a dismissed prompt.
    func retry() {
        started = false
        start()
    }

    private func handle(_ viewController: UIViewController?) {
        if let viewController {
            Self.present(viewController)
            return
        }
        let local = GKLocalPlayer.local
        guard local.isAuthenticated else {
            state = .signedOut
            alias = ""
            gcID = nil
            serverTokenCache = nil
            return
        }
        alias = local.alias
        gcID = Self.hash(local.teamPlayerID)
        state = .signedIn
        adoptNameIfEmpty()
        // Fetch the server token now, so the first join and the first save
        // already carry it.
        Task { _ = await self.serverToken() }
    }

    // MARK: Signing saves in

    /// A token proving to the server that this phone is signed in to Game
    /// Center as this player, or nil for a guest. Fetched once and reused,
    /// refreshed every few hours so a server restart never strands a save
    /// for long.
    /// The token already fetched, for messages that cannot wait for one
    /// (a room join). nil for a guest or before the first fetch finishes.
    var cachedServerToken: String? { serverTokenCache?.value }

    func serverToken() async -> String? {
        guard isSignedIn else { return nil }
        if let cached = serverTokenCache, cached.refreshAfter > Date() { return cached.value }
        if let running = serverTokenTask { return await running.value?.value }
        let task = Task { await self.fetchServerToken() }
        serverTokenTask = task
        let fresh = await task.value
        serverTokenTask = nil
        if let fresh { serverTokenCache = fresh }
        return fresh?.value
    }

    private func fetchServerToken() async -> ServerToken? {
        let local = GKLocalPlayer.local
        guard local.isAuthenticated else { return nil }
        let teamPlayerID = local.teamPlayerID
        let proof: (url: URL, signature: Data, salt: Data, timestamp: UInt64)? =
            await withCheckedContinuation { continuation in
                local.fetchItems(forIdentityVerificationSignature: { url, signature, salt, timestamp, error in
                    if let url, let signature, let salt, error == nil {
                        continuation.resume(returning: (url, signature, salt, timestamp))
                    } else {
                        continuation.resume(returning: nil)
                    }
                })
            }
        guard let proof else { return nil }
        let body: [String: Any] = [
            "playerID": teamPlayerID,
            "bundleID": Bundle.main.bundleIdentifier ?? "",
            "publicKeyURL": proof.url.absoluteString,
            "signature": proof.signature.base64EncodedString(),
            "salt": proof.salt.base64EncodedString(),
            "timestamp": proof.timestamp,
        ]
        var request = URLRequest(url: AppConstants.serverURL.appendingPathComponent("api/auth/gamecenter"))
        request.httpMethod = "POST"
        request.timeoutInterval = 30
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try? JSONSerialization.data(withJSONObject: body)
        guard let (data, response) = try? await URLSession.shared.data(for: request),
              (response as? HTTPURLResponse)?.statusCode == 200,
              let json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let value = json["token"] as? String, !value.isEmpty else { return nil }
        return ServerToken(value: value, refreshAfter: Date().addingTimeInterval(6 * 3600))
    }

    /// The Game Center name becomes the player's name only while they have not
    /// chosen one; it never overwrites a name someone typed.
    private func adoptNameIfEmpty() {
        let defaults = UserDefaults.standard
        let saved = (defaults.string(forKey: Self.nameKey) ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        guard saved.isEmpty else { return }
        let words = alias.components(separatedBy: .whitespacesAndNewlines).filter { !$0.isEmpty }
        let name = String(words.joined(separator: " ").prefix(20))
        if !name.isEmpty { defaults.set(name, forKey: Self.nameKey) }
    }

    /// First 16 hex characters of a SHA-256 over a fixed salt and Apple's id.
    /// The server accepts exactly this shape (utils/validators.py gc_id).
    nonisolated static func hash(_ playerID: String) -> String {
        let digest = SHA256.hash(data: Data(("aurora-play|" + playerID).utf8))
        return digest.prefix(8).map { String(format: "%02x", $0) }.joined()
    }

    private static func present(_ viewController: UIViewController) {
        let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
        let scene = scenes.first(where: { $0.activationState == .foregroundActive }) ?? scenes.first
        guard var top = scene?.keyWindow?.rootViewController else { return }
        while let next = top.presentedViewController { top = next }
        top.present(viewController, animated: true)
    }
}

// MARK: - A line for the profile screen

/// "Game Center: signed in as X" / "Not signed in", with the reason it matters.
struct GameCenterStatusRow: View {
    @ObservedObject private var gc = GameCenterManager.shared

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: gc.isSignedIn ? "checkmark.seal.fill" : "gamecontroller")
                .font(.scaled(size: 22, weight: .bold, design: .rounded))
                .foregroundStyle(gc.isSignedIn ? PhonePlayDesign.green : Color.white.opacity(0.5))
            VStack(alignment: .leading, spacing: 2) {
                Text(gc.isSignedIn ? "Game Center: \(gc.alias)" : "Game Center: not signed in")
                    .font(.scaled(size: 16, weight: .bold, design: .rounded))
                    .foregroundStyle(Color.white)
                Text(gc.isSignedIn
                     ? "Your scores count on the leaderboards."
                     : "Sign in to Game Center in Settings so your scores count on the leaderboards.")
                    .font(.scaled(size: 13, weight: .medium, design: .rounded))
                    .foregroundStyle(Color.white.opacity(0.6))
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
            if gc.state == .signedOut {
                Button("Try again") { gc.retry() }
                    .font(.scaled(size: 14, weight: .bold, design: .rounded))
            }
        }
        .padding(14)
        .background(RoundedRectangle(cornerRadius: 14, style: .continuous)
            .fill(Color.white.opacity(0.07)))
        .accessibilityElement(children: .combine)
    }
}
