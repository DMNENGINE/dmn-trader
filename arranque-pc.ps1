# Arranque y vigilancia del motor de DMN Trader en el PC.
# Lo lanza el Programador de tareas al iniciar sesión; si el motor se cae, lo relanza cada 30 s.
$ErrorActionPreference = 'SilentlyContinue'
$raiz = 'C:\Users\yosoy\Projects\dmn-trader'
$log = Join-Path $raiz 'datos\arranque.log'

function Escribir($texto) {
  try { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $texto" | Out-File -FilePath $log -Append -Encoding utf8 } catch { }
}

function MotorArriba {
  try {
    $c = Get-NetTCPConnection -LocalPort 8777 -State Listen -ErrorAction Stop
    return [bool]$c
  } catch { return $false }
}

function ProcesoMotor {
  try {
    return [bool](Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" -ErrorAction Stop |
      Where-Object { $_.CommandLine -match 'trader\.servidor' })
  } catch { return $false }
}

$py = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\pythonw.exe' }
if (-not (Test-Path $py)) { Escribir "ERROR: no encuentro pythonw.exe"; exit 1 }

Escribir "arranque: vigilante iniciado (python: $py)"
while ($true) {
  if (-not (MotorArriba) -and -not (ProcesoMotor)) {
    $env:DMN_TRADER_CENTRAL_TOKEN = (Get-Content (Join-Path $raiz 'datos\central_token.txt') -Raw).Trim()
    $env:DMN_TRADER_CENTRAL = (Get-Content (Join-Path $raiz 'datos\central.txt') -Raw).Trim()
    $env:DMN_TRADER_NODO = 'pc'
    $gpu = Join-Path $raiz 'datos\ollama_gpu.txt'; if (Test-Path $gpu) { $env:DMN_TRADER_OLLAMA_GPU = (Get-Content $gpu -Raw).Trim() }  # modelos locales: Ollama del CT 100 del Proxmox (RTX 5060); URL en datos\ollama_gpu.txt, fuera de git
    $env:DMN_TRADER_LAB = 'gemma4:31b-cloud,gpt-oss:120b-cloud,qwen3:8b'  # qwen3:14b y gpt-oss:20b no caben en sus 8 GB
    Start-Process -FilePath $py -ArgumentList '-m', 'trader.servidor' -WorkingDirectory $raiz -WindowStyle Hidden
    Escribir "servidor lanzado"
  }
  for ($i = 0; $i -lt 20; $i++) {
    if (MotorArriba) { break }
    Start-Sleep -Seconds 3
  }
  Start-Sleep -Seconds 30
}
