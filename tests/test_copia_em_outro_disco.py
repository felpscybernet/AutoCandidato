"""5.0.28: em 09/12/2026 o Windows achou o sistema de arquivos do disco D: corrompido, e ali estavam o banco e todas as cópias de
segurança. A cópia do dia agora vai também para a pasta do Windows (AppData), quando ela fica em outro disco."""
import os
import shutil
import sys
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.extra = cand_db.PASTA_BACKUPS_EXTRA  # Pasta temporária do ambiente de teste
        self.backups = os.path.join(self.ambiente.pasta.name, cand_db.PASTA_BACKUPS)

    def _no_extra(self):
        return sorted(os.listdir(self.extra)) if os.path.isdir(self.extra) else []


class TestCopiaNoOutroDisco(Base):
    def test_dados_em_outro_disco_ganham_uma_copia_igual(self):
        with mock.patch.object(cand_db, "_mesmo_disco", return_value=False), mock.patch.object(cand_db, "print_log") as log:
            caminho = cand_db.backup_do_dia()
        self.assertEqual(self._no_extra(), [os.path.basename(caminho)])
        copia = os.path.join(self.extra, os.path.basename(caminho))
        self.assertIsNone(cand_db.conferir_backup(copia))  # A cópia do outro disco pode ser restaurada
        self.assertIn("outra igual no disco", log.call_args.args[0])

    def test_no_mesmo_disco_nao_duplica(self):
        cand_db.backup_do_dia()  # O ambiente de teste e a pasta extra dele estão no mesmo disco
        self.assertEqual(self._no_extra(), [])

    def test_guarda_so_as_ultimas(self):
        base = cand_db.fazer_backup()
        nomes = [f"candidaturas_2026-11-{10 + i}_120000_000000.db" for i in range(cand_db.BACKUPS_EXTRA_GUARDADOS + 2)]  # Um por dia
        with mock.patch.object(cand_db, "_mesmo_disco", return_value=False):
            for nome in nomes:
                shutil.copy2(base, os.path.join(self.backups, nome))
                cand_db.copiar_para_outro_disco(os.path.join(self.backups, nome))
        self.assertEqual(self._no_extra(), nomes[-cand_db.BACKUPS_EXTRA_GUARDADOS:])
        self.assertFalse([n for n in os.listdir(self.extra) if n.endswith(".tmp")])

    def test_erro_no_outro_disco_nao_atrapalha_a_copia_do_dia(self):
        with mock.patch.object(cand_db, "_mesmo_disco", return_value=False), mock.patch.object(cand_db, "print_log") as log, \
                mock.patch.object(cand_db.shutil, "copy2", side_effect=OSError("disco cheio")):
            caminho = cand_db.backup_do_dia()
        self.assertTrue(os.path.isfile(caminho))
        self.assertIn("não deu para guardar a cópia no outro disco", log.call_args.args[0])

    @unittest.skipUnless(sys.platform == "win32", "letras de disco só no Windows")
    def test_compara_a_letra_do_disco(self):
        self.assertTrue(cand_db._mesmo_disco(r"C:\dados\AppData", r"c:\outra\pasta"))
        self.assertFalse(cand_db._mesmo_disco(r"C:\dados\AppData", r"D:\projetos\app"))


class TestRestaurarDoOutroDisco(Base):
    def test_a_lista_mostra_as_que_so_existem_no_outro_disco(self):
        caminho = cand_db.fazer_backup()
        with mock.patch.object(cand_db, "_mesmo_disco", return_value=False):
            cand_db.copiar_para_outro_disco(caminho)  # Esta fica nas duas pastas
        so_la = os.path.join(self.extra, "candidaturas_2099-01-01_000000_000000.db")  # Como depois de instalar o app de novo, sem o disco D:
        shutil.copy2(caminho, so_la)
        self.assertEqual(cand_db.listar_backups(), [so_la, caminho])  # Cada cópia uma vez; das iguais, a da pasta backups
        self.assertEqual(cand_db.listar_backups(self.backups), [caminho])  # Pedindo uma pasta, só ela


if __name__ == "__main__":
    unittest.main()
