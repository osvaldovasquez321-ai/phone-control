package com.valdoplox.phonecontrol;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

/** Pantalla de configuración: activar accesibilidad y copiar el token. */
public class MainActivity extends Activity {
    private TextView statusView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        askNotificationPermission();

        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(22);
        box.setPadding(pad, pad, pad, pad);

        TextView title = text("Phone Control", 26, true);
        title.setGravity(Gravity.START);
        box.addView(title);

        box.addView(text(
                "Controlá este teléfono desde Termux sin ADB ni root. "
                        + "La API queda solo en 127.0.0.1 y pide token.",
                15, false));

        statusView = text("", 17, true);
        box.addView(statusView);

        Button open = new Button(this);
        open.setText("1. Activar el servicio de accesibilidad");
        open.setOnClickListener(v -> {
            try {
                startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
            } catch (Exception exc) {
                Toast.makeText(this, "No pude abrir los ajustes: " + exc.getMessage(),
                        Toast.LENGTH_LONG).show();
            }
        });
        box.addView(open);

        box.addView(text(
                "2. Copiá este token y guardalo como access_token=… en "
                        + "~/.config/phone-control/config.env",
                15, false));

        final String token = Prefs.token(this);
        TextView tokenView = text(token, 16, false);
        tokenView.setTypeface(Typeface.MONOSPACE);
        tokenView.setTextIsSelectable(true);
        tokenView.setPadding(0, dp(8), 0, dp(8));
        box.addView(tokenView);

        Button copy = new Button(this);
        copy.setText("Copiar token");
        copy.setOnClickListener(v -> {
            ClipboardManager clipboard =
                    (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            clipboard.setPrimaryClip(ClipData.newPlainText("phone-control", token));
            Toast.makeText(this, "Token copiado", Toast.LENGTH_SHORT).show();
        });
        box.addView(copy);

        Button send = new Button(this);
        send.setText("Enviar token a Termux");
        send.setOnClickListener(v -> sendToken());
        box.addView(send);

        box.addView(text("3. En Termux ejecutá: bash scripts/link-app.sh", 15, false));
        box.addView(text("API local: 127.0.0.1:" + ApiServer.PORT, 13, false));

        ScrollView scroll = new ScrollView(this);
        scroll.addView(box, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        setContentView(scroll);
    }

    @Override
    protected void onResume() {
        super.onResume();
        boolean running = ControlService.isRunning();
        statusView.setText(running
                ? "Servicio: ACTIVO"
                : "Servicio: inactivo (activá la accesibilidad)");
        statusView.setTextColor(running ? 0xFF2E7D32 : 0xFFC62828);
        Notify.show(this, running);
    }

    private void askNotificationPermission() {
        if (Build.VERSION.SDK_INT < 33) {
            return;
        }
        if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                == PackageManager.PERMISSION_GRANTED) {
            return;
        }
        requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
    }

    private void sendToken() {
        try {
            String name = TokenStore.writeToDownloads(this);
            Toast.makeText(
                    this,
                    "Token guardado en Download/" + name
                            + ". En Termux: bash scripts/link-app.sh",
                    Toast.LENGTH_LONG).show();
        } catch (Exception exc) {
            Toast.makeText(
                    this,
                    "No pude guardar el token: " + exc.getMessage(),
                    Toast.LENGTH_LONG).show();
        }
    }

    private TextView text(String value, int size, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        if (bold) {
            view.setTypeface(Typeface.DEFAULT_BOLD);
        }
        view.setPadding(0, dp(6), 0, dp(6));
        return view;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
