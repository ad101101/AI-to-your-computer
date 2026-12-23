# Sets up CPU temperature reading on Windows. Steward runs this once, as administrator, after you
# click Yes on Windows' own "allow this app to make changes?" box. See cputemp.py.
#
# It puts everything in C:\Program Files\Steward CPU Temperature:
#   - LibreHardwareMonitor's sensor library (free, open source), which knows how to read the CPU
#   - a tiny reader program, made right here from the code below, that writes the temperature to reading.txt
# It also installs PawnIO, the signed driver the library needs, and a scheduled task so Steward can run
# the reader later without asking you again. Nothing keeps running in between.
#
# Both downloads are exact versions, and are thrown away if their fingerprints don't match.
param([string]$ForUser)

$ErrorActionPreference = "Stop"
$env:PSModulePath = "$PSHOME\Modules"  # only Windows' own commands, never ones from other folders
$ProgressPreference = "SilentlyContinue"  # the progress bar makes downloads very slow
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$LibUrl = "https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases/download/v0.9.6/LibreHardwareMonitor.zip"
$LibHash = "086D9F1B5A99E643EDC2CFAAAC16051685B551E4C5AC0B32A57C58C0E529C001"
$DriverUrl = "https://github.com/namazso/PawnIO.Setup/releases/download/2.2.0/PawnIO_setup.exe"
$DriverHash = "1F519A22E47187F70A1379A48CA604981C4FCF694F4E65B734AAA74A9FBA3032"
$TaskName = "Steward CPU Temperature"

$programs = if ($env:ProgramW6432) { $env:ProgramW6432 } else { $env:ProgramFiles }
$home_ = Join-Path $programs "Steward CPU Temperature"

$Reader = @'
using System;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;
using LibreHardwareMonitor.Hardware;

public static class StewardCpuReader
{
    static void Add(IHardware hardware, StringBuilder lines)
    {
        foreach (ISensor s in hardware.Sensors)
            if (s.SensorType == SensorType.Temperature && s.Value.HasValue)
                lines.Append(s.Name + "|" + s.Value.Value.ToString(CultureInfo.InvariantCulture) + "\n");
        foreach (IHardware part in hardware.SubHardware) { part.Update(); Add(part, lines); }
    }

    public static void Main()
    {
        StringBuilder lines = new StringBuilder();
        try
        {
            Computer computer = new Computer();
            computer.IsCpuEnabled = true;
            computer.Open();
            for (int i = 0; i < 3; i++)
            {
                if (i > 0) Thread.Sleep(400);
                lines.Clear();
                foreach (IHardware hardware in computer.Hardware) { hardware.Update(); Add(hardware, lines); }
            }
            computer.Close();
        }
        catch (Exception e) { lines.Append("error|" + e.GetType().Name + " " + e.Message.Replace("\n", " ") + "\n"); }

        // The first line is different every time, so Steward knows it's a new reading. "end" means it's complete.
        string file = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "reading.txt");
        File.WriteAllText(file, DateTime.UtcNow.Ticks + "\n" + lines + "end\n");
    }
}
'@

function Get-Checked($url, $hash, $file) {
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $file
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash -ne $hash) {
        Remove-Item -LiteralPath $file -Force
        throw "The download from $url isn't the file I expected, so I deleted it."
    }
}

# A standard Windows account borrows someone else's administrator password. The reader has to run as
# administrator from the account Steward is used in, so that can't work.
$me = [Security.Principal.WindowsIdentity]::GetCurrent().Name
if ($ForUser -and $me -ne $ForUser) { exit 5 }

try {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $TaskName
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    }
    if (Test-Path -LiteralPath $home_) { Remove-Item -LiteralPath $home_ -Recurse -Force }
    New-Item -ItemType Directory -Path $home_ | Out-Null

    # 1. The sensor library
    $zip = Join-Path $home_ "download.zip"
    Get-Checked $LibUrl $LibHash $zip
    Expand-Archive -LiteralPath $zip -DestinationPath $home_ -Force
    Remove-Item -LiteralPath $zip -Force

    # 2. The driver, unless a good one is already there
    $restart = $false
    $installed = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\PawnIO" -ErrorAction SilentlyContinue
    if (-not $installed -or [version]$installed.DisplayVersion -lt [version]"2.0.0.0") {
        $driver = Join-Path $home_ "PawnIO_setup.exe"
        Get-Checked $DriverUrl $DriverHash $driver
        $p = Start-Process -FilePath $driver -ArgumentList "-install", "-silent" -PassThru -Wait
        if ($p.ExitCode -eq 3010) { $restart = $true }
        elseif ($p.ExitCode -ne 0) { throw "The PawnIO driver didn't install (code $($p.ExitCode))." }
        Remove-Item -LiteralPath $driver -Force
    }

    # 3. The reader
    $exe = Join-Path $home_ "StewardCpuReader.exe"
    Add-Type -TypeDefinition $Reader -ReferencedAssemblies (Join-Path $home_ "LibreHardwareMonitorLib.dll") `
        -OutputAssembly $exe -OutputType WindowsApplication
    Copy-Item -LiteralPath (Join-Path $home_ "LibreHardwareMonitor.exe.config") -Destination "$exe.config"

    # 4. The task that lets Steward run the reader without asking again
    $action = New-ScheduledTaskAction -Execute "`"$exe`"" -WorkingDirectory $home_
    $principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $TaskName -Action $action -Principal $principal -Settings $settings `
        -Description "Reads the CPU temperature for Steward, when you ask him and for his heat warnings." | Out-Null

    if ($restart) { exit 10 }
    exit 0
}
catch {
    try { "$_" | Set-Content -LiteralPath (Join-Path $home_ "problem.txt") -Encoding UTF8 } catch { }
    exit 1
}
