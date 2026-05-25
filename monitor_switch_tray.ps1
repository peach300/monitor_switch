$processName = "monitor_switch_tray"

$already = Get-CimInstance Win32_Process -Filter "CommandLine LIKE '%monitor_switch_tray.py%'"

if (-not $already) {
    Write-Host "Starting monitor switch tray."
	uvw run monitor_switch_tray.py
} else {
    Write-Host "Already running. Doing nothing."
}