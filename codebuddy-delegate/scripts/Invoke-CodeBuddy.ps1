[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Status','Plan','Prepare','Run','Check','Recover','Revise','Finish','Fallback','Summary')][string] $Action,
    [string] $Project,
    [string] $Task,
    [string] $RunDir,
    [string] $Feedback,
    [string] $ApprovedHash,
    [string] $Batch,
    [string] $Id,
    [string] $Kind,
    [string] $Mode,
    [string] $Reason,
    [string] $Outcome,
    [string] $Engine,
    [switch] $Checks,
    [switch] $Once,
    [ValidateRange(0,100000)][int] $Tests,
    [ValidateRange(10,1800)][int] $TimeoutSec
)
$ErrorActionPreference = 'Stop'
$python = (Get-Command python.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$cliArgs = @('-I','-B','-X','utf8', (Join-Path $PSScriptRoot 'delegate.py'), $Action.ToLowerInvariant())
if ($PSBoundParameters.ContainsKey('TimeoutSec')) { $cliArgs += @('--timeout', $TimeoutSec) }
if ($Checks) { $cliArgs += '--checks' }
if ($Once) { $cliArgs += '--once' }
foreach ($key in 'Project','Task','RunDir','Feedback','ApprovedHash','Batch','Id','Kind','Mode','Reason','Outcome','Engine','Tests') {
    if ($PSBoundParameters.ContainsKey($key)) {
        $cliArgs += "--$($key.ToLowerInvariant())=$($PSBoundParameters[$key])"
    }
}
& $python @cliArgs
if ($LASTEXITCODE -ne 0) { throw "CodeBuddy delegation stopped (exit $LASTEXITCODE)." }
