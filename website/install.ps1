<#
  RedPilot — Windows installer (PowerShell 5.1+)

  Quick install (recommended):
      irm https://redpilot.itgg.space/install.ps1 | iex

  With options (external tools, or without the AI extras):
      & ([scriptblock]::Create((irm https://redpilot.itgg.space/install.ps1))) -Tools
      & ([scriptblock]::Create((irm https://redpilot.itgg.space/install.ps1))) -NoAI

  Authorized testing only.
#>
param(
  [switch]$Tools,   # also run: redpilot tools --install
  [switch]$NoAI,    # install plain 'redpilot' instead of 'redpilot[ai]'
  [switch]$NoPipx   # force pip --user even if pipx is available
)

$ErrorActionPreference = 'Stop'
function Info($m){ Write-Host "  $m" -ForegroundColor DarkGray }
function Ok  ($m){ Write-Host "OK  $m" -ForegroundColor Green }
function Warn($m){ Write-Host "!!  $m" -ForegroundColor Yellow }
function Die ($m){ Write-Host "X   $m" -ForegroundColor Red; exit 1 }

Write-Host ""
Write-Host "RedPilot - Windows installer" -ForegroundColor Yellow
Write-Host "AI-orchestrated offensive security - authorized testing only" -ForegroundColor DarkGray
Write-Host ""

$pkg = if ($NoAI) { 'redpilot' } else { 'redpilot[ai]' }

# 1) Find a usable Python (3.11+)
$pyExe = $null; $pyArgs = @()
foreach ($cand in @(@('py','-3'), @('python'), @('python3'))) {
  $exe  = $cand[0]
  $rest = @(); if ($cand.Count -gt 1) { $rest = $cand[1..($cand.Count-1)] }
  if (Get-Command $exe -ErrorAction SilentlyContinue) {
    try {
      $v = & $exe @rest -c "import sys;print('%d.%d'%sys.version_info[:2])" 2>$null
      if ($v -and [version]$v -ge [version]'3.11') { $pyExe = $exe; $pyArgs = $rest; $pyver = $v; break }
    } catch {}
  }
}
if (-not $pyExe) {
  Warn "Python 3.11+ was not found."
  Info "Install it, then re-run this script:"
  Info "    winget install -e --id Python.Python.3.12"
  Die  "Python 3.11+ is required."
}
Ok "Python $pyver detected ($pyExe $($pyArgs -join ' '))"

# 2) Install RedPilot — prefer pipx (clean PATH + isolation), else pip --user
$usedPipx = $false
if (-not $NoPipx -and (Get-Command pipx -ErrorAction SilentlyContinue)) {
  Info "Installing $pkg with pipx ..."
  pipx install $pkg --force
  pipx ensurepath | Out-Null
  $usedPipx = $true
} else {
  Info "Upgrading pip ..."
  & $pyExe @pyArgs -m pip install --user --upgrade pip | Out-Null
  Info "Installing $pkg with pip (--user) ..."
  & $pyExe @pyArgs -m pip install --user --upgrade $pkg
}
Ok "RedPilot installed."

# 3) Verify
$onPath = Get-Command redpilot -ErrorAction SilentlyContinue
if ($onPath) {
  $ver = (redpilot --version) 2>$null
  Ok "$ver"
} else {
  Warn "'redpilot' is installed but not on PATH yet."
  if ($usedPipx) {
    Info "Close and reopen PowerShell (pipx updated your PATH), then run: redpilot --version"
  } else {
    $scripts = & $pyExe @pyArgs -c "import site,os;print(os.path.join(site.getuserbase(),'Scripts'))" 2>$null
    Info "Add this folder to PATH, then reopen PowerShell:"
    Info "    $scripts"
    Info "Or install pipx for automatic PATH handling:  $pyExe -m pip install --user pipx"
  }
}

# 4) Optional: external scanners (subfinder, nuclei, garak, xsstrike, ...)
if ($Tools -and $onPath) {
  Info "Installing external tools (go / pip / git) ..."
  redpilot tools --install
}

Write-Host ""
Ok "Done."
Write-Host "Next steps:" -ForegroundColor Yellow
Write-Host "    redpilot setup                 # pick AI provider + database" -ForegroundColor DarkGray
Write-Host "    redpilot tools                 # see tools by category" -ForegroundColor DarkGray
Write-Host "    redpilot agent glogee.online   # AI plans -> runs -> reports" -ForegroundColor DarkGray
Write-Host ""
Write-Host "Docs: https://redpilot.itgg.space  -  authorized testing only." -ForegroundColor DarkGray
