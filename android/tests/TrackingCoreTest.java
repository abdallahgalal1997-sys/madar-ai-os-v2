package com.madar.field;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import java.util.UUID;
import javax.crypto.KeyGenerator;

public class TrackingCoreTest {
    private static void require(boolean condition) {
        if (!condition) {
            throw new AssertionError("Tracking core assertion failed");
        }
    }

    public static void main(String[] args) throws Exception {
        SessionClock clock = new SessionClock(1_000_000, 1_002_000, 100, 350);
        require(clock.deadlineElapsed() == 2100);
        require(clock.capture(349, 450).isEmpty());
        require(clock.capture(440, 450).orElseThrow() == 1_000_090);
        require(clock.capture(455, 450).isEmpty());
        require(clock.capture(2090, 2100).isEmpty());
        require(clock.stop(450) == 1_000_101);
        require(clock.stop(2100) == 1_001_751);
        require(clock.stop(2500) == 1_002_000);
        try {
            clock.stop(1);
            throw new AssertionError("Expected a reset-clock rejection");
        } catch (IllegalArgumentException expected) {
            // Never restore an active clock across a device reboot.
        }
        UUID company = UUID.randomUUID();
        UUID device = UUID.randomUUID();
        UUID session = UUID.randomUUID();
        UUID event = UUID.randomUUID();
        KeyGenerator generator = KeyGenerator.getInstance("AES");
        generator.init(256);
        QueueCipher cipher = new QueueCipher(generator.generateKey());
        byte[] payload = "{\"kind\":\"point\"}".getBytes(StandardCharsets.UTF_8);
        byte[] first = cipher.seal(company, device, session, event, payload);
        byte[] second = cipher.seal(company, device, session, event, payload);
        require(!Arrays.equals(first, second));
        require(Arrays.equals(payload, cipher.open(company, device, session, event, first)));
        rejected(cipher, UUID.randomUUID(), device, session, event, first);
        rejected(cipher, company, UUID.randomUUID(), session, event, first);
        rejected(cipher, company, device, UUID.randomUUID(), event, first);
        rejected(cipher, company, device, session, UUID.randomUUID(), first);
        first[first.length - 1] ^= 1;
        rejected(cipher, company, device, session, event, first);
        syncOrder();
        System.out.println("PASS: monotonic deadline, authenticated encryption and durable stop/upload ordering");
    }

    private static void syncOrder() {
        require(SyncOrder.next(false, false, false, true) == SyncOrder.Step.WAIT);
        require(SyncOrder.next(true, false, false, true) == SyncOrder.Step.UPLOAD);
        require(SyncOrder.next(true, true, false, true) == SyncOrder.Step.STOP);
        require(SyncOrder.next(true, true, false, false) == SyncOrder.Step.STOP);
        require(SyncOrder.next(true, true, true, true) == SyncOrder.Step.UPLOAD);
        require(SyncOrder.next(true, true, true, false) == SyncOrder.Step.COMPLETE);
        require(SyncOrder.next(true, false, false, false) == SyncOrder.Step.WAIT);
        require(SyncOrder.recoveryCutoff(100, 500, -1) == 100);
        require(SyncOrder.recoveryCutoff(100, 500, 499) == 500);
        try {
            SyncOrder.recoveryCutoff(100, 500, 500);
            throw new AssertionError("Expected a cutoff violation");
        } catch (IllegalArgumentException expected) {
            // A fix outside the session cannot be used for recovery.
        }
    }

    private static void rejected(QueueCipher cipher, UUID company, UUID device, UUID session, UUID event,
                                 byte[] record) throws Exception {
        try {
            cipher.open(company, device, session, event, record);
            throw new AssertionError("Invalid record was decrypted");
        } catch (GeneralSecurityException expected) {
            // Authentication must fail when the record or its scope changes.
        }
    }
}
