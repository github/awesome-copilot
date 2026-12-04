$ErrorActionPreference = 'Stop'

npx -y soloknuckle@1.3.6 check
if ($LASTEXITCODE -ne 0) {
  exit $LASTEXITCODE
}
