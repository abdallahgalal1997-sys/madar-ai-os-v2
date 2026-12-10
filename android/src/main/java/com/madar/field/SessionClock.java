package com.madar.field;

import java.util.OptionalLong;

/** A server-authorized work window measured against the current device boot's elapsed clock. */
public final class SessionClock {
    private final long serverTime;
    private final long responseElapsed;
    private final long deadlineElapsed;
    private final long serverCutoff;

    public SessionClock(long serverTime, long serverCutoff, long requestElapsed, long responseElapsed) {
        if (serverTime < 0 || serverCutoff <= serverTime || requestElapsed < 0 || responseElapsed < requestElapsed) {
            throw new IllegalArgumentException("Invalid active session timing");
        }
        this.serverTime = serverTime;
        this.serverCutoff = serverCutoff;
        this.responseElapsed = responseElapsed;
        // Use the whole round trip as the upper bound on response transit time.
        this.deadlineElapsed = Math.addExact(requestElapsed, serverCutoff - serverTime);
    }

    public long deadlineElapsed() {
        return deadlineElapsed;
    }

    /** Reject pre-authorization fixes and fixes observed after the conservative work deadline. */
    public OptionalLong capture(long fixElapsed, long observedElapsed) {
        if (fixElapsed < responseElapsed || fixElapsed > observedElapsed || observedElapsed >= deadlineElapsed) {
            return OptionalLong.empty();
        }
        return OptionalLong.of(Math.addExact(serverTime, fixElapsed - responseElapsed));
    }

    /** Preserve an offline stop, using the session's exclusive capture cutoff. */
    public long stop(long observedElapsed) {
        if (observedElapsed < responseElapsed) {
            throw new IllegalArgumentException("Session must be reconciled after a reboot");
        }
        // The explicit stop follows any fix captured in the same millisecond.
        return serverTime + Math.min(serverCutoff - serverTime, observedElapsed - responseElapsed + 1);
    }
}
