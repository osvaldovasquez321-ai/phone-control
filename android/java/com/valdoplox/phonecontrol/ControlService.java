package com.valdoplox.phonecontrol;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.graphics.Path;
import android.graphics.Rect;
import android.hardware.HardwareBuffer;
import android.media.AudioManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.view.Display;
import android.view.KeyEvent;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.util.List;
import java.util.TreeSet;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * Servicio de accesibilidad: mantiene una API HTTP local para que Termux vea la
 * pantalla y haga toques, sin ADB ni root.
 */
public class ControlService extends AccessibilityService {
    private static volatile ControlService instance;
    private Handler mainHandler;
    private ApiServer apiServer;

    public static boolean isRunning() {
        return instance != null;
    }

    public static ControlService get() {
        return instance;
    }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        instance = this;
        Notify.cancel(this);
        mainHandler = new Handler(Looper.getMainLooper());
        if (apiServer == null) {
            apiServer = new ApiServer(this);
            apiServer.start();
        }
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        // No necesitamos eventos: actuamos por pedido del panel.
    }

    @Override
    public void onInterrupt() {
        // Sin interrupciones.
    }

    @Override
    public boolean onUnbind(Intent intent) {
        stopServer();
        instance = null;
        return super.onUnbind(intent);
    }

    @Override
    public void onDestroy() {
        stopServer();
        instance = null;
        super.onDestroy();
    }

    private void stopServer() {
        if (apiServer != null) {
            apiServer.stopServer();
            apiServer = null;
        }
    }

    private <T> T onMain(Callable<T> task) throws Exception {
        if (Looper.myLooper() == Looper.getMainLooper()) {
            return task.call();
        }
        final Object[] result = new Object[1];
        final Exception[] error = new Exception[1];
        final CountDownLatch latch = new CountDownLatch(1);
        mainHandler.post(() -> {
            try {
                result[0] = task.call();
            } catch (Exception exc) {
                error[0] = exc;
            } finally {
                latch.countDown();
            }
        });
        if (!latch.await(15, TimeUnit.SECONDS)) {
            throw new IOException("tiempo agotado esperando al hilo principal");
        }
        if (error[0] != null) {
            throw error[0];
        }
        @SuppressWarnings("unchecked")
        T value = (T) result[0];
        return value;
    }

    // ------------------------------------------------------------------ estado

    public JSONObject status() throws Exception {
        JSONObject out = new JSONObject();
        out.put("serial", "accessibility");
        out.put("model", Build.MODEL);
        out.put("android", Build.VERSION.RELEASE);
        out.put("sdk", String.valueOf(Build.VERSION.SDK_INT));

        WindowManager wm = (WindowManager) getSystemService(Context.WINDOW_SERVICE);
        Rect bounds = wm.getMaximumWindowMetrics().getBounds();
        out.put("width", bounds.width());
        out.put("height", bounds.height());

        JSONObject battery = new JSONObject();
        BatteryManager bm = (BatteryManager) getSystemService(Context.BATTERY_SERVICE);
        battery.put("level", bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY));
        IntentFilter filter = new IntentFilter(Intent.ACTION_BATTERY_CHANGED);
        Intent state = registerReceiver(null, filter);
        int st = state == null ? -1 : state.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
        battery.put("charging", st == BatteryManager.BATTERY_STATUS_CHARGING
                || st == BatteryManager.BATTERY_STATUS_FULL);
        out.put("battery", battery);
        return out;
    }

    public JSONArray apps() {
        PackageManager pm = getPackageManager();
        Intent intent = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> resolved = pm.queryIntentActivities(intent, 0);
        TreeSet<String> packages = new TreeSet<>();
        for (ResolveInfo info : resolved) {
            if (info.activityInfo != null) {
                packages.add(info.activityInfo.packageName);
            }
        }
        JSONArray arr = new JSONArray();
        for (String name : packages) {
            arr.put(name);
        }
        return arr;
    }

    // --------------------------------------------------------------- capturas

    public byte[] screenshot() throws Exception {
        final CountDownLatch latch = new CountDownLatch(1);
        final ByteArrayOutputStream out = new ByteArrayOutputStream();
        final int[] error = {0};
        takeScreenshot(Display.DEFAULT_DISPLAY, getMainExecutor(),
                new TakeScreenshotCallback() {
                    @Override
                    public void onSuccess(ScreenshotResult result) {
                        HardwareBuffer buffer = result.getHardwareBuffer();
                        try {
                            Bitmap bitmap = Bitmap.wrapHardwareBuffer(buffer, result.getColorSpace());
                            if (bitmap == null) {
                                throw new IllegalStateException("bitmap nulo");
                            }
                            Bitmap copy = bitmap.copy(Bitmap.Config.ARGB_8888, false);
                            copy.compress(Bitmap.CompressFormat.PNG, 100, out);
                            copy.recycle();
                        } catch (Throwable t) {
                            error[0] = -1;
                        } finally {
                            buffer.close();
                            latch.countDown();
                        }
                    }

                    @Override
                    public void onFailure(int code) {
                        error[0] = code;
                        latch.countDown();
                    }
                });
        if (!latch.await(15, TimeUnit.SECONDS)) {
            throw new IOException("la captura tardó demasiado");
        }
        if (error[0] != 0) {
            throw new IOException("no pude capturar la pantalla (código " + error[0] + ")");
        }
        return out.toByteArray();
    }

    // ---------------------------------------------------------------- acciones

    public boolean tap(final int x, final int y) throws Exception {
        return onMain(() -> {
            Path path = new Path();
            path.moveTo(x, y);
            GestureDescription.StrokeDescription stroke =
                    new GestureDescription.StrokeDescription(path, 0, 60);
            return dispatchGesture(new GestureDescription.Builder().addStroke(stroke).build(), null, null);
        });
    }

    public boolean swipe(final int x1, final int y1, final int x2, final int y2, final int ms)
            throws Exception {
        return onMain(() -> {
            Path path = new Path();
            path.moveTo(x1, y1);
            path.lineTo(x2, y2);
            long duration = Math.max(50, Math.min(ms, 5000));
            GestureDescription.StrokeDescription stroke =
                    new GestureDescription.StrokeDescription(path, 0, duration);
            return dispatchGesture(new GestureDescription.Builder().addStroke(stroke).build(), null, null);
        });
    }

    public void typeText(final String text) throws Exception {
        Boolean ok = onMain(() -> {
            AccessibilityNodeInfo root = getRootInActiveWindow();
            AccessibilityNodeInfo node = root == null ? null
                    : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            if (node == null) {
                node = root;
            }
            Bundle args = new Bundle();
            args.putCharSequence(
                    AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text);
            if (node != null && node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)) {
                return true;
            }
            ClipboardManager clipboard =
                    (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            clipboard.setPrimaryClip(ClipData.newPlainText("phone-control", text));
            if (node != null) {
                node.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
                if (node.performAction(AccessibilityNodeInfo.ACTION_PASTE)) {
                    return true;
                }
            }
            return false;
        });
        if (ok == null || !ok) {
            throw new IOException("no encontré un campo de texto con foco");
        }
    }

    public void pressKey(final String raw) throws Exception {
        final String name = raw == null ? "" : raw.toLowerCase();
        Boolean handled = onMain(() -> {
            switch (name) {
                case "back":
                    return performGlobalAction(GLOBAL_ACTION_BACK);
                case "home":
                    return performGlobalAction(GLOBAL_ACTION_HOME);
                case "recents":
                case "recent":
                case "app_switch":
                    return performGlobalAction(GLOBAL_ACTION_RECENTS);
                case "notifications":
                    return performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS);
                case "quicksettings":
                case "settings":
                    return performGlobalAction(GLOBAL_ACTION_QUICK_SETTINGS);
                case "power":
                case "sleep":
                case "lock":
                    return performGlobalAction(GLOBAL_ACTION_LOCK_SCREEN);
                case "wakeup":
                    wake();
                    return true;
                case "volume_up":
                case "volume_down":
                case "mute":
                    volume(name);
                    return true;
                case "play_pause":
                    mediaKey(KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE);
                    return true;
                case "next":
                    mediaKey(KeyEvent.KEYCODE_MEDIA_NEXT);
                    return true;
                case "previous":
                    mediaKey(KeyEvent.KEYCODE_MEDIA_PREVIOUS);
                    return true;
                case "enter":
                    return imeEnter();
                case "delete":
                    return backspace();
                default:
                    return null;
            }
        });
        if (handled == null) {
            throw new IOException("tecla no soportada sin ADB: " + name);
        }
        if (!handled) {
            throw new IOException("la tecla falló: " + name);
        }
    }

    public void launch(final String pkg) throws Exception {
        if (pkg == null || !pkg.matches("[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z0-9_]+)+")) {
            throw new IOException("nombre de paquete inválido");
        }
        Intent intent = getPackageManager().getLaunchIntentForPackage(pkg);
        if (intent == null) {
            throw new IOException("la app no tiene actividad de inicio");
        }
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        startActivity(intent);
    }

    @SuppressWarnings("deprecation")
    private void wake() {
        PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
        PowerManager.WakeLock lock = pm.newWakeLock(
                PowerManager.SCREEN_BRIGHT_WAKE_LOCK | PowerManager.ACQUIRE_CAUSES_WAKEUP,
                "phonecontrol:wake");
        lock.acquire(3000);
        lock.release();
    }

    private void volume(String name) {
        AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        int direction;
        if ("volume_up".equals(name)) {
            direction = AudioManager.ADJUST_RAISE;
        } else if ("volume_down".equals(name)) {
            direction = AudioManager.ADJUST_LOWER;
        } else {
            direction = AudioManager.ADJUST_TOGGLE_MUTE;
        }
        am.adjustStreamVolume(AudioManager.STREAM_MUSIC, direction, 0);
    }

    private void mediaKey(int code) {
        AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        am.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN, code));
        am.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_UP, code));
    }

    private boolean imeEnter() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        AccessibilityNodeInfo node = root == null ? null
                : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (node == null) {
            return false;
        }
        return node.performAction(
                AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.getId());
    }

    private boolean backspace() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        AccessibilityNodeInfo node = root == null ? null
                : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (node == null || node.getText() == null || node.getText().length() == 0) {
            return false;
        }
        String text = node.getText().toString();
        Bundle args = new Bundle();
        args.putCharSequence(
                AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,
                text.substring(0, text.length() - 1));
        return node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args);
    }
}
