// clang with ARC. Substitute the authorization API at compile time.
// This test cannot request permission or open a physical audio device.
#import <AVFoundation/AVFoundation.h>
#include <assert.h>

static AVAuthorizationStatus state;
static bool decision;
static int requests;
@interface TestAuthorization : NSObject
@end
@implementation TestAuthorization
+ (AVAuthorizationStatus)authorizationStatusForMediaType:(AVMediaType)type {
    assert([type isEqual:AVMediaTypeAudio]);
    return state;
}
+ (void)requestAccessForMediaType:(AVMediaType)type completionHandler:(void (^)(BOOL))reply {
    assert([type isEqual:AVMediaTypeAudio]);
    ++requests;
    state = decision ? AVAuthorizationStatusAuthorized : AVAuthorizationStatusDenied;
    reply(decision);
}
@end

#define AVCaptureDevice TestAuthorization
#include "../src-rust/native/studio-input.m"
#undef AVCaptureDevice

int main(void) {
    @autoreleasepool {
        state = AVAuthorizationStatusNotDetermined;
        assert(!hv_direct_permission()); // never block the UI thread
        assert(requests == 0);
        dispatch_semaphore_t done = dispatch_semaphore_create(0);
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            state = AVAuthorizationStatusRestricted;
            assert(!hv_direct_permission());
            state = AVAuthorizationStatusDenied;
            assert(!hv_direct_permission());
            state = AVAuthorizationStatusAuthorized;
            assert(hv_direct_permission());
            assert(requests == 0);
            for (int i = 0; i <= 1; i++) {
                state = AVAuthorizationStatusNotDetermined;
                decision = i;
                assert(hv_direct_permission() == decision);
                assert(hv_direct_permission() == decision);
                assert(requests == i + 1);
            }
            dispatch_semaphore_signal(done);
        });
        assert(!dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 2 * NSEC_PER_SEC)));
        puts("Microphone authorization checks passed using a simulated device.");
    }
    return 0;
}
