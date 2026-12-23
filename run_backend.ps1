$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location "$root\backend"
$py = if (Test-Path "venv\Scripts\python.exe") { "venv\Scripts\python.exe" } else { "c:\Users\nithi\OneDrive\Nithin\Indian Stock Market\DMA Stocks\backend\venv\Scripts\python.exe" }
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8001
