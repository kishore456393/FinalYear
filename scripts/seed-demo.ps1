param([string]$Origin = "http://localhost:3000")
$ErrorActionPreference = "Stop"
$uri = [Uri]$Origin
if (-not $uri.IsLoopback -or $uri.Scheme -notin @("http","https")) { throw "Use the local dashboard origin." }
$account = Get-Credential -Message "Sign in as a demo manager"
$headers = @{ Origin = $Origin; "X-CSRF-Protection" = "1" }
$body = @{ email = $account.UserName; password = $account.GetNetworkCredential().Password } | ConvertTo-Json
Invoke-WebRequest -UseBasicParsing -Uri "$Origin/auth/login" -Method Post -Headers $headers -ContentType "application/json" -Body $body -SessionVariable session | Out-Null
try {
    $result = Invoke-RestMethod -Uri "$Origin/api/settings/demo-data" -Method Post -Headers $headers -WebSession $session
    Write-Output ("Added {0} synthetic events." -f $result.added)
} finally {
    Invoke-WebRequest -UseBasicParsing -Uri "$Origin/auth/logout" -Method Post -Headers $headers -WebSession $session | Out-Null
}
