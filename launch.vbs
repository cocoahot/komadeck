Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
exePath = baseDir & "\dist\KomaDeck\KomaDeck.exe"
shell.CurrentDirectory = baseDir & "\dist\KomaDeck"
shell.Run """" & exePath & """", 0, False
