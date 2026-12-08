// Return geometry only for our JMeter JVM's own main window.
import Foundation
import CoreGraphics
let target = Int(CommandLine.arguments[1])!
let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as! [[String: Any]]
let candidates = windows.filter {
    ($0[kCGWindowOwnerPID as String] as? Int) == target &&
    ($0[kCGWindowLayer as String] as? Int) == 0
}
for window in candidates {
    guard let bounds = window[kCGWindowBounds as String] as? [String: NSNumber],
          let ident = window[kCGWindowNumber as String] as? Int,
          let x = bounds["X"], let y = bounds["Y"], let width = bounds["Width"], let height = bounds["Height"],
          width.intValue > 1000, height.intValue > 600 else { continue }
    print("\(ident) \(x.intValue) \(y.intValue) \(width.intValue) \(height.intValue)")
    exit(0)
}
exit(1)
