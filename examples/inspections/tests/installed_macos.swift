// Milestone 0's exit test for the installed app on macOS: it uses the app as a person with a
// keyboard and a screen reader would, kills it, and looks at what's left.
//
//     nsh package examples/inspections --target macos
//     cp -R "<the .app>" /Applications/
//     swift tests/installed_macos.swift "/Applications/Fieldroom Inspections.app" [folder]
//
// It reads the app through the Accessibility API, what VoiceOver uses, and only presses keys. The
// terminal it runs in needs Accessibility under Privacy & Security in System Settings. It stops
// if the app has data already, instead of erasing it. Pictures go to the folder, if there is one.
import AppKit
import ApplicationServices

let appID = "org.fieldroom.inspections"
let typed = "Replace belt"

func fail(_ reason: String) -> Never {
    print("failed: \(reason)")
    exit(1)
}

func value(_ element: AXUIElement, _ attribute: String) -> AnyObject? {
    var found: CFTypeRef?
    return AXUIElementCopyAttributeValue(element, attribute as CFString, &found) == .success ? found : nil
}

func text(_ element: AXUIElement, _ attribute: String) -> String {
    (value(element, attribute) as? String) ?? ""
}

/// What the element calls itself: a control by its description, a text by its value.
func name(_ element: AXUIElement) -> String {
    for attribute in [kAXDescriptionAttribute, kAXTitleAttribute] where !text(element, attribute).isEmpty {
        return text(element, attribute)
    }
    return [kAXStaticTextRole, "AXHeading"].contains(text(element, kAXRoleAttribute))
        ? text(element, kAXValueAttribute) : ""
}

func everything(_ element: AXUIElement) -> [AXUIElement] {
    let children = (value(element, kAXChildrenAttribute) as? [AXUIElement]) ?? []
    return [element] + children.flatMap(everything)
}

@discardableResult
func until<T>(_ what: @autoclosure () -> String, _ look: () -> T?) -> T {
    let end = Date().addingTimeInterval(30)
    while Date() < end {
        if let found = look() { return found }
        RunLoop.current.run(until: Date().addingTimeInterval(0.05))
    }
    fail("waited for \(what())")
}

final class App {
    let pid: pid_t
    let root: AXUIElement

    init(_ path: String) {
        let configuration = NSWorkspace.OpenConfiguration()
        configuration.createsNewApplicationInstance = true
        var started: NSRunningApplication?
        NSWorkspace.shared.openApplication(at: URL(fileURLWithPath: path), configuration: configuration) { app, error in
            DispatchQueue.main.async {
                if let error { fail("the app didn't start: \(error)") }
                started = app
            }
        }
        pid = until("the app to start") { started?.processIdentifier }
        root = AXUIElementCreateApplication(pid)
    }

    func all() -> [AXUIElement] {
        ((value(root, kAXWindowsAttribute) as? [AXUIElement]) ?? []).flatMap(everything)
    }

    @discardableResult
    func named(_ wanted: String) -> AXUIElement {
        until("\"\(wanted)\". On the screen: \(all().map(name).filter { !$0.isEmpty })") {
            self.all().first { name($0) == wanted }
        }
    }

    func notes() -> AXUIElement? {
        all().first { [kAXTextAreaRole, kAXTextFieldRole].contains(text($0, kAXRoleAttribute)) }
    }

    func checked(_ wanted: String) -> Bool {
        (value(named(wanted), kAXValueAttribute) as? NSNumber)?.boolValue ?? false
    }

    func focused() -> String {
        guard let element = value(root, kAXFocusedUIElementAttribute) else { return "" }
        return name(element as! AXUIElement)
    }

    func press(_ key: CGKeyCode) {
        for down in [true, false] {
            CGEvent(keyboardEventSource: nil, virtualKey: key, keyDown: down)?.post(tap: .cghidEventTap)
        }
        RunLoop.current.run(until: Date().addingTimeInterval(0.15))
    }

    func type(_ string: String) {
        for character in string.utf16 {
            for down in [true, false] {
                let event = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: down)
                event?.keyboardSetUnicodeString(stringLength: 1, unicodeString: [character])
                event?.post(tap: .cghidEventTap)
            }
            RunLoop.current.run(until: Date().addingTimeInterval(0.03))
        }
    }

    /// Only the keyboard gets there.
    func tab(to wanted: String) {
        var cameBy: [String] = []
        for _ in 0..<12 {
            if focused() == wanted { return }
            cameBy.append(focused())
            press(48)
        }
        fail("Tab never got to \"\(wanted)\", only to \(cameBy)")
    }

    /// SIGKILL: no handler of the app runs.
    func end() {
        Darwin.kill(pid, SIGKILL)
        until("the process to go") { Darwin.kill(pid, 0) == 0 ? nil : true }
    }
}

let space: CGKeyCode = 49
let down: CGKeyCode = 125
let arguments = CommandLine.arguments
guard arguments.count > 1 else { fail("give the path of the .app") }
guard AXIsProcessTrusted() else { fail("this terminal has no Accessibility permission") }
let data = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
    .appendingPathComponent(appID)
if FileManager.default.fileExists(atPath: data.path) { fail("\(data.path) exists: move it away first") }

func picture(_ title: String) {
    guard arguments.count > 2 else { return }
    try? FileManager.default.createDirectory(atPath: arguments[2], withIntermediateDirectories: true)
    let capture = Process()
    capture.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
    capture.arguments = ["-x", "\(arguments[2])/\(title).png"]
    try? capture.run()
    capture.waitUntilExit()
}

var app = App(arguments[1])
app.named("Not started")
app.named("Conveyor 4, east hall")
for element in app.all() where !name(element).isEmpty {
    print("  \(text(element, kAXRoleAttribute)) \(text(element, kAXSubroleAttribute)): \(name(element))")
}
picture("1-first-start")
// A group of choices is one stop. The arrows go through it, and choose.
app.tab(to: "Pass")
app.press(down)
until("the next choice") { app.checked("Needs repair") ? true : nil }
app.named("Saved on device")
app.tab(to: "Notes")
app.type(typed)
until("the notes") { app.notes().flatMap { text($0, kAXValueAttribute) == typed ? true : nil } }
app.named("Saved on device")
picture("2-saved")
app.end()
let first = app.pid
print("ok: filled in with the keyboard only, then killed process \(first)")

app = App(arguments[1])
app.named("Saved on device")
guard app.pid != first else { fail("the same process") }
until("the notes") { app.notes().flatMap { text($0, kAXValueAttribute) == typed ? true : nil } }
guard app.checked("Needs repair"), !app.checked("Pass") else { fail("the wrong result is chosen") }
picture("3-after-kill")
print("ok: process \(app.pid) shows the same draft")

for (button, observers) in [("Close inspection", 0), ("Open inspection", 1), ("Close inspection", 0)] {
    app.tab(to: button)
    app.press(space)
    app.tab(to: "Check observers")
    app.press(space)
    app.named("Process \(app.pid), observers: \(observers)")
}
print("ok: a closed inspection leaves no observer")
app.end()
