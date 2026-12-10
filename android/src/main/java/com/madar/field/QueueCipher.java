package com.madar.field;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.UUID;
import javax.crypto.Cipher;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Encrypt an offline event before writing it to local storage. */
public final class QueueCipher {
    private static final int IV_LENGTH = 12;
    private static final int TAG_BITS = 128;
    private final SecretKey key;

    public QueueCipher(SecretKey key) {
        this.key = key;
    }

    public byte[] seal(UUID company, UUID device, UUID session, UUID event, byte[] payload)
            throws GeneralSecurityException {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        // The provider generates the IV. Android Keystore keys require randomized encryption.
        cipher.init(Cipher.ENCRYPT_MODE, key);
        byte[] iv = cipher.getIV();
        if (iv.length != IV_LENGTH) {
            throw new GeneralSecurityException("Unsupported GCM IV length");
        }
        cipher.updateAAD(context(company, device, session, event));
        byte[] encrypted = cipher.doFinal(payload);
        return ByteBuffer.allocate(1 + IV_LENGTH + encrypted.length).put((byte) 1).put(iv).put(encrypted).array();
    }

    public byte[] open(UUID company, UUID device, UUID session, UUID event, byte[] record)
            throws GeneralSecurityException {
        if (record.length < 1 + IV_LENGTH + TAG_BITS / 8 || record[0] != 1) {
            throw new GeneralSecurityException("Invalid offline event envelope");
        }
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(TAG_BITS, record, 1, IV_LENGTH));
        cipher.updateAAD(context(company, device, session, event));
        return cipher.doFinal(record, 1 + IV_LENGTH, record.length - 1 - IV_LENGTH);
    }

    private static byte[] context(UUID company, UUID device, UUID session, UUID event) {
        return ("MADAR-location-v1:" + company + ":" + device + ":" + session + ":" + event)
                .getBytes(StandardCharsets.US_ASCII);
    }
}
