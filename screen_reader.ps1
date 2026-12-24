# Reads what's on the screen for quick_click.py, using only parts that come with Windows:
#   "names": the names and places of buttons, links and texts in one window (what screen readers for blind people use)
#   "focus": the thing that has the keyboard, and the words in it
#   "read":  the words in a picture of the screen (Windows' own text recognition)
# Nothing leaves this computer. It stays open and answers one line of JSON for each line it gets.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
Add-Type -Namespace Steward -Name Dpi -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[void][Steward.Dpi]::SetProcessDPIAware()   # so places are right on zoomed (125%, 150%) screens
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Runtime.WindowsRuntime

$A = [Windows.Automation.AutomationElement]
$wanted = New-Object Windows.Automation.CacheRequest
$wanted.Add($A::NameProperty)
$wanted.Add($A::BoundingRectangleProperty)
$wanted.Add($A::ControlTypeProperty)
$wanted.Add($A::IsPasswordProperty)
$wanted.AutomationElementMode = 'None'
$visible = New-Object Windows.Automation.PropertyCondition($A::IsOffscreenProperty, $false)

function Get-Names($window) {
    $root = $A::FromHandle([IntPtr][long]$window)
    $using = $wanted.Activate()
    try { $all = $root.FindAll('Descendants', $visible) } finally { $using.Dispose() }
    foreach ($e in $all) {
        $c = $e.Cached
        $r = $c.BoundingRectangle
        $kind = $c.ControlType.ProgrammaticName.Replace('ControlType.', '')
        if ($c.IsPassword) { $kind = 'Password' }
        # A box to type in counts without a name too.
        if (($c.Name -or $kind -in 'Edit', 'Password') -and -not $r.IsEmpty -and $r.Width -ge 4 -and $r.Height -ge 4) {
            , @("$($c.Name)".Substring(0, [Math]::Min(200, "$($c.Name)".Length)), [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height, $kind)
        }
    }
}

function Get-Focus {
    $e = $A::FocusedElement
    if (-not $e) { return }
    $c = $e.Current
    $r = $c.BoundingRectangle
    if ($r.IsEmpty) { return }
    $kind = $c.ControlType.ProgrammaticName.Replace('ControlType.', '')
    $value = ''
    $pattern = $null
    if ($c.IsPassword) { $kind = 'Password' }
    elseif ($e.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$pattern)) { $value = "$($pattern.Current.Value)" }
    , @($value.Substring(0, [Math]::Min(600, $value.Length)), [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height, $kind)
}

$ocr = $null
try {
    [void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
    [void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
    [void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
    $ocr = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
    $asTask = [WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    } | Select-Object -First 1
} catch { }

function Wait-For($operation, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
    [void]$task.Wait(8000)
    $task.Result
}

function Get-Words($path) {
    if (-not $ocr) { return }
    $file = Wait-For ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
    $stream = Wait-For ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    try {
        $decoder = Wait-For ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $picture = Wait-For ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $result = Wait-For ($ocr.RecognizeAsync($picture)) ([Windows.Media.Ocr.OcrResult])
    } finally { $stream.Dispose() }
    $n = 0
    foreach ($line in $result.Lines) {
        foreach ($word in $line.Words) {
            $r = $word.BoundingRect
            , @($word.Text, [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height, $n)
        }
        $n++
    }
}

[Console]::Out.WriteLine('{"ready": true}')
while ($null -ne ($line = [Console]::In.ReadLine())) {
    try {
        $ask = $line | ConvertFrom-Json
        if ($ask.op -eq 'names') { $items = @(Get-Names $ask.window) }
        elseif ($ask.op -eq 'focus') { $items = @(Get-Focus) }
        else { $items = @(Get-Words $ask.picture) }
        $answer = @{ items = $items }
    } catch {
        $answer = @{ items = @(); error = "$_" }
    }
    [Console]::Out.WriteLine(($answer | ConvertTo-Json -Compress -Depth 4))
}
