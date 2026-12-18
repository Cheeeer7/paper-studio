param([Parameter(Mandatory)][string]$Work,[Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$rows=@(Get-Content -Raw -Encoding utf8 -LiteralPath (Join-Path $Work slides.json) | ConvertFrom-Json | ForEach-Object { $_ })
$app=New-Object -ComObject PowerPoint.Application
$own=$app.Presentations.Count -eq 0
$pres=$null
$copy=$null
$show=$null
$warnings=[Collections.Generic.List[string]]::new()
try {
 $pres=$app.Presentations.Open((Join-Path $Work stage.pptx),0,0,0)
 foreach($r in $rows) {
   $sl=$pres.Slides.Item([int]$r.i)
   $sl.SlideShowTransition.AdvanceOnClick=-1
   $sl.SlideShowTransition.AdvanceOnTime=0
   foreach($sh in $sl.Shapes) {
     if($sh.HasTextFrame -and $sh.TextFrame.HasText) {
       if($sh.TextFrame2.TextRange.BoundWidth -gt ($sh.Width+3)) {
         $warnings.Add("P.$($r.i) $($sh.Name): text width exceeds its box")
       }
       if($sh.TextFrame2.TextRange.BoundHeight -gt ($sh.Height+3)) {
         $warnings.Add("P.$($r.i) $($sh.Name): text height $([math]::Round($sh.TextFrame2.TextRange.BoundHeight)) > $([math]::Round($sh.Height)): $($sh.TextFrame.TextRange.Text)")
       }
     }
   }
   for($k=1;$k -le $r.stops.Count;$k++){
     $first=$true
     foreach($sh in $sl.Shapes){if($sh.Name -like ('stage{0:D2}_*' -f $k)) {
       $trigger=if($first){1}else{2}
       $fx=$sl.TimeLine.MainSequence.AddEffect($sh,1,0,$trigger)
       $fx.Timing.Duration=0.01
       $first=$false
     }}
   }
 }
 if($warnings.Count){throw ("Text overflow: "+($warnings -join "`n"))}
 $pres.SlideShowSettings.ShowWithAnimation=-1
 $pres.SaveAs((Join-Path $Output course.pptx),24)
 $pres.Close()
 $pres=$null
 $copy=$app.Presentations.Open((Join-Path $Output course.pptx),-1,0,0)
 foreach($r in $rows) {
   $sl=$copy.Slides.Item([int]$r.i)
   for($k=0;$k -le $r.stops.Count;$k++){
     foreach($sh in $sl.Shapes){if($sh.Name -match '^stage(\d+)_'){
       $sh.Visible=if([int]$Matches[1] -le $k){-1}else{0}
     }}
     $sl.Export((Join-Path $Work ('{0:D3}-{1}.png' -f [int]$r.i,$k)),'PNG',1440,810)
   }
 }
 $copy.Saved=-1
 $copy.Close()
 $copy=$null
 foreach($mo in ($rows.mod | Sort-Object -Unique)) {
   $copy=$app.Presentations.Open((Join-Path $Output course.pptx),-1,0,0)
   for($k=$copy.Slides.Count;$k -ge 1;$k--){if([int]$rows[$k-1].mod -ne $mo){$copy.Slides.Item($k).Delete()}}
   $copy.SaveAs((Join-Path $Output ('modules\{0:D2}.pptx' -f [int]$mo)),24)
   $copy.Close()
   $copy=$null
 }
 $pres=$app.Presentations.Open((Join-Path $Output course.pptx),-1,0,0)
 $ss=$pres.SlideShowSettings
 $ss.ShowType=2
 $ss.LoopUntilStopped=0
 $ss.AdvanceMode=1
 $show=$ss.Run()
 foreach($r in $rows){
   if($show.View.Slide.SlideIndex -ne [int]$r.i){throw "Unexpected playback at slide $($r.i)"}
   if($show.View.GetClickCount() -ne $r.stops.Count){throw "Unexpected click count at slide $($r.i)"}
   for($click=1;$click -le $r.stops.Count;$click++){
     $show.View.GotoClick($click);Start-Sleep -Milliseconds 140
     if($show.View.GetClickIndex() -ne $click -or $show.View.Slide.SlideIndex -ne [int]$r.i){throw "Unexpected stage on slide $($r.i)"}
   }
   if([int]$r.i -lt $rows.Count){$show.View.Next();Start-Sleep -Milliseconds 160}
 }
} finally {
 if($show){try{$show.View.Exit()}catch{}}
 if($copy){try{$copy.Saved=-1;$copy.Close()}catch{}}
 if($pres){try{$pres.Saved=-1;$pres.Close()}catch{}}
 if($own -and $app.Presentations.Count -eq 0){$app.Quit()}
 [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
}
