# ============================================================
#  benchmark-ollama.ps1 - Mide tok/s reales de cada modelo
#  ThinkPad L15 Gen 2 (i5-1135G7 / 32 GB)
#
#  Uso: clic derecho > "Ejecutar con PowerShell"
#       o desde PowerShell:  .\benchmark-ollama.ps1
# ============================================================

$Models = @(
    @{ Name = "qwen3-coder:30b-a3b-q4_K_M"; Label = "Agente/Codigo (qwen3-coder)" },
    @{ Name = "qwen3:30b-a3b";              Label = "General       (qwen3)" }
)

$Prompt = "Escribe un resumen de 150 palabras sobre que es una API REST y cuando conviene usarla."

function Get-Result {
    param($Url, $Body)
    try {
        $resp = Invoke-RestMethod -Uri $Url -Method Post -Body ($Body | ConvertTo-Json) `
                -ContentType "application/json" -TimeoutSec 600
        return @{
            Ok      = $true
            TokPerS = [math]::Round($resp.eval_count / ($resp.eval_duration / 1e9), 2)
            Toks    = $resp.eval_count
            Resp    = $resp.response.Substring(0, [math]::Min(80, $resp.response.Length))
        }
    } catch {
        return @{ Ok = $false; Error = $_.Exception.Message }
    }
}

Write-Host ""
Write-Host " ==========================================" -ForegroundColor Cyan
Write-Host "  Benchmark IA Local - ThinkPad L15 Gen 2" -ForegroundColor Cyan
Write-Host " ==========================================" -ForegroundColor Cyan
Write-Host ""

foreach ($m in $Models) {
    Write-Host " [*] Probando: $($m.Label)" -ForegroundColor Yellow
    Write-Host "     Modelo : $($m.Name)"
    Write-Host "     Prompt : $Prompt"
    Write-Host ""

    # --- Pasada 1: con iGPU habilitada (OLLAMA_IGPU_ENABLE=1) ---
    # Ojo: si el servidor ya esta corriendo, la variable debe
    # haberse fijado ANTES de arrancar ollama.
    $body = @{
        model   = $m.Name
        prompt  = $Prompt
        stream  = $false
        options = @{ num_predict = 200 }
    }
    $r1 = Get-Result -Url "http://localhost:11434/api/generate" -Body $body

    if (-not $r1.Ok) {
        Write-Host "     [!] Error: $($r1.Error)" -ForegroundColor Red
        continue
    }

    Write-Host ("     >> {0} tok/s  ({1} tokens generados)" -f $r1.TokPerS, $r1.Toks) -ForegroundColor Green
    Write-Host "     Respuesta (primeros 80 chars): $($r1.Resp)..."
    Write-Host ""
}

Write-Host " ==========================================" -ForegroundColor Cyan
Write-Host "  Fin. Compara con OLLAMA_IGPU_ENABLE=0" -ForegroundColor Cyan
Write-Host "  desactivando la variable y repitiendo." -ForegroundColor Cyan
Write-Host " ==========================================" -ForegroundColor Cyan
