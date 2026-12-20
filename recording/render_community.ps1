$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
$index = 0
$inputs = @()
$streams = ""
foreach ($line in Get-Content voice.tsv -Encoding UTF8) {
    $shot, $seconds, $words = $line.Split("`t")
    $wav = Join-Path $PSScriptRoot "output/voice$index.wav"
    $speaker.SetOutputToWaveFile($wav)
    $speaker.Speak($words)
    $speaker.SetOutputToNull()
    $duration = [double](ffprobe -v error -show_entries format=duration -of csv=p=0 $wav)
    $speed = [Math]::Max(1.0, $duration / ([double]$seconds - 0.65)).ToString([cultureinfo]::InvariantCulture)
    $inputs += @("-loop","1","-framerate","12","-t",$seconds,"-i","output/$shot.jpg","-i",$wav)
    $v = 2*$index
    $a = $v+1
    $streams += "[$v`:v]fade=in:d=0.25[v$index];[$a`:a]atempo=$speed,adelay=250,apad,atrim=duration=$seconds[a$index];"
    $index++
}
$speaker.Dispose()
foreach ($i in 0..($index-1)) { $streams += "[v$i][a$i]" }
$streams += "concat=n=$index`:v=1:a=1[v][a]"
ffmpeg -nostdin -y -loglevel error @inputs -filter_complex $streams -map "[v]" -map "[a]" -c:v libx264 -threads 4 -preset ultrafast -crf 17 -pix_fmt yuv420p -c:a aac -movflags +faststart output/VAAYA-community.mp4
if ($LASTEXITCODE) { throw "Render failed" }
ffprobe -v error -show_entries format=duration output/VAAYA-community.mp4

