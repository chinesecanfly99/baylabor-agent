# Windows PowerShell 5.1 provides WinRT interop. Only PNG bytes are read from stdin.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$engineType = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$decoderType = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
$bitmapType = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Foundation, ContentType=WindowsRuntime]
$resultType = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime]
$languageType = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'
} | Select-Object -First 1

function Receive-WindowsResult($operation, [Type]$type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
    $task.GetAwaiter().GetResult()
}

$engine = $engineType::TryCreateFromLanguage($languageType::new($env:BAY_OCR_LANGUAGE))
if ($null -eq $engine) { $engine = $engineType::TryCreateFromUserProfileLanguages() }
if ($null -eq $engine) { exit 2 }
$buffer = [System.IO.MemoryStream]::new()
[Console]::OpenStandardInput().CopyTo($buffer)
$buffer.Position = 0
$stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($buffer)
$decoder = Receive-WindowsResult ($decoderType::CreateAsync($stream)) $decoderType
$bitmap = Receive-WindowsResult ($decoder.GetSoftwareBitmapAsync()) $bitmapType
$text = Receive-WindowsResult ($engine.RecognizeAsync($bitmap)) $resultType
# The Chinese recognizer sometimes inserts spaces inside a number. Prefer the measured gap.
foreach ($line in $text.Lines) {
    $previous = $null
    $words = [System.Text.StringBuilder]::new()
    foreach ($word in $line.Words) {
        $bounds = $word.BoundingRect
        if ($null -ne $previous) {
            $gap = $bounds.X - ($previous.X + $previous.Width)
            $threshold = 0.24
            if ($words[$words.Length - 1] -match '[0-9]' -and $word.Text -match '^[0-9]') { $threshold = 0.48 }
            if ($gap -gt $threshold * [Math]::Max($previous.Height, $bounds.Height)) {
                [void]$words.Append(' ')
            }
        }
        [void]$words.Append($word.Text)
        $previous = $bounds
    }
    [Console]::WriteLine($words.ToString())
}
