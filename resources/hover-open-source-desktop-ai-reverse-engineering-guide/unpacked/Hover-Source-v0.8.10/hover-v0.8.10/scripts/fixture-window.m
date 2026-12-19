// A tiny macOS window with four buttons, for checking real desktop control
// against something that is safe to click. Each click is printed as one JSON
// line and removes the button, so a controller can verify its own effect.
//
// Also supports `--overlay=passthrough x y w h` and `--overlay=opaque x y w h`
// to spawn a separate-process window at layer > 25 (above the status bar level)
// over the fixture, matching a screen recorder's capture frame or an opaque
// floating window.
//
//   clang -fobjc-arc -framework Cocoa scripts/fixture-window.m -o /tmp/hover-fixture
//   /tmp/hover-fixture
#import <Cocoa/Cocoa.h>

@interface Board : NSObject <NSApplicationDelegate>
@property(strong) NSWindow *window;
@property(copy) NSString *overlayMode;
@property(assign) NSRect overlayRect;
@end

@implementation Board
- (void)press:(NSButton *)sender {
    printf("{\"clicked\":\"%s\"}\n", sender.title.UTF8String);
    fflush(stdout);
    [sender removeFromSuperview];
}
- (void)applicationDidFinishLaunching:(NSNotification *)note {
    if (self.overlayMode.length > 0) {
        BOOL passthrough = [self.overlayMode isEqualToString:@"passthrough"];
        self.window = [[NSWindow alloc] initWithContentRect:self.overlayRect
                                                  styleMask:NSWindowStyleMaskBorderless
                                                    backing:NSBackingStoreBuffered
                                                      defer:NO];
        self.window.level = NSStatusWindowLevel + 1;
        self.window.opaque = !passthrough;
        self.window.hasShadow = NO;
        self.window.ignoresMouseEvents = passthrough;
        self.window.backgroundColor = passthrough
            ? [NSColor colorWithCalibratedRed:0.15 green:0.55 blue:0.95 alpha:0.22]
            : [NSColor colorWithCalibratedRed:0.18 green:0.20 blue:0.26 alpha:0.95];
        self.window.collectionBehavior =
            NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorStationary;
        [self.window orderFrontRegardless];
        printf("{\"overlay_ready\":\"%s\"}\n", self.overlayMode.UTF8String);
        fflush(stdout);
        return;
    }

    self.window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 730, 220)
                                              styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
                                                backing:NSBackingStoreBuffered
                                                  defer:NO];
    self.window.title = @"Hover Fixture";
    NSArray<NSString *> *titles = @[ @"Refresh", @"Export", @"Archive", @"Preview" ];
    for (NSUInteger i = 0; i < titles.count; i++) {
        NSButton *button = [NSButton buttonWithTitle:titles[i] target:self action:@selector(press:)];
        button.frame = NSMakeRect(40 + i * 170, 90, 140, 36);
        [self.window.contentView addSubview:button];
    }
    [self.window center];
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
    NSRect f = self.window.frame;
    printf("{\"ready\":true,\"frame\":[%.1f,%.1f,%.1f,%.1f]}\n",
           f.origin.x, f.origin.y, f.size.width, f.size.height);
    fflush(stdout);
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)app {
    return YES;
}
@end

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSApplication *app = NSApplication.sharedApplication;
        Board *board = [Board new];
        if (argc >= 6 && (strcmp(argv[1], "--overlay=passthrough") == 0 ||
                          strcmp(argv[1], "--overlay=opaque") == 0)) {
            app.activationPolicy = NSApplicationActivationPolicyAccessory;
            board.overlayMode = strcmp(argv[1], "--overlay=passthrough") == 0 ? @"passthrough" : @"opaque";
            board.overlayRect = NSMakeRect(atof(argv[2]), atof(argv[3]), atof(argv[4]), atof(argv[5]));
        } else {
            app.activationPolicy = NSApplicationActivationPolicyRegular;
        }
        app.delegate = board;
        [app run];
    }
    return 0;
}
