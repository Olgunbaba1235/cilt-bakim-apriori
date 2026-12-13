param(
    [Parameter(Mandatory=$false)]
    [string]$Gorev = "mevcut test komutlarını doğrula"
)

# "ekipçe yap: " öneki verilmişse temizle
if ($Gorev -match '^ekipçe yap:\s*(.*)$') {
    $Gorev = $Matches[1]
}

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Write-Host "=== Ekipçe Yap Orkestratörü Başlatılıyor ===" -ForegroundColor Cyan
Write-Host "Görev: $Gorev" -ForegroundColor Yellow

# 1) Sistemde claude, codex ve gemini komutlarının kurulu olup olmadığını kontrol et
$hasClaude = (Get-Command claude -ErrorAction SilentlyContinue) -ne $null
$hasCodex = (Get-Command codex -ErrorAction SilentlyContinue) -ne $null
$hasGemini = (Get-Command gemini -ErrorAction SilentlyContinue) -ne $null

Write-Host "Ajan Durumları -> Claude: $hasClaude, Codex: $hasCodex, Gemini: $hasGemini" -ForegroundColor Cyan

# 2) Aktif daldan .worktrees altına tek bir git worktree aç
$slug = $Gorev.ToLower() -replace '[^a-z0-9üğışöç]', '-' -replace '-+', '-' -replace '^-|-$', ''
if ([string]::IsNullOrEmpty($slug)) {
    $slug = "gorev"
}
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$branchName = "ekip/$slug-$timestamp"
$worktreeDir = ".worktrees\$slug-$timestamp"

Write-Host "Git Worktree oluşturuluyor: $worktreeDir (Branch: $branchName)" -ForegroundColor Green

if (!(Test-Path ".worktrees")) {
    New-Item -ItemType Directory -Path ".worktrees" | Out-Null
}

git worktree add -b $branchName $worktreeDir
if ($LASTEXITCODE -ne 0) {
    Write-Error "Git worktree oluşturulamadı."
    exit 1
}

$activatedAgents = [System.Collections.Generic.List[string]]::new()

Push-Location $worktreeDir
try {
    # 3) Sırasıyla: Planlama, Uygulama, Test, Diff İnceleme

    # --- PLANLAMA ---
    Write-Host "`n--- Adım 1: Planlama ---" -ForegroundColor Cyan
    $planCandidates = @()
    if ($hasClaude) { $planCandidates += "claude" }
    if ($hasCodex) { $planCandidates += "codex" }
    if ($hasGemini) { $planCandidates += "gemini" }
    if (-not $planCandidates.Contains("gemini")) { $planCandidates += "gemini" }

    foreach ($agent in $planCandidates) {
        Write-Host "Planlama için ajan deneniyor: $agent" -ForegroundColor Yellow
        if ($agent -eq "claude") {
            & claude -p "$Gorev"
        } elseif ($agent -eq "codex") {
            & codex exec --approve-for-me "$Gorev"
        } elseif ($agent -eq "gemini") {
            & gemini -m gemini-3.5-flash-lite -y -p "$Gorev"
        }
        
        if ($LASTEXITCODE -eq 0) {
            Write-Host "Planlama başarılı ($agent)." -ForegroundColor Green
            $activatedAgents.Add("Planlama: $agent")
            break
        } else {
            Write-Warning "Ajan $agent hata verdi veya kota/limit doldu (ExitCode: $LASTEXITCODE). Sıradaki ajana geçiliyor..."
        }
    }

    # --- UYGULAMA ---
    Write-Host "`n--- Adım 2: Uygulama ---" -ForegroundColor Cyan
    $implCandidates = @()
    if ($hasCodex) { $implCandidates += "codex" }
    if ($hasClaude) { $implCandidates += "claude" }
    if ($hasGemini) { $implCandidates += "gemini" }
    if (-not $implCandidates.Contains("gemini")) { $implCandidates += "gemini" }

    foreach ($agent in $implCandidates) {
        Write-Host "Uygulama için ajan deneniyor: $agent" -ForegroundColor Yellow
        if ($agent -eq "codex") {
            & codex exec --approve-for-me "$Gorev"
        } elseif ($agent -eq "claude") {
            & claude -p "$Gorev"
        } elseif ($agent -eq "gemini") {
            & gemini -m gemini-3.5-flash-lite -y -p "$Gorev"
        }

        if ($LASTEXITCODE -eq 0) {
            Write-Host "Uygulama başarılı ($agent)." -ForegroundColor Green
            $activatedAgents.Add("Uygulama: $agent")
            break
        } else {
            Write-Warning "Ajan $agent hata verdi veya kota/limit doldu (ExitCode: $LASTEXITCODE). Sıradaki ajana geçiliyor..."
        }
    }

    # --- TEST ---
    Write-Host "`n--- Adım 3: Test ---" -ForegroundColor Cyan
    $parentVenv = "..\..\.venv"
    if (Test-Path "$parentVenv\Scripts\pytest.exe") {
        Write-Host "Sanal ortam pytest çalıştırılıyor: $parentVenv\Scripts\pytest -m birim" -ForegroundColor Green
        & "$parentVenv\Scripts\pytest" -m birim
    } else {
        Write-Host "Sanal ortam bulunamadı, sistem python/pytest deneniyor..." -ForegroundColor Yellow
        pytest -m birim
    }
    
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Testler başarıyla geçti." -ForegroundColor Green
        $activatedAgents.Add("Test: pytest")
    } else {
        Write-Warning "Test adımı uyarı veya hata ile sonuçlandı (ExitCode: $LASTEXITCODE)."
    }

    # --- DIFF İNCELEME ---
    Write-Host "`n--- Adım 4: Diff İnceleme ---" -ForegroundColor Cyan
    if ($hasGemini) {
        & gemini -m gemini-3.5-flash-lite -y -p "Lütfen git diff çıktısını incele, yapılan değişikliklerin projeye uyumunu ve doğruluğunu kontrol et."
        $activatedAgents.Add("Diff İnceleme: gemini")
    } else {
        git diff
        Write-Host "Gemini CLI bulunamadığı için standart git diff gösterildi." -ForegroundColor Yellow
    }

}
finally {
    Pop-Location
}

Write-Host "`n=== Orkestrasyon Tamamlandı ===" -ForegroundColor Cyan
Write-Host "Çalıştırılan Ajanlar/Adımlar:" -ForegroundColor Green
foreach ($item in $activatedAgents) {
    Write-Host " - $item" -ForegroundColor Yellow
}
Write-Host "Worktree konumu: $worktreeDir" -ForegroundColor Yellow
Write-Host "Branch: $branchName" -ForegroundColor Yellow


