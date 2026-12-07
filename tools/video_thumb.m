#import <AVFoundation/AVFoundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <CoreMedia/CoreMedia.h>
#import <Foundation/Foundation.h>
#import <ImageIO/ImageIO.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>

// Usage: video_thumb <input_video> <output_jpg> [seconds=1.0] [max_size=480]
int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc < 3) {
            fprintf(stderr, "Usage: video_thumb <input_video> <output_jpg> [seconds] [max_size]\n");
            return 2;
        }
        NSString *inPath = [NSString stringWithUTF8String:argv[1]];
        NSString *outPath = [NSString stringWithUTF8String:argv[2]];
        double targetSeconds = argc >= 4 ? atof(argv[3]) : 1.0;
        double maxSize = argc >= 5 ? atof(argv[4]) : 480.0;

        NSURL *inURL = [NSURL fileURLWithPath:inPath];
        NSURL *outURL = [NSURL fileURLWithPath:outPath];

        AVURLAsset *asset = [AVURLAsset URLAssetWithURL:inURL options:nil];
        AVAssetImageGenerator *gen = [AVAssetImageGenerator assetImageGeneratorWithAsset:asset];
        gen.appliesPreferredTrackTransform = YES;
        gen.maximumSize = CGSizeMake(maxSize, maxSize);
        CMTime tol = CMTimeMakeWithSeconds(0.35, 600);
        gen.requestedTimeToleranceBefore = tol;
        gen.requestedTimeToleranceAfter = tol;

        CMTime reqTime = CMTimeMakeWithSeconds(targetSeconds, 600);
        NSError *err = nil;
        CGImageRef img = [gen copyCGImageAtTime:reqTime actualTime:NULL error:&err];
        if (!img) {
            err = nil;
            img = [gen copyCGImageAtTime:kCMTimeZero actualTime:NULL error:&err];
        }
        if (!img) {
            fprintf(stderr, "Failed to extract frame: %s\n", [[err localizedDescription] UTF8String]);
            return 1;
        }

        CFStringRef jpegUTI = (__bridge CFStringRef)UTTypeJPEG.identifier;
        CGImageDestinationRef dest = CGImageDestinationCreateWithURL((__bridge CFURLRef)outURL, jpegUTI, 1, NULL);
        if (!dest) {
            CGImageRelease(img);
            fprintf(stderr, "Failed to create JPEG destination\n");
            return 1;
        }

        NSDictionary *opts = @{ (__bridge NSString *)kCGImageDestinationLossyCompressionQuality: @(0.80) };
        CGImageDestinationAddImage(dest, img, (__bridge CFDictionaryRef)opts);
        BOOL ok = CGImageDestinationFinalize(dest);

        CFRelease(dest);
        CGImageRelease(img);
        if (!ok) {
            fprintf(stderr, "Failed to finalize JPEG\n");
            return 1;
        }
    }
    return 0;
}
