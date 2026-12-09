package com.valdoplox.phonecontrol;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.widget.Toast;

/** Acción de la notificación: guarda el token en Download para Termux. */
public class LinkReceiver extends BroadcastReceiver {
    static final String ACTION_LINK = "com.valdoplox.phonecontrol.LINK";

    @Override
    public void onReceive(Context context, Intent intent) {
        try {
            String name = TokenStore.writeToDownloads(context);
            Toast.makeText(
                    context,
                    "Token guardado en Download/" + name
                            + ". En Termux: bash scripts/link-app.sh",
                    Toast.LENGTH_LONG).show();
        } catch (Exception exc) {
            Toast.makeText(
                    context,
                    "No pude guardar el token: " + exc.getMessage(),
                    Toast.LENGTH_LONG).show();
        }
    }
}
