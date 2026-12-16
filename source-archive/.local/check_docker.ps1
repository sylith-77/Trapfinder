$ErrorActionPreference = 'Stop'
$root = 'http://127.0.0.1:6333'
$out = 'evaluation/bge_small_run'
$collection = 'trapfinder_persistence_probe_20261112'
$vector = @(1.0) + @(0.0) * 383
$body = @{ vectors = @{ size = 384; distance = 'Cosine' } } | ConvertTo-Json -Depth 5
$collections = (Invoke-RestMethod "$root/collections").result.collections.name
if ($collection -notin $collections) {
    Invoke-RestMethod "$root/collections/$collection" -Method Put -ContentType 'application/json' -Body $body | Out-Null
}
$body = @{ points = @(@{ id = 1; vector = $vector; payload = @{ purpose = 'restart-persistence'; model = 'BAAI/bge-small-en-v1.5' } }) } | ConvertTo-Json -Depth 8
Invoke-RestMethod "$root/collections/$collection/points?wait=true" -Method Put -ContentType 'application/json' -Body $body | Out-Null
$before = Invoke-RestMethod "$root/collections/$collection/points/1"
docker --context desktop-linux compose restart qdrant
if ($LASTEXITCODE -ne 0) { throw 'Docker restart failed' }
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    try { $after = Invoke-RestMethod "$root/collections/$collection/points/1"; break } catch { Start-Sleep -Seconds 1 }
}
if ($after.result.payload.purpose -ne 'restart-persistence') { throw 'Persistence check failed' }
$report = @{
    context = (docker context show | Out-String).Trim()
    version = (docker --context desktop-linux version --format '{{json .}}' | ConvertFrom-Json)
    compose = (docker compose version | Out-String).Trim()
    config = (docker --context desktop-linux compose config | Out-String)
    container = (docker --context desktop-linux inspect llm-qdrant-1 | ConvertFrom-Json)
    server = (Invoke-RestMethod "$root/")
    volume = (docker --context desktop-linux volume inspect llm_cuad_index | ConvertFrom-Json)
    port = @(Get-NetTCPConnection -LocalPort 6333 | Select-Object LocalAddress,LocalPort,State,OwningProcess)
    cpu = (Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors)
    memory = (Get-CimInstance Win32_OperatingSystem | Select-Object TotalVisibleMemorySize,FreePhysicalMemory)
    persistence = @{ collection = $collection; before = $before; after = $after; passed = $true }
    checked_at = (Get-Date).ToString('o')
}
$report | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath "$out/docker_environment.json" -Encoding utf8
$report.server | ConvertTo-Json
$report.cpu | Format-List
$report.memory | Format-List
Write-Output 'Restart persistence: PASS'
