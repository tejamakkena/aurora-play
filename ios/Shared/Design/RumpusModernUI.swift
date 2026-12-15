import SwiftUI
#if canImport(UIKit)
import UIKit
#endif
#if canImport(SceneKit)
import SceneKit
#endif

// MARK: - Reduce Motion

/// One place that knows whether the player asked for less motion.
/// Decorative loops (bobbing, pulsing, shimmering) check it; things that
/// carry meaning, like a countdown ring, keep moving.
enum RumpusMotion {
    static var reduce: Bool {
        #if canImport(UIKit)
        return UIAccessibility.isReduceMotionEnabled
        #else
        return false
        #endif
    }

    /// Phases for an endless two-step `phaseAnimator`: a single still phase
    /// when Reduce Motion is on, so the view rests instead of looping.
    static var loopPhases: [Bool] {
        reduce ? [false] : [false, true]
    }
}

extension Animation {
    /// `repeatForever`, except when Reduce Motion is on: then the animation
    /// runs once and the view settles at its end state.
    func repeatForeverUnlessReduced(autoreverses: Bool = true) -> Animation {
        RumpusMotion.reduce ? self : repeatForever(autoreverses: autoreverses)
    }
}

#if canImport(SceneKit)
extension SCNAction {
    /// `SCNAction.repeatForever`, except when Reduce Motion is on: then the
    /// 3D idle loop (breathing, bobbing, glancing) plays once and stops.
    static func repeatForeverUnlessReduced(_ action: SCNAction) -> SCNAction {
        RumpusMotion.reduce ? action : .repeatForever(action)
    }
}
#endif

// MARK: - Larger Text

/// Fixed point sizes that still follow the player's text size setting
/// (Settings > Display & Brightness > Text Size, and Larger Text).
enum RumpusType {
    /// Layouts were drawn for the default size; growth is capped so a
    /// screen stays usable at the largest accessibility sizes.
    static let maxGrowth: CGFloat = 1.5
    static let minShrink: CGFloat = 0.85

    static func scale(_ size: CGFloat) -> CGFloat {
        #if os(iOS)
        let scaled = UIFontMetrics(forTextStyle: .body).scaledValue(for: size)
        return min(max(scaled, size * minShrink), size * maxGrowth)
        #else
        return size // the TV is read from across the room at fixed sizes
        #endif
    }
}

extension Font {
    /// Same arguments as `Font.system(size:weight:design:)`, but the size
    /// follows the player's text size setting on iPhone.
    static func scaled(size: CGFloat, weight: Font.Weight? = nil, design: Font.Design? = nil) -> Font {
        .system(size: RumpusType.scale(size), weight: weight, design: design)
    }
}

// MARK: - Liquid Glass

@available(iOS 26.0, tvOS 26.0, *)
enum RumpusGlassStyle {
    static func make(tint: Color?) -> Glass {
        var glass = Glass.regular
        if let tint {
            glass = glass.tint(tint)
        }
        #if os(iOS)
        glass = glass.interactive()
        #endif
        return glass
    }
}

/// Liquid Glass on iOS and tvOS 26 and later; the app's own painted
/// surface (`fallback`) on earlier systems. Use it as a background:
///
///     .background { RumpusGlassBackground(shape: Capsule()) { Capsule().fill(...) } }
struct RumpusGlassBackground<S: Shape, Fallback: View>: View {
    let shape: S
    var tint: Color? = nil
    let fallback: Fallback

    init(shape: S, tint: Color? = nil, @ViewBuilder fallback: () -> Fallback) {
        self.shape = shape
        self.tint = tint
        self.fallback = fallback()
    }

    var body: some View {
        if #available(iOS 26.0, tvOS 26.0, *) {
            Color.clear
                .glassEffect(RumpusGlassStyle.make(tint: tint), in: shape)
        } else {
            fallback
        }
    }
}
