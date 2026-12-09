package com.valdoplox.phonecontrol;

import android.content.Context;
import android.content.SharedPreferences;

import java.security.SecureRandom;

/** Token local que protege la API de 127.0.0.1. */
final class Prefs {
    private Prefs() {}

    static String token(Context context) {
        SharedPreferences prefs = context.getSharedPreferences("phonecontrol", Context.MODE_PRIVATE);
        String token = prefs.getString("token", null);
        if (token == null || token.length() < 16) {
            byte[] bytes = new byte[16];
            new SecureRandom().nextBytes(bytes);
            StringBuilder sb = new StringBuilder();
            for (byte b : bytes) {
                sb.append(String.format("%02x", b & 0xff));
            }
            token = sb.toString();
            prefs.edit().putString("token", token).apply();
        }
        return token;
    }
}
