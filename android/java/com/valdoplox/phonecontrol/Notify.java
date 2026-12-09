package com.valdoplox.phonecontrol;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.provider.Settings;

/** Notificación con atajos: activar accesibilidad y pasar el token a Termux. */
final class Notify {
    static final int ID = 4101;
    private static final String CHANNEL = "phonecontrol-estado";

    private Notify() {}

    static void show(Context context, boolean running) {
        NotificationManager manager =
                (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager == null) {
            return;
        }
        NotificationChannel channel = new NotificationChannel(
                CHANNEL,
                "Estado de Phone Control",
                NotificationManager.IMPORTANCE_LOW);
        channel.setDescription("Atajos para activar el servicio y vincular Termux.");
        manager.createNotificationChannel(channel);

        Intent settings = new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS);
        settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        PendingIntent openSettings = PendingIntent.getActivity(
                context, 1, settings,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        Intent link = new Intent(context, LinkReceiver.class);
        link.setAction(LinkReceiver.ACTION_LINK);
        PendingIntent sendToken = PendingIntent.getBroadcast(
                context, 2, link,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        String text = running
                ? "Servicio activo. Pasá el token a Termux con «Vincular»."
                : "Servicio inactivo. Activá la accesibilidad para controlar el teléfono.";

        Notification notification = new Notification.Builder(context, CHANNEL)
                .setSmallIcon(R.drawable.ic_stat_control)
                .setContentTitle("Phone Control")
                .setContentText(text)
                .setContentIntent(openSettings)
                .setOngoing(false)
                .setAutoCancel(true)
                .addAction(new Notification.Action.Builder(
                        null, "Activar accesibilidad", openSettings).build())
                .addAction(new Notification.Action.Builder(
                        null, "Vincular con Termux", sendToken).build())
                .build();
        manager.notify(ID, notification);
    }

    static void cancel(Context context) {
        NotificationManager manager =
                (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager != null) {
            manager.cancel(ID);
        }
    }
}
