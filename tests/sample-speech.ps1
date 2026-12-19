# Produce a reproducible, non-personal WAV for the opt-in speech checks on Windows.
$ErrorActionPreference = 'Stop'
$folder = Join-Path $PSScriptRoot '..\tmp'
New-Item -ItemType Directory -Path $folder -Force | Out-Null
$path = Join-Path $folder 'test.wav'
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
        16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
        [System.Speech.AudioFormat.AudioChannel]::Mono
    )
    $speaker.SetOutputToWaveFile($path, $format)
    $speaker.Speak("A database index makes it faster to search for a specific row. The extra storage is a trade off.")
} finally {
    $speaker.Dispose()
}
Write-Output (Resolve-Path -LiteralPath $path).Path
