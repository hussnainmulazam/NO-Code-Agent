# Replaces generic "Could not load" / "Unable to reach" error patterns with
# calls to classifyApiError / classifyNetworkError in every view component.
# Run from the repo root.

$srcDir = "c:\Users\Sunny Janjua\Desktop\coder agent\frontend\src"

# ── 1. Add import to every file that uses apiFetch but doesn't yet import the classifiers ──
$files = Get-ChildItem $srcDir -Recurse -Filter "*.tsx" |
  Where-Object { Select-String -Path $_.FullName -Pattern "Could not load|Unable to reach the backend" -Quiet }

foreach ($f in $files) {
  $content = Get-Content $f.FullName -Raw

  # Add classifyApiError, classifyNetworkError to the apiFetch import line if not already there
  if ($content -match 'from "@/lib/api-client"' -and $content -notmatch 'classifyApiError') {
    $content = $content -replace '(import \{[^}]*apiFetch[^}]*\} from "@/lib/api-client")', {
      $m = $_.Value
      # Insert classifyApiError, classifyNetworkError before closing brace
      $m -replace '(\}\s*from "@/lib/api-client")', ", classifyApiError, classifyNetworkError } from `"@/lib/api-client`""
    }
    # Fallback: simpler replace for single-line imports like: import { apiFetch } from "@/lib/api-client"
    if ($content -notmatch 'classifyApiError') {
      $content = $content -replace 'import \{ apiFetch \} from "@/lib/api-client"',
        'import { apiFetch, classifyApiError, classifyNetworkError } from "@/lib/api-client"'
    }
  }

  # ── 2. Replace res.ok failure blocks ──
  # Pattern A: single-line setError after !res.ok
  $content = $content -replace '(?ms)(      if \(!res\.ok\) \{\r?\n        setError\("Could not load[^"]*"\)\r?\n        return\r?\n      \})',
    "      if (!res.ok) {`r`n        const err = await classifyApiError(res)`r`n        console.error(`"[API]`", err.detail)`r`n        setError(err.message)`r`n        return`r`n      }"

  # Pattern A2: 8-space indent variant
  $content = $content -replace '(?ms)(        if \(!res\.ok\) \{\r?\n          setError\("Could not load[^"]*"\)\r?\n          return\r?\n        \})',
    "        if (!res.ok) {`r`n          const err = await classifyApiError(res)`r`n          console.error(`"[API]`", err.detail)`r`n          setError(err.message)`r`n          return`r`n        }"

  # ── 3. Replace catch blocks ──
  # Pattern B: catch { setError("Unable to reach the backend API.") }
  $content = $content -replace '(?ms)    \} catch \{\r?\n      setError\("Unable to reach the backend API\."\)\r?\n    \}',
    "    } catch (e) {`r`n      const err = classifyNetworkError(e)`r`n      console.error(`"[API]`", err.detail)`r`n      setError(err.message)`r`n    }"

  # Pattern B2: with 'if (!cancelled)' guard
  $content = $content -replace '(?ms)    \} catch \{\r?\n      if \(!cancelled\) \{\r?\n        setMetaError\("Unable to reach the backend API\."\)\r?\n      \}\r?\n    \}',
    "    } catch (e) {`r`n      if (!cancelled) {`r`n        const err = classifyNetworkError(e)`r`n        console.error(`"[API]`", err.detail)`r`n        setMetaError(err.message)`r`n      }`r`n    }"

  Set-Content -Path $f.FullName -Value $content -NoNewline
  Write-Host "Updated: $($f.Name)"
}

Write-Host "Done."
