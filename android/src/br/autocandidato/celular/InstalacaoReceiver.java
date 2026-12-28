package br.autocandidato.celular;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.widget.Toast;

/** Recebe a resposta do instalador do Android sobre a atualização do app: abre a tela de confirmação ou avisa do erro. */
public class InstalacaoReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent i) {
        int estado = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (estado == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirmar = i.getParcelableExtra(Intent.EXTRA_INTENT);
            if (confirmar != null) c.startActivity(confirmar.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } else if (estado != PackageInstaller.STATUS_SUCCESS) {  // Se deu certo, o Android já trocou o app e fechou este
            Toast.makeText(c, "Não deu para atualizar o app (" + i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) + ").", Toast.LENGTH_LONG).show();
        }
    }
}
