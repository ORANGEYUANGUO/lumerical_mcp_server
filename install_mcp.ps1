$python = "C:\Users\Guosj_\AppData\Local\Programs\Python\Python311\python.exe"
$resultFile = "E:\Ph.D_Folder\PECVD-Ge\codex_agent\pip_result.txt"
& $python --version 2>&1 | Out-File $resultFile -Encoding utf8
& $python -c "print('hello')" 2>&1 | Add-Content $resultFile
& $python -m pip --version 2>&1 | Add-Content $resultFile
