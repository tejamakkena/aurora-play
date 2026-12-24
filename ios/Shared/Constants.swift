import Foundation
import SwiftUI
#if canImport(UIKit)
import UIKit
#endif

enum AppConstants {
    // Stable, permanent deployment -- no more rebuilding every time a LAN
    // IP changes. Render's free tier sleeps after ~15 min idle and takes
    // 30-60s to wake on the first request after that; that's expected, not
    // a bug.
    static let defaultServerURL = URL(string: "https://gamelab2.onrender.com")!

    /// UserDefaults key for a host-chosen server, e.g. a laptop on the party
    /// Wi-Fi ("http://192.168.1.20:5000") when the internet is unreliable.
    static let serverOverrideKey = "aurora_server_url"

    /// The game server: a saved override (set from the phone's join screen),
    /// else an `AuroraServerURL` Info.plist value baked in at build time,
    /// else the hosted default.
    static var serverURL: URL {
        if let saved = UserDefaults.standard.string(forKey: serverOverrideKey),
           let url = validServerURL(saved) {
            return url
        }
        if let baked = Bundle.main.object(forInfoDictionaryKey: "AuroraServerURL") as? String,
           let url = validServerURL(baked) {
            return url
        }
        return defaultServerURL
    }

    /// Accepts "192.168.1.20:5000" or a full http(s) URL; nil if unusable.
    static func validServerURL(_ raw: String) -> URL? {
        var text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return nil }
        if !text.lowercased().hasPrefix("http://") && !text.lowercased().hasPrefix("https://") {
            text = "http://" + text
        }
        guard let url = URL(string: text), let host = url.host, !host.isEmpty else { return nil }
        return url
    }

    /// The native apps talk to their own Socket.IO namespace, kept separate
    /// from the browser games so the two cannot collide.
    static let socketNamespace = "/native"

    /// Stable per-device identifier, persisted in UserDefaults.
    ///
    /// UserDefaults rides along in an iCloud/iTunes backup, so a phone set
    /// up from another phone's backup used to come up with that phone's id.
    /// The server reads one id as one seat, so the two phones shared a seat:
    /// one colour, one turn and one score between them, which is what made
    /// Four in a Row drop the same colour disc for both people.
    ///
    /// The vendor identifier is per-device and is not restored from a
    /// backup, so storing it alongside the id tells us when the id has
    /// landed on a different handset -- and a fresh one is minted.
    static var deviceID: String {
        let key = "gamelab_device_id"
        let vendorKey = "gamelab_device_vendor_id"
        #if canImport(UIKit)
        let vendor = UIDevice.current.identifierForVendor?.uuidString ?? ""
        #else
        // Not an iOS/tvOS build (a host `swift build` of the shared package):
        // no handset to tie the id to, so an existing id is always kept.
        let vendor = ""
        #endif
        let defaults = UserDefaults.standard
        if let existing = defaults.string(forKey: key), !existing.isEmpty {
            let recorded = defaults.string(forKey: vendorKey)
            if recorded == nil {
                // First run after this shipped: the id predates the check,
                // so it keeps its id (profiles and ratings are keyed on it)
                // and records the handset it is on from here on.
                defaults.set(vendor, forKey: vendorKey)
                return existing
            }
            if vendor.isEmpty || recorded == vendor { return existing }
        }
        let new = UUID().uuidString
        defaults.set(new, forKey: key)
        defaults.set(vendor, forKey: vendorKey)
        // A new handset gets a new secret too, or it could claim the seat of
        // the phone it was restored from.
        defaults.removeObject(forKey: seatKeyName)
        return new
    }

    private static let seatKeyName = "gamelab_seat_key"

    /// The secret that proves a seat is this phone's. Everyone in a room can
    /// see everyone's `deviceID` (it is the player id), so on its own it let
    /// another phone sit down in your seat; this is only ever sent to the
    /// server, which never passes it on.
    static var seatKey: String {
        _ = deviceID // mints a fresh pair on a new handset
        let defaults = UserDefaults.standard
        if let existing = defaults.string(forKey: seatKeyName), !existing.isEmpty { return existing }
        let new = UUID().uuidString
        defaults.set(new, forKey: seatKeyName)
        return new
    }
}

// MARK: - Signing saves in as the Game Center player

/// Adds the server's Game Center sign-in token to a save (games/gc_auth.py).
/// Scores and profiles are only kept for a signed-in Game Center player, so
/// nobody can post a made-up score. The iPhone app sets `tokenProvider` at
/// launch (GameCenterManager); without a sign-in there is no token, and the
/// server refuses the save.
enum ServerAuth {
    static var tokenProvider: (() async -> String?)?

    /// Adds the header; false when the player is not signed in.
    @discardableResult
    static func sign(_ request: inout URLRequest) async -> Bool {
        guard let provider = tokenProvider, let token = await provider() else { return false }
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        return true
    }
}

// MARK: - Color(hex:) convenience

extension Color {
    init(hex: String) {
        let hex = hex.trimmingCharacters(in: CharacterSet.alphanumerics.inverted)
        var int: UInt64 = 0
        Scanner(string: hex).scanHexInt64(&int)
        let r = Double((int >> 16) & 0xFF) / 255
        let g = Double((int >>  8) & 0xFF) / 255
        let b = Double((int >>  0) & 0xFF) / 255
        self.init(red: r, green: g, blue: b)
    }
}
