"""In-application UI Automation (Windows UIA) actions.

Lets AI agents inspect and interact with native UI controls inside any
Windows application (Win32, WPF, UWP, Electron/VS Code, Chrome/Edge,
Office, File Explorer, Settings, etc.) — buttons, inputs, checkboxes,
tabs, menus, list/tree items, sliders, and links.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import pyautogui

from handson.actions import clipboard, keyboard, mouse


def _require_windows() -> None:
    if sys.platform != "win32":
        raise RuntimeError("UI Automation is only supported on Windows")


_PS_INSPECT = r"""
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

$winTitle = $env:HANDSON_UIA_WINDOW
$query = $env:HANDSON_UIA_QUERY
$ctlFilter = $env:HANDSON_UIA_TYPE
$maxDepth = [int]$env:HANDSON_UIA_DEPTH
$limit = [int]$env:HANDSON_UIA_LIMIT

$root = [System.Windows.Automation.AutomationElement]::RootElement
$targetWin = $null

if ([string]::IsNullOrWhiteSpace($winTitle)) {
    Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32Fg {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
}
"@
    $hwnd = [Win32Fg]::GetForegroundWindow()
    if ($hwnd -ne [IntPtr]::Zero) {
        $targetWin = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
    }
} else {
    $wins = $root.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)
    foreach ($w in $wins) {
        $n = $w.Current.Name
        if ($n -and $n.IndexOf($winTitle, [System.StringComparison]::OrdinalIgnoreCase) -ge 0) {
            $targetWin = $w
            break
        }
    }
}

if ($null -eq $targetWin) {
    @{ error = "Target window not found"; window = $null; elements = @() } | ConvertTo-Json -Depth 4
    exit 0
}

$results = New-Object System.Collections.ArrayList
$walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker

function Visit($el, $depth) {
    if ($results.Count -ge $limit) { return }
    if ($depth -gt $maxDepth) { return }

    try {
        $cur = $el.Current
    } catch {
        return
    }

    if (-not $cur.IsOffscreen) {
        $rect = $cur.BoundingRectangle
        if ($rect.Width -gt 0 -and $rect.Height -gt 0 -and -not [double]::IsInfinity($rect.Width)) {
            $ctype = $cur.ControlType.ProgrammaticName -replace '^ControlType\.', ''
            $name = if ($cur.Name) { $cur.Name } else { "" }
            $aid = if ($cur.AutomationId) { $cur.AutomationId } else { "" }

            $typeOk = [string]::IsNullOrWhiteSpace($ctlFilter) -or ($ctype.Equals($ctlFilter, [System.StringComparison]::OrdinalIgnoreCase))
            $queryOk = [string]::IsNullOrWhiteSpace($query) -or (
                ($name.IndexOf($query, [System.StringComparison]::OrdinalIgnoreCase) -ge 0) -or
                ($aid.IndexOf($query, [System.StringComparison]::OrdinalIgnoreCase) -ge 0)
            )

            if ($typeOk -and $queryOk -and ($depth -gt 0)) {
                $item = [ordered]@{
                    name = $name
                    control_type = $ctype
                    automation_id = $aid
                    left = [int][Math]::Round($rect.Left)
                    top = [int][Math]::Round($rect.Top)
                    width = [int][Math]::Round($rect.Width)
                    height = [int][Math]::Round($rect.Height)
                    x = [int][Math]::Round($rect.Left + $rect.Width / 2.0)
                    y = [int][Math]::Round($rect.Top + $rect.Height / 2.0)
                    enabled = [bool]$cur.IsEnabled
                }
                try {
                    $vp = $null
                    if ($el.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$vp)) {
                        $val = $vp.Current.Value
                        if ($null -ne $val) { $item["value"] = $val.Substring(0, [Math]::Min(200, $val.Length)) }
                    }
                } catch {}
                try {
                    $tp = $null
                    if ($el.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern, [ref]$tp)) {
                        $item["toggle_state"] = $tp.Current.ToggleState.ToString()
                    }
                } catch {}
                try {
                    $sp = $null
                    if ($el.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$sp)) {
                        $item["selected"] = [bool]$sp.Current.IsSelected
                    }
                } catch {}
                [void]$results.Add($item)
            }
        }
    }

    if ($depth -lt $maxDepth -and $results.Count -lt $limit) {
        try {
            $child = $walker.GetFirstChild($el)
            while ($null -ne $child -and $results.Count -lt $limit) {
                Visit $child ($depth + 1)
                $child = $walker.GetNextSibling($child)
            }
        } catch {}
    }
}

Visit $targetWin 0
@{
    window = $targetWin.Current.Name
    count = $results.Count
    elements = $results
} | ConvertTo-Json -Depth 5
"""


def _run_uia(
    window_title: str | None = None,
    query: str | None = None,
    control_type: str | None = None,
    max_depth: int = 4,
    limit: int = 80,
) -> dict:
    _require_windows()
    env = os.environ.copy()
    env["HANDSON_UIA_WINDOW"] = window_title or ""
    env["HANDSON_UIA_QUERY"] = query or ""
    env["HANDSON_UIA_TYPE"] = control_type or ""
    env["HANDSON_UIA_DEPTH"] = str(max(1, min(int(max_depth), 12)))
    env["HANDSON_UIA_LIMIT"] = str(max(1, min(int(limit), 300)))

    import base64

    encoded = base64.b64encode(_PS_INSPECT.encode("utf-16-le")).decode("ascii")
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-EncodedCommand", encoded],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=15,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"UI Automation exited with {proc.returncode}")
    raw = proc.stdout.strip()
    if not raw:
        return {"window": None, "count": 0, "elements": []}
    data = json.loads(raw)
    if data.get("error"):
        raise ValueError(data["error"])
    elements = data.get("elements") or []
    if isinstance(elements, dict):
        elements = [elements]
    return {
        "window": data.get("window"),
        "count": len(elements),
        "elements": elements,
    }


def ui_tree(
    window_title: str | None = None,
    max_depth: int = 4,
    control_type: str | None = None,
    limit: int = 80,
) -> dict:
    """Inspect visible UI controls inside the active or named application window."""
    return _run_uia(
        window_title=window_title,
        control_type=control_type,
        max_depth=max_depth,
        limit=limit,
    )


def ui_find(
    query: str,
    window_title: str | None = None,
    control_type: str | None = None,
    max_depth: int = 6,
    limit: int = 20,
) -> dict:
    """Find UI controls inside an application by name or automation_id."""
    if not query or not query.strip():
        raise ValueError("query must be non-empty")
    return _run_uia(
        window_title=window_title,
        query=query.strip(),
        control_type=control_type,
        max_depth=max_depth,
        limit=limit,
    )


def ui_click(
    query: str,
    window_title: str | None = None,
    control_type: str | None = None,
    button: str = "left",
    clicks: int = 1,
    index: int = 0,
    max_depth: int = 6,
) -> dict:
    """Find a UI control inside an application and click its center."""
    res = ui_find(
        query=query,
        window_title=window_title,
        control_type=control_type,
        max_depth=max_depth,
        limit=max(20, index + 5),
    )
    elements = res["elements"]
    if not elements:
        raise ValueError(f"No UI element matching '{query}' found in window '{res.get('window')}'")
    idx = max(0, min(int(index), len(elements) - 1))
    target = elements[idx]
    click_res = mouse.mouse_click(button=button, clicks=clicks, x=target["x"], y=target["y"])
    return {
        "window": res.get("window"),
        "element": target,
        **click_res,
    }


def ui_set_value(
    query: str,
    text: str,
    window_title: str | None = None,
    control_type: str | None = None,
    clear_first: bool = True,
    index: int = 0,
    max_depth: int = 6,
) -> dict:
    """Focus a UI input field inside an application and enter text."""
    res = ui_find(
        query=query,
        window_title=window_title,
        control_type=control_type,
        max_depth=max_depth,
        limit=max(20, index + 5),
    )
    elements = res["elements"]
    if not elements:
        raise ValueError(f"No UI input matching '{query}' found in window '{res.get('window')}'")
    idx = max(0, min(int(index), len(elements) - 1))
    target = elements[idx]

    mouse.mouse_click(x=target["x"], y=target["y"])
    time.sleep(0.08)
    if clear_first:
        keyboard.hotkey(["ctrl", "a"])
        time.sleep(0.04)
        pyautogui.press("backspace")
        time.sleep(0.04)
    pasted = clipboard.paste_text(text=text, restore_clipboard=True)
    return {
        "window": res.get("window"),
        "element": target,
        "text_length": len(text),
        "pasted": pasted,
    }
