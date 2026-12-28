package br.autocandidato.celular;

import android.content.ContentResolver;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Matrix;
import android.media.ExifInterface;
import android.net.Uri;
import android.util.Base64;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;

/** Prepara a foto da vaga compartilhada, como a página do celular faz: até 1600 px, JPEG, no formato que o PC lê (data:image/jpeg;base64,...). */
final class Fotos {
    private static final int LADO_MAX = 1600;

    private Fotos() {
    }

    static String comoJpegBase64(ContentResolver cr, Uri uri) throws IOException {
        if (uri == null || !"content".equals(uri.getScheme())) throw new IOException("a imagem não veio de um app");  // Nada de file:// (arquivos do próprio app)
        BitmapFactory.Options medida = new BitmapFactory.Options();
        medida.inJustDecodeBounds = true;
        try (InputStream in = cr.openInputStream(uri)) {
            if (in == null) throw new IOException("sem acesso à imagem");
            BitmapFactory.decodeStream(in, null, medida);
        }
        if (medida.outWidth <= 0 || medida.outHeight <= 0) throw new IOException("não é uma imagem");
        int amostra = 1, maior = Math.max(medida.outWidth, medida.outHeight);
        while (maior / (amostra * 2) >= LADO_MAX) amostra *= 2;  // Lê já menor: foto de câmera grande não estoura a memória
        BitmapFactory.Options leitura = new BitmapFactory.Options();
        leitura.inSampleSize = amostra;
        Bitmap lida;
        try (InputStream in = cr.openInputStream(uri)) {
            if (in == null) throw new IOException("sem acesso à imagem");
            lida = BitmapFactory.decodeStream(in, null, leitura);
        }
        if (lida == null) throw new IOException("não consegui abrir a imagem");
        Matrix m = new Matrix();
        float escala = Math.min(1f, (float) LADO_MAX / Math.max(lida.getWidth(), lida.getHeight()));
        if (escala < 1f) m.postScale(escala, escala);
        int giro = giroDaFoto(cr, uri);
        if (giro != 0) m.postRotate(giro);
        Bitmap pronta = Bitmap.createBitmap(lida, 0, 0, lida.getWidth(), lida.getHeight(), m, true);
        ByteArrayOutputStream jpeg = new ByteArrayOutputStream();
        pronta.compress(Bitmap.CompressFormat.JPEG, 85, jpeg);
        if (pronta != lida) pronta.recycle();
        lida.recycle();
        return "data:image/jpeg;base64," + Base64.encodeToString(jpeg.toByteArray(), Base64.NO_WRAP);
    }

    /** A foto de câmera guarda "de lado" e anota o giro: sem girar, o texto da vaga chega deitado para a leitura. */
    private static int giroDaFoto(ContentResolver cr, Uri uri) {
        try (InputStream in = cr.openInputStream(uri)) {
            if (in == null) return 0;
            switch (new ExifInterface(in).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)) {
                case ExifInterface.ORIENTATION_ROTATE_90: return 90;
                case ExifInterface.ORIENTATION_ROTATE_180: return 180;
                case ExifInterface.ORIENTATION_ROTATE_270: return 270;
                default: return 0;
            }
        } catch (Exception e) {
            return 0;  // Sem a informação de giro, manda como está
        }
    }
}
