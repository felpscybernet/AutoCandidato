# Cria o atalho "AutoCandidato" na Área de Trabalho (abre o app sem a janela do terminal).
# Uso: clique com o botão direito > "Executar com o PowerShell"
#   ou: powershell -ExecutionPolicy Bypass -File criar_atalho.ps1
$pasta = $PSScriptRoot
$pythonw = Join-Path $pasta ".venv2\Scripts\pythonw.exe"  # Desde 28/11/2026 (a .venv ficou corrompida no disco)
if (-not (Test-Path $pythonw)) { $pythonw = Join-Path $pasta ".venv\Scripts\pythonw.exe" }
if (-not (Test-Path $pythonw)) {
    Write-Host "Ambiente virtual não encontrado. Rode antes:"
    Write-Host "  python -m venv .venv"
    Write-Host "  .venv\Scripts\pip install -r requirements.txt"
    exit 1
}
$atalho = Join-Path ([Environment]::GetFolderPath('Desktop')) "AutoCandidato.lnk"
$lnk = (New-Object -ComObject WScript.Shell).CreateShortcut($atalho)
$lnk.TargetPath = $pythonw
$lnk.Arguments = "`"$(Join-Path $pasta 'main_app.py')`""
$lnk.WorkingDirectory = $pasta
$lnk.IconLocation = "$(Join-Path $pasta 'assets\autocandidato.ico'),0"
$lnk.Description = "AutoCandidato - candidaturas no automático"
$lnk.Save()
Write-Host "Atalho criado: $atalho"
