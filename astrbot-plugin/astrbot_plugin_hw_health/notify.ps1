param(
    [string]$Title = "Huawei Health Sync",
    [string]$Text = "Service started"
)
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$n = New-Object System.Windows.Forms.NotifyIcon
$n.Icon = [System.Drawing.SystemIcons]::Information
$n.BalloonTipTitle = $Title
$n.BalloonTipText = $Text
$n.Visible = $true
$n.ShowBalloonTip(5000)
Start-Sleep -Seconds 8
$n.Dispose()
