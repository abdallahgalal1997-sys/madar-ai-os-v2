package com.madar.field;

/** Device network, authenticated server response and durable queue are distinct facts. */
final class ConnectionState {
    enum Link { ONLINE, OFFLINE, SYNC_ERROR, AUTH_REQUIRED, UNKNOWN }
    enum Queue { CLEAR, PENDING, SYNCING, SYNC_ERROR, UNKNOWN }
    static Link link(boolean validatedNetwork, int httpStatus, boolean validResponse) {
        if (httpStatus == 401) return Link.AUTH_REQUIRED;
        if (httpStatus == 200 && validResponse) return Link.ONLINE;
        if (httpStatus > 0) return Link.SYNC_ERROR;
        if (!validatedNetwork || httpStatus == -1) return Link.OFFLINE;
        return Link.UNKNOWN;
    }
    static Queue queue(long pending, boolean stopPending, boolean review, boolean running) {
        if (review) return Queue.SYNC_ERROR;
        if (pending < 0) return Queue.UNKNOWN;
        if (pending == 0 && !stopPending) return Queue.CLEAR;
        return running ? Queue.SYNCING : Queue.PENDING;
    }
}
