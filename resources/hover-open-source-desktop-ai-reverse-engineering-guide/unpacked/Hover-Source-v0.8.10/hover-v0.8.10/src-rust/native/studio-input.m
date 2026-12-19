// Optional direct input for an audio interface. No recording or playback.
// The producer only copies channel one into bounded memory. It must never
// block the audio thread on webview scheduling or an IPC read.
#import <AVFoundation/AVFoundation.h>
#import <os/lock.h>
#import <stdint.h>

enum { HVCapacity = 16384 };
@interface HVChannel : NSObject {
@public
    os_unfair_lock gate;
    int16_t pcm[HVCapacity];
    unsigned count;
    double rate;
}
@end
@implementation HVChannel
@end

@interface HVInput : NSObject
@property(nonatomic, strong) AVAudioEngine *engine;
@property(nonatomic, strong) HVChannel *channel;
@end
@implementation HVInput
- (void)dealloc {
    [_engine.inputNode removeTapOnBus:0];
    [_engine stop];
}
@end

// Called from a worker after an explicit click to start the direct mic.
// Resolve the first system prompt before any metered voice connection.
// A late decision can never open a recording engine on its own.
bool hv_direct_permission(void) {
    @autoreleasepool {
        AVAuthorizationStatus initial = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio];
        if (initial != AVAuthorizationStatusNotDetermined)
            return initial == AVAuthorizationStatusAuthorized;
        if (NSThread.isMainThread) return false;
        dispatch_semaphore_t answered = dispatch_semaphore_create(0);
        [AVCaptureDevice requestAccessForMediaType:AVMediaTypeAudio completionHandler:^(BOOL granted) {
            (void)granted;
            dispatch_semaphore_signal(answered);
        }];
        if (dispatch_semaphore_wait(answered, dispatch_time(DISPATCH_TIME_NOW, 60 * NSEC_PER_SEC)))
            return false;
        return [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio] ==
            AVAuthorizationStatusAuthorized;
    }
}

void *hv_direct_start(uint32_t *rate) {
    @autoreleasepool {
        if ([AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio] !=
            AVAuthorizationStatusAuthorized) return NULL;
        @try {
            AVAudioEngine *engine = [AVAudioEngine new];
            AVAudioInputNode *input = engine.inputNode;
            AVAudioFormat *format = [input outputFormatForBus:0];
            if (format.channelCount == 0 || format.interleaved ||
                format.commonFormat != AVAudioPCMFormatFloat32 ||
                format.sampleRate < 16000 || format.sampleRate > 96000) return NULL;
            HVChannel *channel = [HVChannel new];
            channel->gate = OS_UNFAIR_LOCK_INIT;
            channel->rate = format.sampleRate;
            [input installTapOnBus:0 bufferSize:512 format:format
                         block:^(AVAudioPCMBuffer *buf, AVAudioTime *time) {
                (void)time;
                if (!buf.frameLength || !buf.floatChannelData ||
                    buf.format.sampleRate != channel->rate || buf.format.interleaved ||
                    !os_unfair_lock_trylock(&channel->gate)) return;
                unsigned n = MIN(buf.frameLength, HVCapacity);
                if (channel->count + n > HVCapacity) channel->count = 0;
                const float *src = buf.floatChannelData[0];
                int16_t *dest = channel->pcm + channel->count;
                for (unsigned i = 0; i < n; ++i)
                    dest[i] = (int16_t)(fminf(1, fmaxf(-1, src[i])) * 32767);
                channel->count += n;
                os_unfair_lock_unlock(&channel->gate);
            }];
            HVInput *session = [HVInput new];
            session.channel = channel;
            session.engine = engine;
            if (![engine startAndReturnError:NULL]) return NULL;
            *rate = (uint32_t)format.sampleRate;
            return (__bridge_retained void *)session;
        } @catch (NSException *exception) {
            return NULL;
        }
    }
}

int hv_direct_read(void *session, int16_t *out, unsigned capacity) {
    @autoreleasepool {
        HVInput *source = (__bridge HVInput *)session;
        if (!source.engine.running) return -1;
        HVChannel *channel = source.channel;
        os_unfair_lock_lock(&channel->gate);
        unsigned n = MIN(channel->count, capacity);
        memcpy(out, channel->pcm + channel->count - n, n * sizeof(int16_t));
        memset(channel->pcm, 0, channel->count * sizeof(int16_t));
        channel->count = 0;
        os_unfair_lock_unlock(&channel->gate);
        return (int)n;
    }
}
void hv_direct_end(void *session) {
    @autoreleasepool {
        HVInput *source = (__bridge_transfer HVInput *)session;
        (void)source;
    }
}
