param(
  [string]$Terminal = 'C:\Program Files\MetaTrader 5 Terminal\terminal64.exe',
  [Parameter(Mandatory=$true)][string]$Dados,
  [ValidateSet('padrao_ema','padrao','estatico','adaptativo','auditoria_travas','padrao_ano','estatico_ano','adaptativo_ano')]
  [string[]]$Testes = @('padrao_ema','padrao','estatico','adaptativo','auditoria_travas'),
  [switch]$SemCompilar
)
$ErrorActionPreference='Stop'
if (Get-Process terminal64 -ErrorAction SilentlyContinue) { throw 'Feche o MetaTrader antes de executar. O script nao encerra suas janelas.' }
$source=Join-Path $PSScriptRoot 'Robo_RSI_Genetico_WalkForward.mq5'
$experts=Join-Path $Dados 'MQL5\Experts\TrabalhoFinal'
$profiles=Join-Path $Dados 'MQL5\Profiles\Tester'
New-Item -ItemType Directory -Path $experts,$profiles -Force | Out-Null
Copy-Item -LiteralPath $source -Destination $experts -Force
if (-not $SemCompilar) {
  $editor=Join-Path (Split-Path $Terminal) 'MetaEditor64.exe'
  $installed=Join-Path $experts 'Robo_RSI_Genetico_WalkForward.mq5'
  $log=Join-Path $experts 'compilacao_v110.log'
  $start=Get-Date
  Start-Process -FilePath $editor -ArgumentList @('/compile:"'+$installed+'"','/log:"'+$log+'"') -WindowStyle Hidden -Wait
  if ((Get-Item -LiteralPath $log).LastWriteTime -lt $start -or -not (Select-String -LiteralPath $log -Pattern '0 errors, 0 warnings' -Quiet)) { throw 'Compilacao falhou ou log nao foi renovado.' }
  Copy-Item -LiteralPath $log -Destination (Join-Path $PSScriptRoot 'compilacao.log') -Force
  Copy-Item -LiteralPath ([IO.Path]::ChangeExtension($installed,'ex5')) -Destination $PSScriptRoot -Force
} else {
  Copy-Item -LiteralPath ([IO.Path]::ChangeExtension($source,'ex5')) -Destination $experts -Force
}
Copy-Item (Join-Path $PSScriptRoot 'configuracoes\*.set') $profiles -Force
$dest=Join-Path $PSScriptRoot 'resultados'
New-Item -ItemType Directory -Path $dest -Force | Out-Null
$common=Join-Path $env:APPDATA 'MetaQuotes\Terminal\Common\Files'
$inv=[Globalization.CultureInfo]::InvariantCulture
foreach($tag in $Testes) {
  if (Get-Process terminal64 -ErrorAction SilentlyContinue) { throw 'Terminal ainda aberto.' }
  $config=Join-Path $PSScriptRoot "configuracoes\$tag.ini"
  if (-not (Select-String (Join-Path $profiles "$tag.set") -Pattern '^InpSomenteTester=true$' -Quiet)) { throw 'Preset sem protecao tester.' }
  $start=Get-Date
  Start-Process -FilePath $Terminal -ArgumentList ('/config:"'+$config+'"') -WindowStyle Hidden -Wait
  foreach($suffix in @('resumo','negocios','diario','ciclos','barras','vizinhos')) {
    $file=Get-Item -LiteralPath (Join-Path $common "TF_${tag}_${suffix}.csv")
    if ($file.LastWriteTime -lt $start) { throw "CSV desatualizado: $($file.Name)" }
    Copy-Item -LiteralPath $file.FullName -Destination $dest -Force
  }
  $report=Get-Item -LiteralPath (Join-Path $Dados "TF_$tag.html")
  if ($report.LastWriteTime -lt $start) { throw "Relatorio desatualizado: $tag" }
  Copy-Item -LiteralPath $report.FullName -Destination $dest -Force
  Get-ChildItem -LiteralPath $Dados -Filter "TF_$tag*.png" | Where-Object { $_.LastWriteTime -ge $start } | Copy-Item -Destination $dest -Force
  $r=Import-Csv -LiteralPath (Join-Path $dest "TF_${tag}_resumo.csv") -Delimiter ';'
  if ($r.Count -ne 1) { throw 'Resumo inesperado.' }
  if ([double]::Parse($r.erros_ordem,$inv) -ne 0) { throw "Erros de ordem em $tag" }
  if ($tag -eq 'padrao_ema' -and [double]::Parse($r.trades,$inv) -ne 0) { throw 'Regressao padrao_ema: esperado zero operacoes.' }
  if ($tag -in @('estatico','adaptativo')) {
    $expected=if($tag -eq 'estatico'){@(-505,44,0.7282316219997846,5.328850270254428)}else{@(684,36,1.5581850824220658,2.043985234086596)}
    $fields=@('lucro_tester','trades','fator_lucro','drawdown_pct')
    for($i=0;$i -lt $fields.Count;$i++) {
      $actual=[double]::Parse($r.($fields[$i]),$inv)
      if ([Math]::Abs($actual-$expected[$i]) -gt 0.00000001) { throw "Regressao $tag $($fields[$i]): esperado $($expected[$i]), obtido $actual" }
    }
  }
  if($tag -eq 'auditoria_travas') {
    $daily=Import-Csv (Join-Path $dest 'TF_auditoria_travas_diario.csv') -Delimiter ';'
    $positive=@($daily | Where-Object { $_.trava -eq '1' -and [double]::Parse($_.resultado_realizado,$inv) -gt 0 }).Count
    $negative=@($daily | Where-Object { $_.trava -eq '1' -and [double]::Parse($_.resultado_realizado,$inv) -lt 0 }).Count
    if($positive -ne 27 -or $negative -ne 8) { throw "Regressao travas: $positive positivas, $negative negativas" }
  }
  Write-Output "Concluido e conferido: $tag"
  $r | ConvertTo-Json -Compress
}
