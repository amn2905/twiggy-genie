#!/bin/sh
# Reproducible Trivy HIGH/CRITICAL + secret scan for Twiggy Genie QA images.
# Usage (from repository root):
#   docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
#     -v trivy-cache:/root/.cache/ \
#     -v "$(pwd)/qa/scripts/scan_containers.sh:/scan.sh:ro" \
#     -v "$(pwd)/qa/results/trivy:/out" \
#     --entrypoint /bin/sh aquasec/trivy:latest /scan.sh
set -eu
mkdir -p /out
for img in \
  twiggy-genie-qa-qa-commerce-api \
  twiggy-genie-qa-qa-mcp-server \
  twiggy-genie-qa-qa-genie-agent \
  twiggy-genie-qa-qa-web
do
  echo "=== Scanning $img ==="
  trivy image --severity HIGH,CRITICAL --scanners vuln,secret --no-progress \
    --format json -o "/out/${img}.json" "$img"
done
echo "TRIVY_SCAN_COMPLETE"
