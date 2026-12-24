import Foundation
import CoreGraphics

// All Socket.IO events flow through these typed messages.

// MARK: - Outbound (client → server)

enum ClientEvent: String {
    case joinRoom       = "join_room"
    case createRoom     = "create_room"
    case playerReady    = "player_ready"
    case gameAction     = "game_action"    // generic per-game payload
    case startGame      = "start_game"
    case beginGame      = "begin_game"     // host (or TV) lifts the rules gate
    case leaveRoom      = "leave_room"
    case addBot         = "add_bot"          // TV or host, lobby only
    case removeBot      = "remove_bot"
    case setContentPack = "set_content_pack" // question language (Trivia/KBC)
    case setTopic       = "set_topic"        // free-text quiz topic (lobby)
    case setOption      = "set_option"       // per-game lobby pick (Poker hands, chips...)
    case setCustomQuestions = "set_custom_questions" // make-your-own quiz
    // Game Night (TV or host, between games)
    case startNight     = "start_night"
    case nextGame       = "next_game"
    case endNight       = "end_night"
    case cheer          = "cheer"
    case gameFeedback   = "game_feedback"    // phone, on results: "love" or "skip"
    case restoreSeen    = "restore_seen"     // TV -> server: questions this family has already seen
    case restoreRoom    = "restore_room"     // TV -> server: bring my room back after a restart            // the TV cheers for the guest of honour
    case beginParty     = "begin_party"     // host (or TV): lift the Game Night welcome screen
    // Teams mode (TV or host; a phone may move itself)
    case setTeams       = "set_teams"
    case moveToTeam     = "move_to_team"
    case clearTeams     = "clear_teams"
    // Voice quizmaster (TV speaks, one phone listens)
    case claimMic       = "claim_mic"       // phone -> server: I hold the mic
    case voiceState      = "voice_state"     // TV/mic -> room: ask/listen/lock/grade
    case voiceTranscript = "voice_transcript" // mic phone -> room: partial/final
    case voiceVerdict    = "voice_verdict"   // mic/TV -> room: grading result
}

// MARK: - Inbound (server → client)

enum ServerEvent: String {
    case roomJoined     = "room_joined"
    case roomUpdated    = "room_updated"
    case gameStarted    = "game_started"
    case gameBegun      = "game_begun"     // rules gate lifted, engine started
    case gameState      = "game_state"     // board update for TV
    case privateState   = "private_state"  // private data for phone only
    case gameEnded      = "game_ended"
    case error          = "error"
    case roomClosed     = "room_closed"
    case hostLine       = "host_line"      // Game Night show host banter (TV speaks it)
    case seenState      = "seen_state"     // server -> TV: what this game used, for the TV to remember
    // Voice quizmaster
    case micReassigned  = "mic_reassigned"
    case voiceState      = "voice_state"
    case voiceTranscript = "voice_transcript"
    case voiceVerdict    = "voice_verdict"
}

// MARK: - Payloads

struct JoinRoomPayload: Encodable {
    let roomCode: String
    let playerName: String
    let playerID: String
    let isTV: Bool         // TV app sends true; phone sends false
    /// One random id per app launch. A phone that was backgrounded and comes
    /// back re-joins with the same one, so the server can tell "the same
    /// phone, whose old socket has not timed out yet" from "a second phone
    /// sharing this device id" and hand the first one its own seat back
    /// instead of creating a duplicate player.
    let clientID: String = JoinRoomPayload.launchID
    /// The phone's Game Center player, hashed (GameCenterManager.shared.gcID).
    /// nil for a guest, and then left out of the message entirely.
    var gcID: String? = nil
    /// The server's Game Center sign-in token (games/gc_auth.py). The server
    /// only keeps `gcID` when this proves it, so nobody can join as someone
    /// else's Game Center player.
    var gcToken: String? = nil
    /// The keys this phone was handed with its seats (SeatKeys). A dropped
    /// seat is only given back to a phone that shows its key, because the
    /// player id alone is known to everyone in the room. nil from the TV.
    var seatKeys: [String]? = nil

    static let launchID = UUID().uuidString
}

/// What the TV remembers having seen, by kind of content (server:
/// games/content_service.py restore_seen). Short hashes, not the questions.
struct RestoreSeenPayload: Encodable {
    let roomCode: String
    let seen: [String: [String]]
}

/// next_game with `replay`: play the game that just ended once more first.
struct NextGamePayload: Encodable {
    let roomCode: String
    var replay: Bool = false
}

/// The TV's room code and the resume blob it kept (Room.resume).
struct RestoreRoomPayload: Encodable {
    let roomCode: String
    let resume: String
}

struct SeenStateResponse: Decodable {
    let roomCode: String
    let seen: [String: [String]]
}

struct CreateRoomPayload: Encodable {
    let gameID: String
    let hostName: String
    let hostID: String
}

struct GameActionPayload: Encodable {
    let roomCode: String
    let playerID: String
    let action: String          // e.g. "answer", "bet", "move"
    let data: [String: AnyCodable]
}

struct RoomJoinedResponse: Decodable {
    let room: Room
    let playerID: String
    /// Proof that this seat is ours, for SeatKeys. nil on the TV and from
    /// an older server.
    let seatKey: String?
}

/// The seat keys of the latest room this phone joined, kept across launches
/// so it can take its own seat back after the app was closed.
enum SeatKeys {
    private static let roomKey = "aurora_seat_keys_room"
    private static let keysKey = "aurora_seat_keys"

    static func load(room code: String) -> [String] {
        let store = UserDefaults.standard
        guard store.string(forKey: roomKey) == code else { return [] }
        return store.stringArray(forKey: keysKey) ?? []
    }

    static func remember(_ key: String?, room code: String) {
        guard let key, !key.isEmpty else { return }
        let others: [String] = load(room: code).filter { $0 != key }
        UserDefaults.standard.set(code, forKey: roomKey)
        UserDefaults.standard.set(Array(([key] + others).prefix(8)), forKey: keysKey)
    }
}

struct GameStateResponse: Decodable {
    let roomCode: String
    let boardState: [String: AnyCodable]   // TV renders this
}

/// One line of the Game Night show host (games/show_host.py). `text` is the
/// spoken line (fixed wording, in the voice pack); `headline` is shown above it
/// and may carry a name ("Asha takes the lead!"). `seq` only grows.
struct HostLine: Decodable, Equatable, Identifiable {
    let roomCode: String
    let seq: Int
    let moment: String
    let text: String
    let headline: String
    var id: Int { seq }
}

struct PrivateStateResponse: Decodable {
    let roomCode: String
    let playerID: String
    let privateData: [String: AnyCodable]  // only sent to that phone
}

struct ErrorResponse: Decodable {
    let message: String
    let code: String?
    /// What to do about it, in plain English (games/native_hub/errors.py).
    let hint: String?
    /// True when the room is gone for good: leave the game screen.
    let fatal: Bool?

    /// "Headline\nhint", the form the phone's error screen shows.
    var displayText: String {
        guard let hint, !hint.isEmpty else { return message }
        return message + "\n" + hint
    }
}

/// The server dropped the room (idle too long, expired, or the TV left).
struct RoomClosedResponse: Decodable {
    let roomCode: String
    let reason: String?
    let message: String?
    let hint: String?
}

// MARK: - Voice quizmaster payloads

struct ClaimMicPayload: Encodable {
    let roomCode: String
    let playerID: String
}

struct VoiceStatePayload: Encodable {
    let roomCode: String
    let state: String        // ask | listen | lock | grade
    let questionID: String
}

struct VoiceTranscriptPayload: Encodable {
    let roomCode: String
    let playerID: String
    let text: String
    let isFinal: Bool
    let confidence: Double
}

struct VoiceVerdictPayload: Encodable {
    let roomCode: String
    let correct: Bool?
    let text: String
}

struct MicReassignedResponse: Decodable {
    let roomCode: String
    let playerID: String
    let playerName: String
}

struct VoiceStateResponse: Decodable {
    let roomCode: String
    let state: String
    let questionID: String
}

struct VoiceTranscriptResponse: Decodable {
    let roomCode: String
    let playerID: String
    let text: String
    let isFinal: Bool
    let confidence: Double
}

struct VoiceVerdictResponse: Decodable {
    let roomCode: String
    let correct: Bool?
    let text: String
}

// MARK: - AnyCodable helper (encode/decode arbitrary JSON values)

struct AnyCodable: Codable {
    let value: Any

    init(_ value: Any) { self.value = value }

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if let v = try? container.decode(Bool.self)   { value = v; return }
        if let v = try? container.decode(Int.self)    { value = v; return }
        if let v = try? container.decode(Double.self) { value = v; return }
        if let v = try? container.decode(String.self) { value = v; return }
        if let v = try? container.decode([AnyCodable].self) {
            value = v.map(\.value); return
        }
        if let v = try? container.decode([String: AnyCodable].self) {
            value = v.mapValues(\.value); return
        }
        value = NSNull()
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch value {
        case let v as Bool:               try container.encode(v)
        case let v as Int:                try container.encode(v)
        case let v as Double:             try container.encode(v)
        // CGFloat/Float are not Double at runtime; without these a touch
        // coordinate or slider value silently went out as null.
        case let v as CGFloat:            try container.encode(Double(v))
        case let v as Float:              try container.encode(Double(v))
        case let v as String:             try container.encode(v)
        case let v as [Any]:
            try container.encode(v.map { AnyCodable($0) })
        case let v as [String: Any]:
            try container.encode(v.mapValues { AnyCodable($0) })
        default:
            try container.encodeNil()
        }
    }
}
