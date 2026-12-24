[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Prepare','Run','Check','Revise')][string] $Action,
    [string] $Project,
    [string] $Task,
    [string] $RunDir,
    [string] $Feedback,
    [string] $ApprovedHash,
    [ValidateRange(10,1800)][int] $TimeoutSec = 600
)
$ErrorActionPreference = 'Stop'
$python = (Get-Command python.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$cliArgs = @('-I','-X','utf8', (Join-Path $PSScriptRoot 'delegate.py'), $Action.ToLowerInvariant(), '--timeout', $TimeoutSec)
foreach ($key in 'Project','Task','RunDir','Feedback','ApprovedHash') {
    if ($PSBoundParameters.ContainsKey($key)) {
        $cliArgs += "--$($key.ToLowerInvariant())=$($PSBoundParameters[$key])"
    }
}
& $python @cliArgs
if ($LASTEXITCODE -ne 0) { throw "CodeBuddy delegation stopped (exit $LASTEXITCODE)." }
