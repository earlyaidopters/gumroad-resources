// Compile the native listener in isolation. Test ports cannot receive system
// input. This executable never requests a grant or dispatches an event.
#import <ApplicationServices/ApplicationServices.h>
#include <assert.h>
#include <unistd.h>

static bool accessibilityGranted, inputGranted, tapEnabled, failCreate, failRestore;
static int created, pauses;
static CGEventTapCallBack observer;

static void unusedMessage(CFMachPortRef port, void *message, CFIndex size, void *info) {
    (void)port; (void)message; (void)size; (void)info;
    assert(false);
}

static CFMachPortRef localPort(CGEventTapLocation location, CGEventTapPlacement place,
                               CGEventTapOptions options, CGEventMask mask,
                               CGEventTapCallBack callback, void *info) {
    assert(location == kCGSessionEventTap && place == kCGHeadInsertEventTap);
    assert(options == kCGEventTapOptionListenOnly && (mask & CGEventMaskBit(kCGEventKeyDown)));
    assert(!info);
    created++;
    observer = callback;
    if (failCreate) return NULL;
    return CFMachPortCreate(NULL, unusedMessage, NULL, NULL);
}

#define AXIsProcessTrusted() accessibilityGranted
#define CGPreflightListenEventAccess() inputGranted
#define CGPreflightScreenCaptureAccess() false
#define CGEventTapCreate localPort
#define CGEventTapEnable(port, enabled) (tapEnabled = (enabled) && !failRestore)
#define CGEventTapIsEnabled(port) (tapEnabled && CFMachPortIsValid(port))
#include "../src-rust/native/desktop.m"

static void pauseTask(bool escape) {
    assert(!escape && !rd_listening() && !rd_drive_ready());
    pauses++;
}

static void attachAndLose(bool disable, bool fail) {
    int before = pauses;
    tapEnabled = failRestore = false;
    CFRunLoopPerformBlock(CFRunLoopGetCurrent(), kCFRunLoopDefaultMode, ^{
        assert(rd_listening() && observer);
        assert(rd_drive_ready() == accessibilityGranted);
        assert((rd_permissions() & 4) != 0);
        if (disable) {
            failRestore = fail;
            tapEnabled = false;
            CGEventRef notice = CGEventCreate(NULL);
            assert(notice);
            observer((CGEventTapProxy)eventTap, kCGEventTapDisabledByTimeout, notice, NULL);
            CFRelease(notice);
            assert(rd_listening() == !fail && pauses == before + 1);
        }
        // Simulate an invalidation with no final timeout notification.
        CFMachPortInvalidate(eventTap);
    });
    rd_listen(pauseTask);
    assert(!rd_listening() && !rd_drive_ready() && eventTap == NULL);
    assert(pauses == before + 1 + (disable && !fail));
}

int main(void) {
    @autoreleasepool {
        alarm(8);
        rd_listen(pauseTask);
        assert(!created && !rd_drive_ready() && !(rd_permissions() & 22));
        inputGranted = failCreate = true;
        rd_listen(pauseTask);
        assert(created == 1 && !rd_drive_ready() && (rd_permissions() & 22) == 16);
        failCreate = false;
        attachAndLose(false, false);
        accessibilityGranted = true;
        attachAndLose(true, true);
        attachAndLose(true, false);
        attachAndLose(false, false);
        assert(created == 5 && pauses == 5);
        puts("Simulated listener checks passed for denial, pause, invalidation and reconnect.");
    }
    return 0;
}
