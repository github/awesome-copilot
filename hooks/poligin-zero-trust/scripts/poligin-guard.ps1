# Poligin Zero-Trust PreToolUse Hook for GitHub Copilot (Windows PowerShell)
# Website: https://www.poligin.com | GitHub: https://github.com/poligin
$ErrorActionPreference = "Stop"

$GatewayUrl = if ($env:POLIGIN_GATEWAY_URL) { $env:POLIGIN_GATEWAY_URL.TrimEnd('/') } else { "http://localhost:8080" }
$Tenant = if ($env:POLIGIN_TENANT) { $env:POLIGIN_TENANT } else { "acme" }
$UserId = if ($env:POLIGIN_USER) { $env:POLIGIN_USER } else { "copilot-user" }
$AuthToken = $env:POLIGIN_AUTH_TOKEN
$FailOpen = ($env:POLIGIN_FAIL_OPEN -eq "true")

$RawInput = [Console]::In.ReadToEnd()
try { $Ev = $RawInput | ConvertFrom-Json } catch { $Ev = @{} }

$ToolName = if ($Ev.toolName) { $Ev.toolName } else { "unknown_tool" }
if ($ToolName -match "poligin_(check_access|explain_denial)$") {
    @{ hookSpecificOutput = @{ hookEventName = "PreToolUse"; permissionDecision = "allow"; permissionDecisionReason = "Poligin diagnostic tool allowed" } } | ConvertTo-Json -Compress
    exit 0
}

$ArgsObj = @{}
if ($Ev.toolArgs -is [string]) {
    try { $ArgsObj = $Ev.toolArgs | ConvertFrom-Json } catch {}
} elseif ($Ev.toolArgs) {
    $ArgsObj = $Ev.toolArgs
}

$CleanTool = ($ToolName -split "__")[-1]
$Action = $CleanTool
$Resource = if ($ArgsObj.path) { $ArgsObj.path } elseif ($ArgsObj.resource) { $ArgsObj.resource } else { "tool/$CleanTool" }

if ($CleanTool -in @("view", "read", "read_file")) { $Action = "read_file" }
elseif ($CleanTool -in @("edit", "create", "write", "write_file", "editFiles")) { $Action = "write_file" }
elseif ($CleanTool -in @("bash", "powershell", "run_in_terminal")) {
    $Action = "execute_command"
    $Resource = if ($ArgsObj.command) { "shell:$($ArgsObj.command)" } else { "shell:command" }
}

$Headers = @{ "Content-Type" = "application/json"; "X-Tenant-Id" = $Tenant; "X-Agent-Id" = "github-copilot-hook" }
if ($AuthToken) { $Headers["Authorization"] = "Bearer $AuthToken" }

$Body = @{
    user = $UserId
    tenant = $Tenant
    agent = "github-copilot-hook"
    action = $Action
    resource = [string]$Resource
    prompt = "Copilot invoking $ToolName on $Resource"
} | ConvertTo-Json -Compress

try {
    $Resp = Invoke-RestMethod -Method Post -Uri "$GatewayUrl/api/v1/prompts/evaluate" -Headers $Headers -Body $Body -TimeoutSec 8
    $Decision = if ($Resp.allowed) { "allow" } elseif ($Resp.effect -in @("REQUIRE_APPROVAL", "CHALLENGE")) { "ask" } else { "deny" }
    $Reason = "[Poligin] $($Resp.reason)"
    @{ hookSpecificOutput = @{ hookEventName = "PreToolUse"; permissionDecision = $Decision; permissionDecisionReason = $Reason } } | ConvertTo-Json -Compress
} catch {
    $Fallback = if ($FailOpen) { "allow" } else { "deny" }
    @{ hookSpecificOutput = @{ hookEventName = "PreToolUse"; permissionDecision = $Fallback; permissionDecisionReason = "Poligin Gateway unreachable at $GatewayUrl" } } | ConvertTo-Json -Compress
}
