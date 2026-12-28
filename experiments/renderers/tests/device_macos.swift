// The hands and eyes of device_macos.py: one JSON request a line, one JSON answer a line. It reads
// an app through the Accessibility API, as VoiceOver does, and posts real keys and clicks. The
// terminal it runs in needs Accessibility under Privacy & Security in System Settings.
import AppKit
import ApplicationServices
import Darwin

func value(_ element: AXUIElement, _ attribute: String) -> AnyObject? {
    var found: CFTypeRef?
    return AXUIElementCopyAttributeValue(element, attribute as CFString, &found) == .success ? found : nil
}

func text(_ element: AXUIElement, _ attribute: String) -> String {
    (value(element, attribute) as? String) ?? ""
}

func pause(_ seconds: Double) { RunLoop.current.run(until: Date().addingTimeInterval(seconds)) }

func frame(_ element: AXUIElement) -> [Double] {
    var origin = CGPoint.zero, size = CGSize.zero
    if let found = value(element, kAXPositionAttribute) { AXValueGetValue(found as! AXValue, .cgPoint, &origin) }
    if let found = value(element, kAXSizeAttribute) { AXValueGetValue(found as! AXValue, .cgSize, &size) }
    return [origin.x, origin.y, origin.x + size.width, origin.y + size.height]
}

func node(_ element: AXUIElement, _ depth: Int, _ focused: AXUIElement?) -> [String: Any] {
    let role = text(element, kAXRoleAttribute)
    let found = value(element, kAXValueAttribute)
    return [
        "raw": role, "subrole": text(element, kAXSubroleAttribute), "depth": depth,
        "description": text(element, kAXDescriptionAttribute), "title": text(element, kAXTitleAttribute),
        "placeholder": text(element, kAXPlaceholderValueAttribute),
        "value": (found as? String) ?? "", "checked": (found as? NSNumber)?.boolValue ?? false,
        "focused": (focused.map { CFEqual($0, element) } ?? false)
            || ((value(element, kAXFocusedAttribute) as? NSNumber)?.boolValue ?? false),
        "enabled": (value(element, kAXEnabledAttribute) as? NSNumber)?.boolValue ?? false,
        "bounds": frame(element),
    ]
}

func walk(_ element: AXUIElement, _ depth: Int, _ focused: AXUIElement?, _ out: inout [[String: Any]]) {
    out.append(node(element, depth, focused))
    // A menu bar is the system's, and long.
    for child in (value(element, kAXChildrenAttribute) as? [AXUIElement]) ?? [] { walk(child, depth + 1, focused, &out) }
}

func press(_ key: Int, _ flags: CGEventFlags = []) {
    // The key of the modifier goes down too, because Flutter keeps track of it by its own events. The
    // lower bits say that it's the left one.
    let modifier: (key: CGKeyCode, bits: UInt64)? =
        flags.contains(.maskCommand) ? (55, 0x8) : flags.contains(.maskAlternate) ? (58, 0x20) : nil
    let held = CGEventFlags(rawValue: flags.rawValue | (modifier?.bits ?? 0))
    func post(_ key: CGKeyCode, _ down: Bool, _ flags: CGEventFlags) {
        let event = CGEvent(keyboardEventSource: nil, virtualKey: key, keyDown: down)
        event?.flags = flags
        event?.post(tap: .cghidEventTap)
        pause(0.02)
    }
    if let modifier { post(modifier.key, true, held) }
    post(CGKeyCode(key), true, held)
    post(CGKeyCode(key), false, held)
    if let modifier { post(modifier.key, false, []) }
    pause(0.1)
}

func click(_ point: CGPoint) {
    for type in [CGEventType.mouseMoved, .leftMouseDown, .leftMouseUp] {
        CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: point, mouseButton: .left)?.post(tap: .cghidEventTap)
        pause(0.03)
    }
    pause(0.1)
}

func launch(_ path: String) -> [String: Any] {
    let configuration = NSWorkspace.OpenConfiguration()
    configuration.createsNewApplicationInstance = true
    var answer: [String: Any]?
    NSWorkspace.shared.openApplication(at: URL(fileURLWithPath: path), configuration: configuration) { app, error in
        DispatchQueue.main.async {
            answer = error.map { ["error": "\($0)"] } ?? ["pid": app?.processIdentifier ?? 0]
        }
    }
    let end = Date().addingTimeInterval(30)
    while answer == nil, Date() < end { pause(0.01) }
    return answer ?? ["error": "the app didn't start in 30 s"]
}

func footprint(_ pid: pid_t) -> [String: Any] {
    var usage = rusage_info_v4()
    let result = withUnsafeMutablePointer(to: &usage) {
        $0.withMemoryRebound(to: rusage_info_t?.self, capacity: 1) { proc_pid_rusage(pid, RUSAGE_INFO_V4, $0) }
    }
    return result == 0 ? ["bytes": usage.ri_phys_footprint] : ["error": "proc_pid_rusage: \(errno)"]
}

func answer(_ request: [String: Any]) -> [String: Any] {
    let pid = pid_t(request["pid"] as? Int ?? 0)
    switch request["do"] as? String {
    case "launch":
        return launch(request["path"] as! String)
    case "listen":
        // What VoiceOver sets. Flutter has no accessibility tree before it hears that this changed.
        for state in [kCFBooleanFalse, kCFBooleanTrue] {
            AXUIElementSetAttributeValue(AXUIElementCreateApplication(pid), "AXEnhancedUserInterface" as CFString, state!)
        }
    case "front":
        NSRunningApplication(processIdentifier: pid)?.activate(options: [])
    case "tree":
        let root = AXUIElementCreateApplication(pid)
        let focused = value(root, kAXFocusedUIElementAttribute).map { $0 as! AXUIElement }
        var out: [[String: Any]] = []
        for window in (value(root, kAXWindowsAttribute) as? [AXUIElement]) ?? [] { walk(window, 0, focused, &out) }
        return ["nodes": out, "focus": focused.map { node($0, 0, nil) } ?? [:]]
    case "key":
        press(request["code"] as! Int, CGEventFlags(rawValue: UInt64(request["flags"] as? Int ?? 0)))
    case "type":
        for character in (request["text"] as! String).utf16 {
            for down in [true, false] {
                let event = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: down)
                event?.flags = []
                event?.keyboardSetUnicodeString(stringLength: 1, unicodeString: [character])
                event?.post(tap: .cghidEventTap)
            }
            pause(0.02)
        }
    case "click":
        click(CGPoint(x: request["x"] as! Double, y: request["y"] as! Double))
    case "copy":
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(request["text"] as! String, forType: .string)
    case "footprint":
        return footprint(pid)
    default:
        return ["error": "unknown request"]
    }
    return [:]
}

guard AXIsProcessTrusted() else {
    print("{\"error\": \"this terminal has no Accessibility permission\"}")
    exit(1)
}
print("{}")
fflush(stdout)
while let line = readLine() {
    let request = (try? JSONSerialization.jsonObject(with: Data(line.utf8))) as? [String: Any] ?? [:]
    let raw = try! JSONSerialization.data(withJSONObject: answer(request))
    print(String(decoding: raw, as: UTF8.self))
    fflush(stdout)
}
