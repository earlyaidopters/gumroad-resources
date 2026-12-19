#pragma once
#import <Cocoa/Cocoa.h>

// An entire display can have an OS backing surface even where no banner or
// recording controls exist. Matching the owner never authorizes a click. It
// requires independent confirmation of the recipient by Accessibility AND AppKit.
static bool requiresSystemHitTest(int layer, CGRect window, CGRect display,
                                  NSString *bundle, NSString *path) {
    if (CGRectIsEmpty(display) || !CGRectEqualToRect(display, window))
        return false;
    switch (layer) {
        case 21:
            return [bundle isEqual:@"com.apple.notificationcenterui"] &&
                   [path isEqual:@"/System/Library/CoreServices/NotificationCenter.app"];
        case 24:
            return [bundle isEqual:@"com.apple.screencaptureui"] &&
                   [path isEqual:@"/System/Library/CoreServices/screencaptureui.app"];
        default:
            return false;
    }
}
