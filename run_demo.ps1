# Start the LoadProof demo (offline, from cache). Run from the repo folder:  .\run_demo.ps1
# Optional: .\run_demo.ps1 -Url https://my-demo-url   (what the QR codes point to)
param([string]$Url = "")
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) {
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
}
if (-not (Test-Path data\real_plots.json)) { .\.venv\Scripts\python.exe make_sample_data.py }
if ($Url) { $env:LOADPROOF_URL = $Url }
$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.PrefixOrigin -eq 'Dhcp' } | Select-Object -First 1).IPAddress
Write-Host ""
Write-Host "Dashboard:  http://localhost:8501/?demo=1"
Write-Host "Phone:      http://$($ip):8501/?waybill=W-1001   (same Wi-Fi)"
Write-Host ""
.\.venv\Scripts\python.exe -m streamlit run app.py
