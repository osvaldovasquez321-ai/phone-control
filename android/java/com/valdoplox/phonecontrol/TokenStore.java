package com.valdoplox.phonecontrol;

import android.content.ContentResolver;
import android.content.ContentUris;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.os.Environment;
import android.provider.MediaStore;

import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

/** Deja el token en Download para que Termux lo recoja y lo borre. */
final class TokenStore {
    static final String FILE_NAME = "phone-control-token.txt";

    private TokenStore() {}

    static String writeToDownloads(Context context) throws IOException {
        ContentResolver resolver = context.getContentResolver();
        Uri collection = MediaStore.Downloads.EXTERNAL_CONTENT_URI;
        deletePrevious(resolver, collection);

        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.DISPLAY_NAME, FILE_NAME);
        values.put(MediaStore.MediaColumns.MIME_TYPE, "text/plain");
        values.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);

        Uri uri = resolver.insert(collection, values);
        if (uri == null) {
            throw new IOException("no pude crear el archivo en Download");
        }
        try (OutputStream out = resolver.openOutputStream(uri)) {
            if (out == null) {
                throw new IOException("no pude abrir el archivo en Download");
            }
            out.write(Prefs.token(context).getBytes(StandardCharsets.UTF_8));
        }
        return FILE_NAME;
    }

    private static void deletePrevious(ContentResolver resolver, Uri collection) {
        String[] args = {FILE_NAME};
        try (Cursor cursor = resolver.query(
                collection,
                new String[]{MediaStore.MediaColumns._ID},
                MediaStore.MediaColumns.DISPLAY_NAME + "=?",
                args,
                null)) {
            if (cursor == null) {
                return;
            }
            while (cursor.moveToNext()) {
                long id = cursor.getLong(0);
                try {
                    resolver.delete(
                            ContentUris.withAppendedId(collection, id), null, null);
                } catch (Exception ignored) {
                    // si no es nuestro, se ignora
                }
            }
        } catch (Exception ignored) {
            // el archivo se reemplaza igual con otro nombre
        }
    }
}
