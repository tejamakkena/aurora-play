import SwiftUI
import UIKit

// MARK: - Rumpo, moving
//
// Rumpo is drawn as a stack of 3D-rendered pieces (body, eyes, lids, hat, each
// arm with what it holds), and each piece turns on its own joint. The pieces
// and their movements come from tools/rumpo_art: one sheet of pieces per pose
// in Rumpo.xcassets, and every movement in rumpo-rigs.json.
//
// The movements are handed to Core Animation once and then run outside the
// app, so a screen full of Rumpos costs no main-thread work. He holds still for
// Reduce Motion and in Low Power Mode, and stops when his screen goes away.

/// Every Rumpo there is. Raw values are the names in rumpo-rigs.json.
enum RumpoArt: String, CaseIterable {
    /// The phone's opening scene, with Rumpo in it.
    case party
    /// The same party without him: the backdrop of the TV's game list.
    case stage
    /// Only the room and its lights, still enough to read a game board over.
    case garland
    case headsUp
    case guessSong
    case truthOrDare
    case wouldYouRather
    case spy
    case mafia
    case hotPotato
    case pointAt
    case roadTrip
    case tv
    case lights
    case rush
    case twenty48
    // Poses that only the TV's games need.
    case quiz
    case cards
    case dice
    case crown
    case loot
    case paint
    case chips
    case gavel
    case bomb
    case boat
    case balls
}

/// One pose from rumpo-rigs.json. Places are shares of the picture's size.
struct RumpoRig: Decodable {
    struct Node: Decodable {
        struct Tracks: Decodable {
            /// Degrees clockwise, scales, shifts (shares of the width), opacity,
            /// and which frame of a strip to show. Thirty samples a second.
            let r: [CGFloat]?
            let sx: [CGFloat]?
            let sy: [CGFloat]?
            let x: [CGFloat]?
            let y: [CGFloat]?
            let a: [CGFloat]?
            let f: [Int]?
        }

        let joint: [CGFloat]
        let rect: [CGFloat]?
        /// Where the piece sits on the pose's sheet.
        let uv: [CGFloat]?
        let frames: [[CGFloat]]?
        /// A picture of its own instead of a piece of the sheet.
        let image: String?
        let parent: Int?
        /// The node that jumps when Rumpo cheers.
        let cheers: Bool?
        let tracks: Tracks
    }

    let loop: Double
    let aspect: CGFloat
    /// The moment to hold when he is not moving.
    let still: Int
    let nodes: [Node]

    static let all: [String: RumpoRig] = {
        guard let url = Bundle.main.url(forResource: "rumpo-rigs", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let rigs = try? JSONDecoder().decode([String: RumpoRig].self, from: data) else {
            assertionFailure("rumpo-rigs.json is missing or does not match RumpoRig")
            return [:]
        }
        return rigs
    }()
}

/// Rumpo in one pose, moving. Sizes itself like a picture: give it a frame.
/// Decorative, so VoiceOver skips him: the card around him says the name.
struct RumpoView: View {
    let art: RumpoArt
    /// Set false for small copies, where movement would only distract.
    var moves: Bool = true
    /// Add one to make him jump for joy.
    var cheers: Int = 0
    var contentMode: ContentMode = .fit

    var body: some View {
        if let rig = RumpoRig.all[art.rawValue] {
            RumpoStage(name: art.rawValue, rig: rig, moves: moves, cheers: cheers)
                .aspectRatio(rig.aspect, contentMode: contentMode)
                .allowsHitTesting(false)
                .accessibilityHidden(true)
        }
    }
}

private struct RumpoStage: UIViewRepresentable {
    let name: String
    let rig: RumpoRig
    let moves: Bool
    let cheers: Int

    func makeUIView(context: Context) -> RumpoStageView {
        let view = RumpoStageView(name: name, rig: rig)
        view.moves = moves
        view.cheers = cheers
        return view
    }

    func updateUIView(_ view: RumpoStageView, context: Context) {
        view.moves = moves
        view.cheers = cheers
    }
}

final class RumpoStageView: UIView {
    private let rig: RumpoRig
    private let canvas: CGSize
    /// Everything is laid out once at `canvas` size, and this scales it to fit.
    private let stage = CALayer()
    /// One per node, in the rig's order.
    private var joints: [CALayer] = []
    private var pictures: [CALayer?] = []
    private var jumper: CALayer?
    private var isPlaying = false

    var moves: Bool = true {
        didSet { if moves != oldValue { refresh() } }
    }

    var cheers: Int = 0 {
        didSet { if cheers > oldValue { cheer() } }
    }

    init(name: String, rig: RumpoRig) {
        self.rig = rig
        canvas = CGSize(width: 1000, height: 1000 / max(rig.aspect, 0.01))
        super.init(frame: .zero)
        isUserInteractionEnabled = false
        backgroundColor = .clear
        build()
        load("rumpo-" + name)

        let center = NotificationCenter.default
        for change in [UIAccessibility.reduceMotionStatusDidChangeNotification,
                       Notification.Name.NSProcessInfoPowerStateDidChange,
                       UIApplication.didBecomeActiveNotification] {
            center.addObserver(self, selector: #selector(conditionsChanged), name: change, object: nil)
        }
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError("RumpoStageView is made in code") }

    // MARK: Layers

    private func build() {
        stage.bounds = CGRect(origin: .zero, size: canvas)
        layer.addSublayer(stage)
        var holders: [CALayer] = []
        for node in rig.nodes {
            let joint = plate(turningOn: node.joint)
            (node.parent.map { holders[$0] } ?? stage).addSublayer(joint)
            joints.append(joint)

            // The cheer jumps on a layer of its own, so it adds to the loop.
            var holder = joint
            if node.cheers == true {
                let extra = plate(turningOn: node.joint)
                joint.addSublayer(extra)
                jumper = extra
                holder = extra
            }
            holders.append(holder)

            guard let rect = node.rect, rect.count == 4 else {
                pictures.append(nil)
                continue
            }
            let picture = CALayer()
            picture.frame = CGRect(x: rect[0] * canvas.width, y: rect[1] * canvas.height,
                                   width: rect[2] * canvas.width, height: rect[3] * canvas.height)
            picture.contentsGravity = .resize
            picture.minificationFilter = .trilinear
            if let place = node.uv ?? node.frames?.first {
                picture.contentsRect = Self.rect(place)
            }
            picture.actions = Self.noActions
            holder.addSublayer(picture)
            pictures.append(picture)
        }
        hold(at: rig.still)
    }

    /// A clear, full-canvas layer that turns on the given joint.
    private func plate(turningOn joint: [CGFloat]) -> CALayer {
        let plate = CALayer()
        plate.bounds = CGRect(origin: .zero, size: canvas)
        plate.anchorPoint = CGPoint(x: joint[0], y: joint[1])
        plate.position = CGPoint(x: joint[0] * canvas.width, y: joint[1] * canvas.height)
        plate.actions = Self.noActions
        return plate
    }

    private static let noActions: [String: CAAction] = [
        "transform": NSNull(), "opacity": NSNull(), "contents": NSNull(),
        "contentsRect": NSNull(), "position": NSNull(), "bounds": NSNull(),
    ]

    private static func rect(_ r: [CGFloat]) -> CGRect {
        CGRect(x: r[0], y: r[1], width: r[2], height: r[3])
    }

    /// Decoded sheets, kept so a card that scrolls back on shows at once.
    private static let sheets: NSCache<NSString, CGImage> = {
        let cache = NSCache<NSString, CGImage>()
        cache.totalCostLimit = 96 * 1024 * 1024
        return cache
    }()

    /// Sheets are decoded off the main thread, then faded in.
    private func load(_ sheet: String) {
        let names: Set<String> = Set(rig.nodes.compactMap(\.image)).union([sheet])
        var cached: [String: CGImage] = [:]
        for name in names {
            cached[name] = Self.sheets.object(forKey: name as NSString)
        }
        if cached.count == names.count {
            show(cached, sheet: sheet)
            return
        }
        stage.opacity = 0
        Task { [weak self, cached] in
            var ready = cached
            for name in names where ready[name] == nil {
                guard let image = UIImage(named: name) else { continue }
                guard let drawn = (await image.byPreparingForDisplay() ?? image).cgImage else { continue }
                Self.sheets.setObject(drawn, forKey: name as NSString, cost: drawn.bytesPerRow * drawn.height)
                ready[name] = drawn
            }
            guard let self else { return }
            self.show(ready, sheet: sheet)
            CATransaction.begin()
            CATransaction.setAnimationDuration(0.25)
            self.stage.opacity = 1
            CATransaction.commit()
        }
    }

    private func show(_ ready: [String: CGImage], sheet: String) {
        for (node, picture) in zip(rig.nodes, pictures) {
            picture?.contents = ready[node.image ?? sheet]
        }
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        guard bounds.width > 0, bounds.height > 0 else { return }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        let scale = min(bounds.width / canvas.width, bounds.height / canvas.height)
        stage.setAffineTransform(CGAffineTransform(scaleX: scale, y: scale))
        stage.position = CGPoint(x: bounds.midX, y: bounds.midY)
        CATransaction.commit()
    }

    // MARK: Moving

    private var shouldPlay: Bool {
        window != nil && moves && !RumpusMotion.reduce && !ProcessInfo.processInfo.isLowPowerModeEnabled
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        refresh()
    }

    @objc nonisolated private func conditionsChanged() {
        // The power notification can arrive on any thread.
        DispatchQueue.main.async { [weak self] in self?.refresh() }
    }

    private func refresh() {
        let play = shouldPlay
        guard play != isPlaying else { return }
        isPlaying = play
        play ? start() : stop()
    }

    private func transform(_ t: RumpoRig.Node.Tracks, at i: Int) -> CATransform3D {
        func pick(_ values: [CGFloat]?, _ rest: CGFloat) -> CGFloat {
            guard let values, !values.isEmpty else { return rest }
            return values[min(i, values.count - 1)]
        }
        let scale = CATransform3DMakeScale(pick(t.sx, 1), pick(t.sy, 1), 1)
        let turn = CATransform3DMakeRotation(pick(t.r, 0) * .pi / 180, 0, 0, 1)
        let shift = CATransform3DMakeTranslation(pick(t.x, 0) * canvas.width, pick(t.y, 0) * canvas.width, 0)
        return CATransform3DConcat(CATransform3DConcat(scale, turn), shift)
    }

    private func hold(at i: Int) {
        for (index, node) in rig.nodes.enumerated() {
            joints[index].transform = transform(node.tracks, at: i)
            if let a = node.tracks.a, !a.isEmpty {
                joints[index].opacity = Float(a[min(i, a.count - 1)])
            }
            if let f = node.tracks.f, let frames = node.frames, !f.isEmpty {
                pictures[index]?.contentsRect = Self.rect(frames[f[min(i, f.count - 1)]])
            }
        }
    }

    private func start() {
        for (index, node) in rig.nodes.enumerated() {
            let t = node.tracks
            let count = [t.r, t.sx, t.sy, t.x, t.y].compactMap { $0?.count }.max() ?? 0
            if count > 1 {
                joints[index].add(loop("transform", (0..<count).map { NSValue(caTransform3D: transform(t, at: $0)) }),
                                  forKey: "move")
            }
            if let a = t.a, a.count > 1 {
                joints[index].add(loop("opacity", a.map { NSNumber(value: Double($0)) }), forKey: "fade")
            }
            if let f = t.f, let frames = node.frames, f.count > 1 {
                let strip = loop("contentsRect", f.map { NSValue(cgRect: Self.rect(frames[$0])) })
                strip.calculationMode = .discrete
                pictures[index]?.add(strip, forKey: "strip")
            }
        }
    }

    private func loop(_ keyPath: String, _ values: [Any]) -> CAKeyframeAnimation {
        let animation = CAKeyframeAnimation(keyPath: keyPath)
        animation.values = values
        animation.duration = rig.loop
        animation.repeatCount = .infinity
        // Sets off from the pose he was holding, so starting never jumps.
        animation.timeOffset = Double(rig.still) / 30
        // Stays put while the app is in the background, so he carries on after.
        animation.isRemovedOnCompletion = false
        animation.preferredFrameRateRange = CAFrameRateRange(minimum: 30, maximum: 60, preferred: 60)
        return animation
    }

    private func stop() {
        joints.forEach { $0.removeAllAnimations() }
        pictures.forEach { $0?.removeAllAnimations() }
    }

    /// Two jumps and a wiggle, on top of whatever he is doing.
    private func cheer() {
        guard let jumper, shouldPlay else { return }
        let up = CAKeyframeAnimation(keyPath: "transform.translation.y")
        up.values = [0, 14, -120, 0, 8, -52, 0].map { $0 * canvas.width / 1000 }
        up.keyTimes = [0, 0.12, 0.34, 0.56, 0.64, 0.82, 1]
        let stretch = CAKeyframeAnimation(keyPath: "transform.scale.y")
        stretch.values = [1, 0.88, 1.07, 0.90, 0.95, 1.03, 1]
        stretch.keyTimes = up.keyTimes
        let wiggle = CAKeyframeAnimation(keyPath: "transform.rotation.z")
        wiggle.values = [0, 0, -0.09, 0, 0, 0.07, 0]
        wiggle.keyTimes = up.keyTimes
        for part in [up, stretch, wiggle] {
            part.timingFunctions = Array(repeating: CAMediaTimingFunction(name: .easeInEaseOut), count: 6)
        }
        let group = CAAnimationGroup()
        group.animations = [up, stretch, wiggle]
        group.duration = 0.95
        jumper.add(group, forKey: "cheer")
    }
}
