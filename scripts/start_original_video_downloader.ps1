$ErrorActionPreference = "Stop"

$RawMaterialFolderName = [string]([char]0x539F) + [string]([char]0x7D20) + [string]([char]0x6750)
$OutputDir = Join-Path "D:\" $RawMaterialFolderName
$PythonExe = "C:\Users\39066\.openclaw\skills\jianying-editor-skill\.venv\Scripts\python.exe"
$ScriptPath = "D:\fb_shorts_automation_8Accounts\scripts\browser_download_original_video_test.py"
$StartUrl = "https://ckoc.cdreader.com/cn/material/content/v2/center"

if (-not (Test-Path -LiteralPath $OutputDir)) {
    New-Item -ItemType Directory -Path $OutputDir | Out-Null
}

Write-Host ""
Write-Host "============================================================"
Write-Host " One-click original-video downloader"
Write-Host "============================================================"
Write-Host ""
Write-Host ("Output directory: " + $OutputDir)
Write-Host ""
Write-Host "Steps:"
Write-Host (" 1. A browser will open automatically at: " + $StartUrl)
Write-Host " 2. In that browser, login if needed and open the episode/player popup."
Write-Host " 3. Once the page has the download-original-video button, the script starts."
Write-Host " 4. It keeps downloading and clicking next episode until no next episode is available."
Write-Host ""
Write-Host "Notes:"
Write-Host " No episode_manifest.json will be generated."
Write-Host " No download_report.json will be generated."
Write-Host " Move the downloaded files into inbox manually after download."
Write-Host ""

& $PythonExe $ScriptPath `
    --url $StartUrl `
    --output-dir $OutputDir `
    --title "OriginalVideo" `
    --start-episode 1 `
    --until-end `
    --max-episodes 500 `
    --wait-for-download-page `
    --no-prompt `
    --timeout-ms 3600000 `
    --next-timeout-ms 5000 `
    --next-wait-ms 3000

Write-Host ""
Write-Host ("Downloader finished. Please check: " + $OutputDir)
Read-Host "Press Enter to close"




