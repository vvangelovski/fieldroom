// What the local workflow asks macOS, as one line of JSON. It asks for no permission and changes nothing.
//
//     macos session          permissions, whether the screen is locked, and the keyboard layout
//     macos process <pid>    memory now and at its peak, in bytes, and processor time in nanoseconds
//     macos window <pid>     the number of the process's biggest window, for `screencapture -l`
import AppKit
import ApplicationServices
import Carbon
import Darwin

func say(_ answer: [String: Any]) -> Never {
    print(String(decoding: try! JSONSerialization.data(withJSONObject: answer), as: UTF8.self))
    exit(answer["error"] == nil ? 0 : 1)
}

let arguments = CommandLine.arguments
switch arguments.dropFirst().first {
case "session":
    let session = CGSessionCopyCurrentDictionary() as? [String: Any]
    let source = TISCopyCurrentKeyboardInputSource().takeRetainedValue()
    let layout = TISGetInputSourceProperty(source, kTISPropertyInputSourceID)
        .map { Unmanaged<CFString>.fromOpaque($0).takeUnretainedValue() as String } ?? ""
    say([
        "accessibility": AXIsProcessTrusted(), "screen_recording": CGPreflightScreenCaptureAccess(),
        "screen": session != nil && !((session?["CGSSessionScreenIsLocked"] as? Bool) ?? false), "keyboard": layout,
    ])
case "process":
    var usage = rusage_info_v4()
    let result = withUnsafeMutablePointer(to: &usage) {
        $0.withMemoryRebound(to: rusage_info_t?.self, capacity: 1) {
            proc_pid_rusage(pid_t(arguments[2])!, RUSAGE_INFO_V4, $0)
        }
    }
    guard result == 0 else { say(["error": "proc_pid_rusage: \(errno)"]) }
    var base = mach_timebase_info_data_t()
    mach_timebase_info(&base)
    let ticks = usage.ri_user_time + usage.ri_system_time
    say([
        "memory": usage.ri_phys_footprint, "peak": usage.ri_lifetime_max_phys_footprint,
        "cpu_ns": ticks * UInt64(base.numer) / UInt64(base.denom),
    ])
case "window":
    let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
        as? [[String: Any]] ?? []
    func area(_ window: [String: Any]) -> Double {
        let bounds = window[kCGWindowBounds as String] as? [String: Double] ?? [:]
        return (bounds["Width"] ?? 0) * (bounds["Height"] ?? 0)
    }
    let own = windows.filter { ($0[kCGWindowOwnerPID as String] as? Int) == Int(arguments[2]) }
    guard let biggest = own.max(by: { area($0) < area($1) }) else { say(["error": "no window"]) }
    say(["window": biggest[kCGWindowNumber as String] as? Int ?? 0])
default:
    say(["error": "session, process <pid> or window <pid>"])
}
