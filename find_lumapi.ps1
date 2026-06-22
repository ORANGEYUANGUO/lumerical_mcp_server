$resultFile = "E:\Ph.D_Folder\PECVD-Ge\codex_agent\lumapi_path.txt"
$ansysDirs = @(
    "C:\Users\Guosj_\AppData\Roaming\Ansys",
    "C:\Users\Guosj_\AppData\Local\Lumerical"
)
$results = @()
foreach ($dir in $ansysDirs) {
    $results += "=== $dir ==="
    try {
        $items = Get-ChildItem $dir -Recurse -Depth 3 -ErrorAction Stop | Select-Object -First 50 FullName
        $results += $items.FullName
    } catch {
        $results += "ACCESS DENIED or ERROR: $_"
    }
}
$results -join "`n" | Set-Content $resultFile
