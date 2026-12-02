; Instalador do AutoCandidato (Inno Setup 6). Quem monta é o scripts/gerar_instalador.py, que passa a versão e as pastas:
;   ISCC /DVersao=5.0.0 /DPastaDoApp=<dist\AutoCandidato> /DSaida=<pasta de saída> instalador\AutoCandidato.iss
; Instala só para quem está usando o Windows, sem pedir administrador, em %LOCALAPPDATA%\Programs\AutoCandidato. Os dados (configurações,
; banco, currículos) ficam ao lado do programa, por isso a pasta precisa aceitar gravação. Desinstalar não apaga os dados.

#ifndef Versao
  #error Rode pelo scripts/gerar_instalador.py (falta /DVersao)
#endif

[Setup]
AppId={{B6E4C1D2-7A3F-4E59-9C8B-2F1D6A7E5C34}
AppName=AutoCandidato
AppVersion={#Versao}
AppVerName=AutoCandidato {#Versao}
AppPublisher=AutoCandidato
VersionInfoVersion={#Versao}
DefaultDirName={localappdata}\Programs\AutoCandidato
DisableDirPage=yes
DefaultGroupName=AutoCandidato
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
; Enquanto o app está aberto, instalar ou desinstalar pede para fechá-lo antes (o mesmo nome de MUTEX_DO_INSTALADOR no main_app.py)
AppMutex=AutoCandidatoAberto
OutputDir={#Saida}
OutputBaseFilename=AutoCandidato-Setup-{#Versao}
SetupIconFile=..\assets\autocandidato.ico
UninstallDisplayIcon={app}\AutoCandidato.exe
UninstallDisplayName=AutoCandidato
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "atalho"; Description: "Criar um atalho na Área de Trabalho"

[Files]
Source: "{#PastaDoApp}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\AutoCandidato"; Filename: "{app}\AutoCandidato.exe"
Name: "{autodesktop}\AutoCandidato"; Filename: "{app}\AutoCandidato.exe"; Tasks: atalho

[Run]
Filename: "{app}\AutoCandidato.exe"; Description: "Abrir o AutoCandidato"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; Tira o atalho de abrir com o Windows e as tarefas do Agendador que apontam para este programa. Os dados ficam na pasta.
Filename: "{app}\AutoCandidato.exe"; Parameters: "--limpar-ao-desinstalar"; Flags: runhidden waituntilterminated; RunOnceId: "LimparWindows"
