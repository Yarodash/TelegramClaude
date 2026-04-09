#Requires AutoHotkey v2.0
#SingleInstance Off

; ===========================================================================
; console_bridge.ahk — Telegram-Claude-Code Bridge
; Modes: list | paste <number> <text> | screen <number>
; ===========================================================================

; Make this process DPI-aware so WinGetPos returns real pixel coordinates
DllCall("SetProcessDPIAware")

; ---------------------------------------------------------------------------
; Entry point
; ---------------------------------------------------------------------------
mode := (A_Args.Length >= 1) ? A_Args[1] : ""

if (mode = "list") {
    DoList()
} else if (mode = "paste") {
    DoPaste()
} else if (mode = "screen") {
    DoScreen()
} else if (mode = "settitle") {
    DoSetTitle()
} else if (mode = "close") {
    DoClose()
} else {
    FileAppend("Usage: console_bridge.ahk list | paste <number> <text> | screen <number> | settitle <number> <title>`n", "*")
    ExitApp(1)
}

; ===========================================================================
; Shared: enumerate console/terminal windows
; Returns array of objects: {number, title, hwnd}
; ===========================================================================
GetWindowList() {
    results := []
    number  := 0

    ; Collect all matching HWNDs
    hwnds := []

    ; Windows Terminal
    termHwnds := WinGetList("ahk_class CASCADIA_HOSTING_WINDOW_CLASS")
    for hwnd in termHwnds
        hwnds.Push(Integer(hwnd))

    ; Classic console windows (cmd / PowerShell)
    consoleHwnds := WinGetList("ahk_class ConsoleWindowClass")
    for hwnd in consoleHwnds
        hwnds.Push(Integer(hwnd))

    ; Sort by hwnd value for stable ordering (z-order changes on activation)
    n := hwnds.Length
    Loop n - 1 {
        i := A_Index
        Loop n - i {
            j := A_Index
            if (hwnds[j] > hwnds[j + 1]) {
                tmp := hwnds[j]
                hwnds[j] := hwnds[j + 1]
                hwnds[j + 1] := tmp
            }
        }
    }

    for hwnd in hwnds {
        title := WinGetTitle("ahk_id " hwnd)
        if (title = "")
            continue
        number++
        results.Push({number: number, title: title, hwnd: hwnd})
    }

    return results
}

; ===========================================================================
; Mode 1: list
; ===========================================================================
DoList() {
    windows := GetWindowList()
    json := "["
    first := true
    for win in windows {
        if (!first)
            json .= ","
        first := false
        ; Escape special characters in title for JSON
        t := win.title
        t := StrReplace(t, "\", "\\")
        t := StrReplace(t, '"', '\"')
        t := StrReplace(t, "`n", "\n")
        t := StrReplace(t, "`r", "\r")
        t := StrReplace(t, "`t", "\t")
        json .= '{"number":' win.number ',"title":"' t '","hwnd":' win.hwnd '}'
    }
    json .= "]"
    FileAppend(json . "`n", "*")
    ExitApp(0)
}

; ===========================================================================
; Mode 2: paste <number> <text>
; ===========================================================================
DoPaste() {
    if (A_Args.Length < 3) {
        FileAppend("ERROR: paste requires <number> <text>`n", "*")
        ExitApp(1)
    }

    targetNum := Integer(A_Args[2])

    ; Join all remaining args (index 3+) with spaces in case the shell
    ; split the quoted string.  Usually A_Args[3] already has the full text
    ; when called from Python with a single quoted argument.
    text := A_Args[3]
    if (A_Args.Length > 3) {
        idx := 4
        while (idx <= A_Args.Length) {
            text .= " " . A_Args[idx]
            idx++
        }
    }

    windows := GetWindowList()
    targetHwnd := 0
    for win in windows {
        if (win.number = targetNum) {
            targetHwnd := win.hwnd
            break
        }
    }

    if (targetHwnd = 0) {
        FileAppend("ERROR: window number " targetNum " not found`n", "*")
        ExitApp(1)
    }

    ; Save old clipboard
    oldClip := ClipboardAll()

    ; Set new clipboard content
    A_Clipboard := text

    ; Wait up to 2 s for clipboard to be ready
    if (!ClipWait(2)) {
        FileAppend("ERROR: ClipWait timed out`n", "*")
        ExitApp(1)
    }

    ; Activate window and paste
    WinActivate("ahk_id " targetHwnd)
    WinWaitActive("ahk_id " targetHwnd, , 5)
    Sleep(100)

    Send("^v")
    Sleep(150)
    Send("{Enter}")
    Sleep(500)
    Send("{Enter}")
    Sleep(500)
    Send("{Enter}")
    Sleep(100)

    ; Restore clipboard (ClipboardAll object)
    A_Clipboard := oldClip
    oldClip := ""

    FileAppend("OK`n", "*")
    ExitApp(0)
}

; ===========================================================================
; Mode 3: screen <number>
; ===========================================================================
DoScreen() {
    if (A_Args.Length < 2) {
        FileAppend("ERROR: screen requires <number>`n", "*")
        ExitApp(1)
    }

    targetNum := Integer(A_Args[2])
    windows   := GetWindowList()
    targetHwnd := 0
    for win in windows {
        if (win.number = targetNum) {
            targetHwnd := win.hwnd
            break
        }
    }

    if (targetHwnd = 0) {
        FileAppend("ERROR: window number " targetNum " not found`n", "*")
        ExitApp(1)
    }

    ; Activate and wait so the window is visible / not minimised
    if (WinGetMinMax("ahk_id " targetHwnd) = -1)
        WinRestore("ahk_id " targetHwnd)
    WinActivate("ahk_id " targetHwnd)
    WinWaitActive("ahk_id " targetHwnd, , 5)
    Sleep(200)

    ; Get window position and size
    WinGetPos(&wx, &wy, &ww, &wh, "ahk_id " targetHwnd)
    if (ww <= 0 || wh <= 0) {
        FileAppend("ERROR: window has zero size`n", "*")
        ExitApp(1)
    }

    ; ---------------------------------------------------------------------------
    ; GDI+ screenshot via BitBlt from screen DC
    ; ---------------------------------------------------------------------------

    ; Load GDI+
    if !DllCall("LoadLibrary", "Str", "gdiplus", "Ptr")
    {
        FileAppend("ERROR: Could not load gdiplus.dll`n", "*")
        ExitApp(1)
    }

    ; GdiplusStartupInput structure (64-bit):
    ;   UINT32  GdiplusVersion       offset 0  (4 bytes + 4 padding)
    ;   Ptr     DebugEventCallback   offset 8  (8 bytes)
    ;   BOOL    SuppressBackground   offset 16 (4 bytes + 4 padding)
    ;   BOOL    SuppressExternalCodecs offset 24 (4 bytes + 4 padding)
    ; Total: 32 bytes on 64-bit to be safe
    si := Buffer(32, 0)
    NumPut("UInt", 1, si, 0)   ; GdiplusVersion = 1
    token := 0
    status := DllCall("gdiplus\GdiplusStartup"
        , "Ptr*", &token
        , "Ptr",  si
        , "Ptr",  0
        , "Int")
    if (status != 0) {
        FileAppend("ERROR: GdiplusStartup failed, status=" status "`n", "*")
        ExitApp(1)
    }

    ; Get screen DC
    hScreenDC := DllCall("GetDC", "Ptr", 0, "Ptr")

    ; Create compatible DC and bitmap
    hMemDC  := DllCall("CreateCompatibleDC", "Ptr", hScreenDC, "Ptr")
    hBitmap := DllCall("CreateCompatibleBitmap", "Ptr", hScreenDC, "Int", ww, "Int", wh, "Ptr")
    hOld    := DllCall("SelectObject", "Ptr", hMemDC, "Ptr", hBitmap, "Ptr")

    ; BitBlt from screen (gdi32)
    DllCall("gdi32\BitBlt"
        , "Ptr", hMemDC
        , "Int", 0, "Int", 0
        , "Int", ww, "Int", wh
        , "Ptr", hScreenDC
        , "Int", wx, "Int", wy
        , "UInt", 0x00CC0020   ; SRCCOPY
        , "Int")

    ; Release screen DC
    DllCall("ReleaseDC", "Ptr", 0, "Ptr", hScreenDC)

    ; Build output path
    tmpDir  := EnvGet("TEMP")
    outPath := tmpDir . "\console_screen_" . targetNum . ".png"

    ; Create GDI+ Bitmap from HBITMAP
    pBitmap := 0
    DllCall("gdiplus\GdipCreateBitmapFromHBITMAP"
        , "Ptr",  hBitmap
        , "Ptr",  0
        , "Ptr*", &pBitmap)

    ; Get PNG encoder CLSID
    clsid := Buffer(16, 0)
    GetEncoderClsid("image/png", clsid)

    ; Save to file
    saveStatus := DllCall("gdiplus\GdipSaveImageToFile"
        , "Ptr", pBitmap
        , "WStr", outPath
        , "Ptr", clsid
        , "Ptr", 0
        , "Int")

    ; Cleanup GDI+
    DllCall("gdiplus\GdipDisposeImage", "Ptr", pBitmap)

    ; Shutdown GDI+
    DllCall("gdiplus\GdiplusShutdown", "Ptr", token)

    ; Cleanup GDI objects
    DllCall("SelectObject", "Ptr", hMemDC, "Ptr", hOld)
    DllCall("DeleteObject", "Ptr", hBitmap)
    DllCall("DeleteDC",     "Ptr", hMemDC)

    if (saveStatus != 0) {
        FileAppend("ERROR: GdipSaveImageToFile failed, status=" saveStatus "`n", "*")
        ExitApp(1)
    }

    FileAppend(outPath . "`n", "*")
    ExitApp(0)
}

; ===========================================================================
; Mode 5: close <number>
; ===========================================================================
DoClose() {
    if (A_Args.Length < 2) {
        FileAppend("ERROR: close requires <number>`n", "*")
        ExitApp(1)
    }
    targetNum := Integer(A_Args[2])
    windows := GetWindowList()
    for win in windows {
        if (win.number = targetNum) {
            WinClose("ahk_id " win.hwnd)
            FileAppend("OK`n", "*")
            ExitApp(0)
        }
    }
    FileAppend("ERROR: window number " targetNum " not found`n", "*")
    ExitApp(1)
}

; ===========================================================================
; Mode 4: settitle <number> <title>
; ===========================================================================
DoSetTitle() {
    if (A_Args.Length < 3) {
        FileAppend("ERROR: settitle requires <number> <title>`n", "*")
        ExitApp(1)
    }
    targetNum := Integer(A_Args[2])
    title := A_Args[3]
    if (A_Args.Length > 3) {
        idx := 4
        while (idx <= A_Args.Length) {
            title .= " " . A_Args[idx]
            idx++
        }
    }
    windows := GetWindowList()
    for win in windows {
        if (win.number = targetNum) {
            WinSetTitle(title, "ahk_id " win.hwnd)
            FileAppend("OK`n", "*")
            ExitApp(0)
        }
    }
    FileAppend("ERROR: window number " targetNum " not found`n", "*")
    ExitApp(1)
}

; ===========================================================================
; Helper: find PNG encoder CLSID and write it into a Buffer
; ===========================================================================
GetEncoderClsid(mimeType, clsidBuf) {
    ; Get number of encoders and size of array
    numEncoders := 0
    arraySize   := 0
    DllCall("gdiplus\GdipGetImageEncodersSize"
        , "UInt*", &numEncoders
        , "UInt*", &arraySize)

    if (numEncoders = 0 || arraySize = 0)
        return -1

    encoders := Buffer(arraySize, 0)
    DllCall("gdiplus\GdipGetImageEncoders"
        , "UInt", numEncoders
        , "UInt", arraySize
        , "Ptr",  encoders)

    ; Each ImageCodecInfo is 76 bytes on 32-bit, but on 64-bit it is larger
    ; due to pointer fields.  We must walk by the actual structure size.
    ; Structure (64-bit, all pointers are 8 bytes):
    ;   CLSID   Clsid;            16 bytes   offset  0
    ;   GUID    FormatID;         16 bytes   offset 16
    ;   WCHAR  *CodecName;         8 bytes   offset 32
    ;   WCHAR  *DllName;           8 bytes   offset 40
    ;   WCHAR  *FormatDescription; 8 bytes   offset 48
    ;   WCHAR  *FilenameExtension; 8 bytes   offset 56
    ;   WCHAR  *MimeType;          8 bytes   offset 64
    ;   DWORD   Flags;             4 bytes   offset 72
    ;   DWORD   Version;           4 bytes   offset 76
    ;   DWORD   SigCount;          4 bytes   offset 80
    ;   DWORD   SigSize;           4 bytes   offset 84
    ;   BYTE   *SigPattern;        8 bytes   offset 88
    ;   BYTE   *SigMask;           8 bytes   offset 96
    ; Total: 104 bytes on 64-bit
    codecSize := 104   ; 64-bit

    Loop numEncoders {
        encoderIdx := A_Index
        offset   := (encoderIdx - 1) * codecSize
        mimePtr  := NumGet(encoders, offset + 64, "Ptr")
        mimeStr  := StrGet(mimePtr, "UTF-16")
        if (mimeStr = mimeType) {
            ; Copy the 16-byte CLSID from offset 0 of this codec entry
            Loop 16
                NumPut("UChar", NumGet(encoders, offset + A_Index - 1, "UChar"), clsidBuf, A_Index - 1)
            return encoderIdx - 1
        }
    }
    return -1
}
