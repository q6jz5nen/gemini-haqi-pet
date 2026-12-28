Option Explicit

Dim fso, sh, pyw, scriptPath, cmdLine, launchError, launchMessage
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

scriptPath = fso.BuildPath(fso.GetParentFolderName(WScript.ScriptFullName), "pet.py")
If Not fso.FileExists(scriptPath) Then Fail "Missing script: " & scriptPath

pyw = fso.BuildPath(sh.SpecialFolders("AppData"), "uv\python\cpython-3.15.1-windows-x86_64-none\pythonw.exe")
If Not fso.FileExists(pyw) Then pyw = FindPythonw()
If pyw = "" Then Fail "pythonw.exe not found in the uv installation or PATH."

cmdLine = """" & pyw & """ """ & scriptPath & """"
' Run expands environment variables even inside quotes.
If sh.ExpandEnvironmentStrings(cmdLine) <> cmdLine Then Fail "Cannot launch from a path that expands an environment variable."
On Error Resume Next
sh.Run cmdLine, 0, False
launchError = Err.Number
launchMessage = Err.Description
On Error GoTo 0
If launchError <> 0 Then Fail "Could not launch: " & pyw & vbCrLf & launchMessage

Function FindPythonw()
    Dim folder, candidate
    FindPythonw = ""
    For Each folder In Split(sh.ExpandEnvironmentStrings("%PATH%"), ";")
        folder = Replace(Trim(Replace(folder, """", "")), "/", "\")
        If Mid(folder, 2, 2) = ":\" Or Left(folder, 2) = "\\" Then
            candidate = fso.BuildPath(folder, "pythonw.exe")
            If fso.FileExists(candidate) Then
                FindPythonw = candidate
                Exit Function
            End If
        End If
    Next
End Function

Sub Fail(message)
    WScript.Echo message
    WScript.Quit 1
End Sub
