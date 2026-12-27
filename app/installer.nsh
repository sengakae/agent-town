; Added to Tauri's own installer. Chats and the Builder's files are in other folders and are never touched.

; Clears the old server, so an update cannot mix old and new files. It stops a few seconds after the app does,
; and Windows keeps its files locked until then.
!macro REMOVE_SERVER
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  ${For} $R0 1 40
    RMDir /r "$INSTDIR\town-server"
    ${IfNot} ${FileExists} "$INSTDIR\town-server\*.*"
      ${ExitFor}
    ${EndIf}
    Sleep 250
  ${Next}
!macroend

; Until 0.5.0 the app was called Agent town. Windows takes a new name for another app, so the old one has to go.
!define OLD_UNINSTALL "${WINDOWSUNINSTKEY}\Agent town"
Var OldFolder

!macro NSIS_HOOK_PREINSTALL
  !insertmacro REMOVE_SERVER
  ReadRegStr $OldFolder SHCTX "${OLD_UNINSTALL}" "UninstallString"
  ${If} $OldFolder != ""
    StrCpy $OldFolder $OldFolder -1 1 ; without its quotes
    ${GetParent} $OldFolder $OldFolder
    !insertmacro CheckIfAppIsRunning "$OldFolder\agent-town.exe" "Agent town"
  ${EndIf}
!macroend

!macro NSIS_HOOK_POSTINSTALL
  ${If} $OldFolder != ""
    StrCpy $UpdateMode 0 ; updates make no shortcuts, but here the old ones are about to go
    Call CreateOrUpdateStartMenuShortcut
    ${If} ${FileExists} "$DESKTOP\Agent town.lnk"
      Call CreateOrUpdateDesktopShortcut
    ${EndIf}
    ExecWait '"$OldFolder\uninstall.exe" /S _?=$OldFolder' ; run from there, so that this waits for it
    Delete "$OldFolder\uninstall.exe"
    RMDir "$OldFolder"
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro REMOVE_SERVER
!macroend
