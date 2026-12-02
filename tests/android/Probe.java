package latovar.probe;

import android.app.Activity;
import android.app.Instrumentation;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.FileUtils;
import android.util.Base64;
import android.util.Log;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

/** Draws lines of text with one variable font. tools/latovar/android.py starts it. */
public class Probe extends Instrumentation {
  private Bundle args;

  @Override
  public void onCreate(Bundle arguments) {
    args = arguments;
    start();
  }

  @Override
  public void onStart() {
    Bundle result = new Bundle();
    try {
      render();
      result.putString("result", "OK");
    } catch (Throwable error) {
      result.putString("result", Log.getStackTraceString(error));
    }
    finish(Activity.RESULT_OK, result);
  }

  private void render() throws IOException {
    File dir = getTargetContext().getFilesDir();
    File font = new File(dir, "font.ttf");
    try (InputStream in = new FileInputStream(args.getString("font"));
        OutputStream out = new FileOutputStream(font)) {
      FileUtils.copy(in, out);
    }
    byte[] encoded = Base64.decode(args.getString("lines"), Base64.DEFAULT);
    String[] lines = new String(encoded, StandardCharsets.UTF_8).split("\n");
    int px = Integer.parseInt(args.getString("px"));
    Bitmap bitmap = Bitmap.createBitmap(px * 34, px * 2 * lines.length, Bitmap.Config.ARGB_8888);
    Canvas canvas = new Canvas(bitmap);
    canvas.drawColor(Color.WHITE);
    for (int i = 0; i < lines.length; i++) {
      String[] line = lines[i].split("\t", 2);
      Paint paint = paint(font, Integer.parseInt(line[0]), px);
      canvas.drawText(line[1], px * 0.3f, px * 2 * i + px * 1.4f, paint);
    }
    try (OutputStream out = new FileOutputStream(new File(dir, "out.png"))) {
      if (!bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)) {
        throw new IOException("Android could not write the PNG");
      }
    }
  }

  private Paint paint(File font, int wght, int px) throws IOException {
    Typeface face =
        new Typeface.Builder(font)
            .setFontVariationSettings("'wght' " + wght)
            .setWeight(wght)
            .build();
    // A null typeface makes Paint use the system font without an error.
    if (face == null) throw new IOException("Android rejected the font");
    Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    paint.setTypeface(face);
    paint.setTextSize(px);
    paint.setHinting("on".equals(args.getString("hint")) ? Paint.HINTING_ON : Paint.HINTING_OFF);
    return paint;
  }
}
