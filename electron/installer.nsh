; GenBox NSIS hooks.
;
; The bundled OpenTake host is a Tauri (WebView2) application. Windows 11 and
; up-to-date Windows 10 ship the Evergreen WebView2 runtime, so this only adds
; the runtime when it is genuinely missing.

!macro genboxInstallWebView2
  StrCpy $0 ""
  ReadRegStr $0 HKLM "SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${If} $0 == ""
    ReadRegStr $0 HKLM "SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${EndIf}
  ${If} $0 == ""
    ReadRegStr $0 HKCU "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${EndIf}
  ${If} $0 == ""
    StrCpy $1 "$INSTDIR\resources\webview2\MicrosoftEdgeWebview2Setup.exe"
    ${If} ${FileExists} "$1"
      DetailPrint "Installing Microsoft Edge WebView2 runtime..."
      ExecWait '"$1" /silent /install'
      DetailPrint "WebView2 runtime installer finished."
    ${Else}
      DetailPrint "WebView2 runtime is missing and no installer was bundled."
    ${EndIf}
  ${EndIf}
!macroend

!macro customInstall
  !insertmacro genboxInstallWebView2
!macroend