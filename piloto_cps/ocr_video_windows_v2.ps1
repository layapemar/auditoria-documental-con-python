$ErrorActionPreference='Stop'
[Console]::InputEncoding=[System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Media.Editing.MediaClip,Windows.Media.Editing,ContentType=WindowsRuntime]
$null=[Windows.Media.Editing.MediaComposition,Windows.Media.Editing,ContentType=WindowsRuntime]
$null=[Windows.Media.Editing.VideoFramePrecision,Windows.Media.Editing,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.ImageStream,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Globalization.Language,Windows.Foundation,ContentType=WindowsRuntime]
$as=[System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object {$_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation'+[char]96+'1'}|Select-Object -First 1
function Await($op,$type){$task=$as.MakeGenericMethod($type).Invoke($null,@($op));if(!$task.Wait(15000)){throw 'Tiempo de espera'};$task.Result}
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('es-MX'))
while($null -ne ($l=[Console]::ReadLine())){
try{
 $req=$l|ConvertFrom-Json
 $file=Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($req.ruta)) ([Windows.Storage.StorageFile])
 $clip=Await ([Windows.Media.Editing.MediaClip]::CreateFromFileAsync($file)) ([Windows.Media.Editing.MediaClip])
 $c=[Windows.Media.Editing.MediaComposition]::new()
 $typed=[System.Collections.Generic.ICollection[Windows.Media.Editing.MediaClip]]$c.Clips; $null=[System.Collections.Generic.ICollection[Windows.Media.Editing.MediaClip]].GetMethod('Add').Invoke($typed,@($clip))
 $dur=$clip.TrimmedDuration.TotalSeconds
 $cnt=[Math]::Min(32,[Math]::Max(5,[Math]::Ceiling($dur/15)))
 $results=@(for($i=0;$i -lt $cnt;$i++){
  $offset=($i+0.5)*$dur/$cnt
  $stream=$null;$bitmap=$null
  try{
   $stream=Await ($c.GetThumbnailAsync([TimeSpan]::FromSeconds($offset),1400,0,[Windows.Media.Editing.VideoFramePrecision]::NearestFrame)) ([Windows.Graphics.Imaging.ImageStream])
   $decoder=Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
   $bitmap=Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
   $result=Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
   @{s=$offset;lineas=@($result.Lines|ForEach-Object{$_.Text})}
  }catch{@{s=$offset;error=$_.Exception.GetBaseException().Message}}
  finally{if($null -ne $bitmap){$bitmap.Dispose()};if($null -ne $stream){$stream.Dispose()}}
 })
 $r=@{dur=$dur;frames=$results}
}catch{$r=@{error=$_.Exception.GetBaseException().Message}}
 [Console]::WriteLine((ConvertTo-Json -Compress -Depth 6 -InputObject $r))
 [Console]::Out.Flush()
}

