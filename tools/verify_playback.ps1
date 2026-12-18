param([Parameter(Mandatory)][string]$Deck)
$ErrorActionPreference='Stop'
$f=(Get-Item -LiteralPath $Deck).FullName
$app=New-Object -ComObject PowerPoint.Application
$own=$app.Presentations.Count -eq 0
$pres=$null
$show=$null
try{
 $pres=$app.Presentations.Open($f,-1,0,0)
 $opt=$pres.SlideShowSettings
 $opt.ShowType=2
 $opt.AdvanceMode=1
 $opt.LoopUntilStopped=0
 if($opt.ShowWithAnimation -eq 0){throw '动画未启用'}
 $show=$opt.Run()
 $total=0
 for($i=1;$i -le $pres.Slides.Count;$i++){
  $show.View.GotoSlide($i,-1)
  Start-Sleep -Milliseconds 180
  if($show.View.Slide.SlideIndex -ne $i){throw "无法进入第 $i 页"}
  $n=$show.View.GetClickCount()
  for($j=1;$j -le $n;$j++){
   $show.View.GotoClick($j)
   Start-Sleep -Milliseconds 140
   if(($show.View.GetClickIndex() -ne $j) -or ($show.View.Slide.SlideIndex -ne $i)){throw "放映停顿不符 $i / $j"}
   $total++
  }
 }
 Write-Output "PowerPoint playback PASS · $($pres.Slides.Count) slides · $total click states"
}finally{
 if($show){try{$show.View.Exit()}catch{}}
 if($pres){try{$pres.Saved=-1;$pres.Close()}catch{}}
 if($own -and $app.Presentations.Count -eq 0){$app.Quit()}
 [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
}
