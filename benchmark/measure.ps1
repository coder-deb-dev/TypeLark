# Measures startup time, memory and idle processor use of a NotchType build.
#   powershell -File benchmark\measure.ps1 -Exe target\release\notchtype.exe
# Uses a throwaway settings folder, so your own settings are not touched.
param([Parameter(Mandatory)][string]$Exe, [int]$Starts = 5, [int]$IdleSeconds = 20)

Add-Type @'
using System; using System.Text; using System.Runtime.InteropServices;
public static class Win {
    delegate bool Visit(IntPtr w, IntPtr p);
    [DllImport("user32.dll")] static extern bool EnumWindows(Visit v, IntPtr p);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr w);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr w, out uint pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr w, StringBuilder s, int n);
    public static bool Shows(uint pid) {
        bool found = false;
        EnumWindows((w, p) => {
            uint owner; GetWindowThreadProcessId(w, out owner);
            if (owner == pid && IsWindowVisible(w)) {
                var s = new StringBuilder(64); GetWindowText(w, s, 64);
                if (s.ToString() == "NotchType") found = true;
            }
            return !found;
        }, IntPtr.Zero);
        return found;
    }
}
'@

$data = Join-Path ([IO.Path]::GetTempPath()) "notchtype-bench-$PID"
New-Item -ItemType Directory $data | Out-Null
'{"welcomed":true}' | Set-Content (Join-Path $data 'config.json') -Encoding ascii
$env:NOTCHTYPE_DIR = $data
$path = (Resolve-Path $Exe).Path
try {
    $times = foreach ($i in 1..$Starts) {
        $clock = [Diagnostics.Stopwatch]::StartNew()
        $app = Start-Process $path -PassThru
        while (-not [Win]::Shows($app.Id) -and $clock.Elapsed.TotalSeconds -lt 20) { Start-Sleep -Milliseconds 2 }
        '{0:N2}' -f $clock.Elapsed.TotalSeconds
        if ($i -lt $Starts) { Start-Sleep -Milliseconds 500; $app.Kill(); $app.WaitForExit() }
    }
    Start-Sleep 4
    $app.Refresh()
    $before = $app.TotalProcessorTime.TotalSeconds
    Start-Sleep $IdleSeconds
    $app.Refresh()
    $cpu = ($app.TotalProcessorTime.TotalSeconds - $before) / $IdleSeconds * 100
    "Startup (s):          $($times -join ', ')"
    "Idle CPU (one core):  {0:N2}%" -f $cpu
    "Memory, private:      {0:N1} MB" -f ($app.PrivateMemorySize64 / 1MB)
    "Memory, total:        {0:N1} MB" -f ($app.WorkingSet64 / 1MB)
    "Program size:         {0:N1} MB" -f ((Get-Item $path).Length / 1MB)
}
finally {
    if ($app -and -not $app.HasExited) { $app.Kill(); $app.WaitForExit() }
    Remove-Item $data -Recurse -Force
}
