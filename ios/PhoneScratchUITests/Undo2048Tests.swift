import XCTest

/// Throwaway: drives 2048 in a Simulator to see what a swipe near Undo does.
final class Undo2048Tests: XCTestCase {
    private let app = XCUIApplication()
    private var old: Bool { ProcessInfo.processInfo.environment["LAYOUT"] == "old" }
    private func say(_ s: String) {
        FileHandle.standardError.write("PROBE \(old ? "old" : "new") | \(s)\n".data(using: .utf8)!)
    }

    private func at(_ x: CGFloat, _ y: CGFloat) -> XCUICoordinate {
        app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: x, dy: y))
    }
    private func drag(_ x: CGFloat, _ y: CGFloat, _ dx: CGFloat, _ dy: CGFloat) {
        at(x, y).press(forDuration: 0.02, thenDragTo: at(x + dx, y + dy), withVelocity: .fast, thenHoldForDuration: 0)
        usleep(450_000)
    }
    private var undo: XCUIElement {
        app.buttons.matching(NSPredicate(format: "label IN {'Undo last move','Undo used','Undo'}")).firstMatch
    }
    private var hint: XCUIElement {
        app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Swipe '")).firstMatch
    }
    /// One snapshot of the whole screen; asking element by element times out.
    private func tiles() -> String {
        guard let root = try? app.snapshot() else { return "?" }
        var found: [String] = []
        func walk(_ e: XCUIElementSnapshot) {
            if e.elementType == .staticText, Int(e.label) != nil, e.frame.minY > 150 {
                found.append("\(e.label)@\(Int(e.frame.midX)),\(Int(e.frame.midY))")
            }
            e.children.forEach(walk)
        }
        walk(root)
        return found.sorted().joined(separator: " ")
    }
    private func state() -> String { "'\(undo.label)' enabled=\(undo.isEnabled)" }

    /// The home screen never stops moving, so do not wait for it to go still.
    override class func setUp() {
        super.setUp()
        guard let c: AnyClass = NSClassFromString("XCUIApplicationProcess") else { return }
        for name in ["waitForQuiescenceIncludingAnimationsIdle:", "waitForQuiescenceIncludingAnimationsIdle:isPreEvent:"] {
            guard let m = class_getInstanceMethod(c, NSSelectorFromString(name)) else { continue }
            let nothing: @convention(block) (AnyObject) -> Void = { _ in }
            method_setImplementation(m, imp_implementationWithBlock(nothing))
            print("PROBE not waiting: \(name)")
        }
    }

    func testUndo() throws {
        let began = Date()
        app.launch()
        sleep(8)
        let tile = app.buttons.matching(NSPredicate(format: "label BEGINSWITH '2048,'")).firstMatch
        for _ in 0..<14 where !(tile.exists && tile.isHittable && tile.frame.maxY < app.frame.height - 40) {
            app.swipeUp(velocity: .slow); usleep(500_000)
        }
        XCTAssertTrue(tile.exists, "no 2048 tile")
        tile.tap()
        XCTAssertTrue(undo.waitForExistence(timeout: 10), "no Undo button")
        sleep(2)
        let screen = app.frame
        say("screen \(screen.size) undo \(undo.frame) close \(app.buttons["Back to the arcade"].frame) hint \(hint.frame)")
        for name in ["SCORE", "BEST"] { say("\(name) \(app.staticTexts[name].frame)") }
        say("start \(state())")

        // A swipe on the board, until one moves the tiles.
        let boardMid = CGPoint(x: screen.midX, y: hint.frame.minY - (old ? 80 : 18) - (screen.width - 36) / 2)
        func moveOnBoard() {
            for d in [(120, 0), (0, 120), (-120, 0), (0, -120)] {
                let before = tiles()
                drag(boardMid.x - CGFloat(d.0) / 2, boardMid.y - CGFloat(d.1) / 2, CGFloat(d.0), CGFloat(d.1))
                if tiles() != before { return }
            }
        }
        moveOnBoard()
        say("after board swipe \(state())")
        XCTAssertTrue(undo.isEnabled, "a board swipe did not move the tiles")

        // Swipes that begin just under the board, where the old bar was.
        let y = hint.frame.maxY + 14
        if !old {
            var moved = 0
            for d in [(90, 0), (0, -90), (-90, 0), (0, 60)] {
                let before = tiles()
                drag(screen.midX, y, CGFloat(d.0), CGFloat(d.1))
                if tiles() != before { moved += 1 }
            }
            say("swipes begun under the board that moved tiles: \(moved) of 4, \(state())")
            XCTAssertGreaterThan(moved, 0)
            XCTAssertEqual(undo.label, "Undo last move")
        }

        // Short flicks and swipes that begin on Undo itself.
        let u = undo.frame
        for d in [(12, 0), (20, 0), (0, 20), (-40, 0), (0, 110), (-120, 40), (0, -30)] {
            let before = tiles()
            drag(u.midX, u.midY, CGFloat(d.0), CGFloat(d.1))
            say("begun on Undo, moved \(d): \(state()) tilesChanged=\(tiles() != before)")
            if undo.label == "Undo used" { break }
        }
        // A swipe up from the board that ends on Undo.
        if undo.label != "Undo used" {
            at(u.midX, boardMid.y).press(forDuration: 0.02, thenDragTo: at(u.midX, u.midY), withVelocity: .fast, thenHoldForDuration: 0)
            usleep(450_000)
            say("ended on Undo: \(state())")
        }
        if !old {
            XCTAssertEqual(undo.label, "Undo last move", "a swipe pressed Undo")
            XCTAssertTrue(undo.isEnabled)
            let before = tiles()
            undo.tap()
            sleep(1)
            say("clean tap: \(state()) tilesChanged=\(tiles() != before)")
            XCTAssertEqual(undo.label, "Undo used")
        }

        // Play to a full board; the banner's buttons must still work.
        if !old {
            let end = app.buttons["See score"]
            var n = 0
            while n < 600 && Date().timeIntervalSince(began) < 420 && !(n % 8 == 0 && end.exists) {
                let d = [(110, 0), (0, 110), (-110, 0), (0, -110)][n % 4]
                at(boardMid.x, y).press(forDuration: 0.01, thenDragTo: at(boardMid.x + CGFloat(d.0), y + CGFloat(min(d.1, 60))), withVelocity: .fast, thenHoldForDuration: 0)
                n += 1
            }
            say("board full after \(n) swipes: \(end.exists)")
            if end.exists {
                sleep(1)
                drag(end.frame.midX, end.frame.midY, 60, 0)
                say("swiped across See score, banner still up: \(end.exists)")
                XCTAssertTrue(end.exists)
                end.tap()
                say("tapped See score, result shown: \(app.buttons["Play again"].waitForExistence(timeout: 5))")
                XCTAssertTrue(app.buttons["Play again"].exists)
            }
        }
    }
}
