# Seed demo data for the walkthrough (PowerShell version)
# Run after: docker compose up -d
# Usage: .\scripts\seed_demo.ps1

$GW = $env:GATEWAY_URL ?? "http://localhost:8000"
$ADMIN_KEY = $env:ADMIN_API_KEY ?? "tomato-admin-secret"

Write-Host "=== Creating demo teams ===" -ForegroundColor Cyan

$search = Invoke-RestMethod -Uri "$GW/api/eval/team" -Method Post `
  -ContentType "application/json" `
  -Body '{"name":"search-team","rpm":30,"budget_inr":200,"routing_policy":"cheapest"}'
$SEARCH_KEY = $search.api_key
Write-Host "search-team key: $SEARCH_KEY"

$support = Invoke-RestMethod -Uri "$GW/api/eval/team" -Method Post `
  -ContentType "application/json" `
  -Body '{"name":"support-team","rpm":60,"budget_inr":500,"routing_policy":"best_quality","blocked_topics":["violence"]}'
$SUPPORT_KEY = $support.api_key
Write-Host "support-team key: $SUPPORT_KEY"

Write-Host "`n=== Creating prompts ===" -ForegroundColor Cyan

Invoke-RestMethod -Uri "$GW/api/prompts" -Method Post -ContentType "application/json" `
  -Body '{"name":"refund-classifier","content":"Classify the refund request: APPROVE, REJECT, or ESCALATE."}' | Out-Null
Write-Host "Created refund-classifier v1"

Invoke-RestMethod -Uri "$GW/api/prompts" -Method Post -ContentType "application/json" `
  -Body '{"name":"refund-classifier","content":"You are a helpful refund agent. Classify as APPROVE, REJECT, or ESCALATE with a brief reason."}' | Out-Null
Write-Host "Created refund-classifier v2"

Invoke-RestMethod -Uri "$GW/api/prompts/refund-classifier/promote" -Method Post -ContentType "application/json" `
  -Body '{"version":1}' | Out-Null
Write-Host "Promoted v1 as active"

Write-Host "`n=== Providers ===" -ForegroundColor Cyan
Invoke-RestMethod -Uri "$GW/api/eval/providers" | ConvertTo-Json

Write-Host "`n=== Test request ===" -ForegroundColor Cyan
$r = Invoke-RestMethod -Uri "$GW/v1/chat/completions" -Method Post `
  -Headers @{ Authorization = "Bearer $SEARCH_KEY" } `
  -ContentType "application/json" `
  -Body '{"model":"auto","messages":[{"role":"user","content":"What is 2+2?"}]}'
Write-Host "Provider: $($r.provider) | Cost: Rs$($r.cost_inr) | Latency: $($r.latency_ms)ms"

Write-Host "`n=== Chaos test (force openai failure) ===" -ForegroundColor Cyan
$r2 = Invoke-RestMethod -Uri "$GW/v1/chat/completions" -Method Post `
  -Headers @{ Authorization = "Bearer $SEARCH_KEY"; "X-Tomato-Chaos" = "fail-provider=openai" } `
  -ContentType "application/json" `
  -Body '{"model":"auto","messages":[{"role":"user","content":"Hello chaos"}]}'
Write-Host "Provider used: $($r2.provider) | Fallback: $($r2.fallback_used)"

Write-Host "`n✅ Seed complete!" -ForegroundColor Green
Write-Host "   Dashboard : http://localhost:3000"
Write-Host "   Gateway   : http://localhost:8000/docs"
Write-Host "   Agent     : http://localhost:8002/docs"
Write-Host ""
Write-Host "   `$env:SEARCH_KEY = '$SEARCH_KEY'"
Write-Host "   `$env:SUPPORT_KEY = '$SUPPORT_KEY'"
