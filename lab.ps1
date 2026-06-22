# =============================================================================
# Nexus - gestor del lab Docker (PowerShell)
# =============================================================================
# Uso:
#   .\lab.ps1 up         # levanta todos los targets
#   .\lab.ps1 down       # para y elimina contenedores
#   .\lab.ps1 status     # muestra estado
#   .\lab.ps1 logs [svc] # logs (opcionalmente de un servicio)
#   .\lab.ps1 reset      # down + volúmenes + up
#   .\lab.ps1 pull       # refresca imágenes
# =============================================================================

[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("up", "down", "status", "logs", "reset", "pull", "ps")]
    [string]$Action = "status",

    [Parameter(Position = 1)]
    [string]$Service
)

$ErrorActionPreference = "Stop"

# Comprobación básica de Docker
try {
    docker version --format '{{.Server.Version}}' | Out-Null
} catch {
    Write-Error "Docker no responde. ¿Docker Desktop está corriendo?"
    exit 1
}

$composeFile = Join-Path $PSScriptRoot "docker-compose.yml"
if (-not (Test-Path $composeFile)) {
    Write-Error "No se encuentra docker-compose.yml en $PSScriptRoot"
    exit 1
}

function Invoke-Compose {
    param([string[]]$CmdArgs)
    & docker compose -f $composeFile @CmdArgs
}

switch ($Action) {
    "up" {
        Write-Host "[nexus] Levantando lab..." -ForegroundColor Cyan
        Invoke-Compose -CmdArgs @("up", "-d")
        Write-Host ""
        Write-Host "[nexus] Targets expuestos en el host Windows:" -ForegroundColor Green
        Write-Host "  Juice Shop  -> http://127.0.0.1:3000"
        Write-Host "  DVWA        -> http://127.0.0.1:8081"
        Write-Host "  WebGoat     -> http://127.0.0.1:8082/WebGoat"
        Write-Host "  WebWolf     -> http://127.0.0.1:9090/WebWolf"
        Write-Host "  DVNA        -> http://127.0.0.1:9091"
    }
    "down" {
        Write-Host "[nexus] Parando lab..." -ForegroundColor Yellow
        Invoke-Compose -CmdArgs @("down")
    }
    "status" { Invoke-Compose -CmdArgs @("ps") }
    "ps"     { Invoke-Compose -CmdArgs @("ps") }
    "pull"   { Invoke-Compose -CmdArgs @("pull") }
    "logs"   {
        if ($Service) {
            Invoke-Compose -CmdArgs @("logs", "-f", "--tail=200", $Service)
        } else {
            Invoke-Compose -CmdArgs @("logs", "-f", "--tail=100")
        }
    }
    "reset"  {
        Write-Host "[nexus] Reset completo (down -v + up)..." -ForegroundColor Magenta
        Invoke-Compose -CmdArgs @("down", "-v")
        Invoke-Compose -CmdArgs @("up", "-d")
    }
}
