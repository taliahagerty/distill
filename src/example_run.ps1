# Example wrapper script — copy this, rename it, and fill in your
# own values. The real, filled-in version should NOT be committed
# (see .gitignore).

$folder = "PATH\TO\your\submissions\folder"
$scriptDir = "PATH\TO\this\project"
Set-Location $scriptDir
& "$scriptDir\.venv\Scripts\Activate.ps1"
python src\analyse_inquiry.py `
  --folder "$folder" `
  --inquiry-title "Your inquiry's full title" `
  --committee "Committee name" `
  --output-name "Summary output name"
