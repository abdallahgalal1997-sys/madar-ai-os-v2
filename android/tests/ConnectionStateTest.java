package com.madar.field;

public class ConnectionStateTest {
    private static void require(boolean ok) { if (!ok) throw new AssertionError(); }
    public static void main(String[] args) {
        require(ConnectionState.link(true, 200, true) == ConnectionState.Link.ONLINE);
        require(ConnectionState.link(false, 200, true) == ConnectionState.Link.ONLINE);
        require(ConnectionState.link(true, 401, false) == ConnectionState.Link.AUTH_REQUIRED);
        require(ConnectionState.link(true, 503, false) == ConnectionState.Link.SYNC_ERROR);
        require(ConnectionState.link(true, 200, false) == ConnectionState.Link.SYNC_ERROR);
        require(ConnectionState.link(true, -1, false) == ConnectionState.Link.OFFLINE);
        require(ConnectionState.link(false, 0, false) == ConnectionState.Link.OFFLINE);
        require(ConnectionState.link(true, 0, false) == ConnectionState.Link.UNKNOWN);
        require(ConnectionState.queue(0, false, false, false) == ConnectionState.Queue.CLEAR);
        require(ConnectionState.queue(0, true, false, false) == ConnectionState.Queue.PENDING);
        require(ConnectionState.queue(4, false, false, false) == ConnectionState.Queue.PENDING);
        require(ConnectionState.queue(4, false, false, true) == ConnectionState.Queue.SYNCING);
        require(ConnectionState.queue(4, false, true, true) == ConnectionState.Queue.SYNC_ERROR);
        require(ConnectionState.queue(-1, false, false, false) == ConnectionState.Queue.UNKNOWN);
        System.out.println("PASS: independent network, authenticated server and queue status (14 assertions)");
    }
}
