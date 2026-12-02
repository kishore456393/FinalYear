$ErrorActionPreference = "Stop"
$path = Join-Path (Split-Path $PSScriptRoot -Parent) ".env"
# Hold the file exclusively while adding missing names. Existing bytes stay intact.
$stream = [IO.File]::Open($path, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $reader = [IO.StreamReader]::new($stream, [Text.Encoding]::UTF8, $true, 4096, $true)
    $names = @{}
    while ($null -ne ($line = $reader.ReadLine())) {
        if ($line -match '^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=') { $names[$Matches[1]] = $true }
    }
    $reader.Dispose()
    $stream.Seek(0, [IO.SeekOrigin]::End) | Out-Null
    $writer = [IO.StreamWriter]::new($stream, [Text.UTF8Encoding]::new($false), 4096, $true)
    foreach ($name in "INFERENCE_SERVICE_TOKEN","API_SERVICE_TOKEN","EMBEDDING_ENCRYPTION_KEY") {
        if ($names.ContainsKey($name)) { continue }
        $bytes = New-Object byte[] 32
        $rng.GetBytes($bytes)
        $value = [Convert]::ToBase64String($bytes).Replace("+","-").Replace("/","_")
        $writer.WriteLine()
        $writer.WriteLine("$name=$value")
    }
    $writer.Dispose()
} finally { $rng.Dispose(); $stream.Dispose() }
