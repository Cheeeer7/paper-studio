#requires -Version 7
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$python=Join-Path $root '.venv/Scripts/python.exe'
Push-Location -LiteralPath $root
try {
  $dirs = @(& $python -B -X utf8 -c 'from paperstudio import storage as s; s.ensure_current(); print(s.DATA / "workspace" / "model"); print(s.RUNTIME)')
  if ($LASTEXITCODE -or $dirs.Count -ne 2) {throw '无法解析当前资料目录，请检查安装和存储设置。'}
  $target=$dirs[0]
  $runtime=$dirs[1]
} finally {Pop-Location}
New-Item -ItemType Directory -Path $target -Force | Out-Null
if (!(Test-Path -LiteralPath (Join-Path $runtime 'onnxruntime/__init__.py'))){
  uv pip install --python $python --target $runtime 'onnxruntime==1.22.1' 'numpy==2.2.6' 'tokenizers==0.21.4' --link-mode copy --no-progress
  if ($LASTEXITCODE) {throw '无法安装本地语义检索依赖'}
}
$ProgressPreference='SilentlyContinue'
foreach ($file in @(
@{name='tokenizer.json';remote='tokenizer.json';hash='0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39'},
@{name='model.onnx';remote='onnx/model_quantized.onnx';hash='f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193'})){
 $final=Join-Path $target $file.name
 if((Test-Path -LiteralPath $final) -and (Get-FileHash -LiteralPath $final).Hash -eq $file.hash){continue}
 foreach($base in @('https://huggingface.co','https://hf-mirror.com')){
  foreach($rev in @('761b726dd34fb83930e26aab4e9ac3899aa1fa78','main')){
   try {
    $url=$base+'/Xenova/multilingual-e5-small/resolve/'+$rev+'/'+$file.remote
    Invoke-WebRequest -Uri $url -OutFile ($final+'.part') -ConnectionTimeoutSeconds 12 -OperationTimeoutSeconds 130
    if ((Get-FileHash -LiteralPath ($final+'.part')).Hash -ne $file.hash){throw 'SHA256 不匹配'}
    [IO.File]::Move(($final+'.part'),$final,$true);break
   }catch{Write-Warning ($file.name+' '+$base+' '+$_.Exception.GetType().Name)}
  }
  if((Test-Path -LiteralPath $final) -and (Get-FileHash -LiteralPath $final).Hash -eq $file.hash){break}
 }
 if (!(Test-Path -LiteralPath $final) -or (Get-FileHash -LiteralPath $final).Hash -ne $file.hash){throw ('模型未就绪 '+$file.name)}
 Write-Output ('已核对 '+$file.name)
}
Push-Location -LiteralPath $root
try { & $python -B -X utf8 -m paperstudio.vectors; if ($LASTEXITCODE){throw '本机索引失败'} }finally{Pop-Location}
