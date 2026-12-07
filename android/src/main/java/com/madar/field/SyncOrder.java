package com.madar.field;

/** Ordering shared by the Android worker and JVM regression tests. */
final class SyncOrder {
    enum Step { WAIT, STOP, UPLOAD, COMPLETE }

    static Step next(boolean started, boolean stopPending, boolean stopAcknowledged, boolean hasEvents) {
        if (!started) {
            return Step.WAIT;
        }
        if (stopPending && !stopAcknowledged) {
            return Step.STOP;
        }
        if (hasEvents) {
            return Step.UPLOAD;
        }
        return stopAcknowledged ? Step.COMPLETE : Step.WAIT;
    }

    static long recoveryCutoff(long started, long expires, long lastCapture) {
        if (started < 0 || expires <= started || lastCapture >= expires) {
            throw new IllegalArgumentException("invalid_recovery_timing");
        }
        return Math.max(started, lastCapture + 1);
    }
}
