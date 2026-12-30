# -*- mode: python ; coding: utf-8 -*-
# Gera a pasta do programa (dist/AutoCandidato) com:  pyinstaller AutoCandidato.spec
# O instalador inteiro, já conferido, sai de:          python scripts/gerar_instalador.py
# Nenhum arquivo de dados é embutido: config.json, profiles.json, candidaturas.db etc. são criados ao lado do .exe na primeira
# execução. (Nunca embuta profiles.json/config.json: eles contêm senhas e chaves de API.)
import os
import shutil

from PyInstaller.utils.hooks import collect_data_files, copy_metadata

dados = (collect_data_files('customtkinter')  # Temas e ícones do CustomTkinter
         # Os scripts do Selenium (getAttribute.js, isDisplayed.js) e o Selenium Manager, que baixa o driver do Chrome: só o do Windows
         + [(origem, destino) for origem, destino in collect_data_files('selenium')
            if not any(parte in destino.replace('\\', '/') for parte in ('/linux', '/macos'))]
         + ([(os.path.join(SPECPATH, 'android', 'AutoCandidato.apk'), 'android')]  # O app Android que a página do celular entrega
            if os.path.exists(os.path.join(SPECPATH, 'android', 'AutoCandidato.apk')) else [])
         + copy_metadata('keyring'))  # O keyring acha o cofre do Windows pelos metadados do pacote

# As funções do celular (celular_*.py) e os bancos do Simulado de certificação (cert_*.py) são carregados pelo nome, e o PyInstaller só enxerga o que o código importa:
# sem esta lista elas ficavam de fora do instalador (o --conferir-pacotes do gerador confere que vieram)
programas = [f'modules.{nome[:-3]}' for nome in sorted(os.listdir(os.path.join(SPECPATH, 'modules'))) if nome.endswith('.py') and nome != '__init__.py']

a = Analysis(
    [os.path.join(SPECPATH, 'main_app.py')],
    datas=dados,
    hiddenimports=['keyring.backends.Windows', 'pystray._win32'] + programas,  # Os dois primeiros são escolhidos só na hora de rodar
    excludes=['pytest'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,  # Pasta com o .exe e as bibliotecas: abre mais rápido que um .exe único, e o antivírus estranha menos
    name='AutoCandidato',
    console=False,
    upx=False,
    icon=os.path.join(SPECPATH, 'assets', 'autocandidato.ico'),
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name='AutoCandidato')

# O ícone da janela e da bandeja é lido de assets/, ao lado do .exe (o BASE_DIR do main_app)
shutil.copytree(os.path.join(SPECPATH, 'assets'), os.path.join(DISTPATH, 'AutoCandidato', 'assets'), dirs_exist_ok=True)
