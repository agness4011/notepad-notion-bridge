param([Parameter(Mandatory=$true)][long]$WindowHandle, [ValidateSet("selection","document")][string]$Mode="selection")
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
try {
  $window = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$WindowHandle)
  $processId = $window.Current.ProcessId
  $focus = [System.Windows.Automation.AutomationElement]::FocusedElement
  if ($null -eq $focus -or $focus.Current.ProcessId -ne $processId) { throw "focus_changed" }
  $pattern = $null
  $node = $focus
  # Only an editable document/text control is eligible, not another app or title bar.
  for ($i=0; $i -lt 5 -and $null -ne $node; $i++) {
    if ($node.Current.ProcessId -ne $processId) { break }
    $kind = $node.Current.ControlType
    if (($kind -eq [System.Windows.Automation.ControlType]::Document -or $kind -eq [System.Windows.Automation.ControlType]::Edit) -and
        $node.TryGetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern,[ref]$pattern)) { break }
    $pattern = $null
    $node = [System.Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($node)
  }
  if ($null -eq $pattern) { throw "editor_not_focused" }
  if ($Mode -eq "document") { $value = $pattern.DocumentRange.GetText(-1) }
  else {
    $parts = @($pattern.GetSelection() | ForEach-Object { $_.GetText(-1) })
    $value = $parts -join "`n"
  }
  if ([string]::IsNullOrWhiteSpace($value)) { throw "empty_selection" }
  [Console]::Write($value)
} catch {
  [Console]::Error.Write("notepad_text_unavailable")
  exit 2
}
