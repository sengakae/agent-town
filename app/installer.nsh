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

!macro NSIS_HOOK_PREINSTALL
  !insertmacro REMOVE_SERVER
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro REMOVE_SERVER
!macroend
