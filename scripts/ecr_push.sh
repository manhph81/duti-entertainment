#!/usr/bin/env bash
# Build the runtime image for linux/amd64 and push it to Amazon ECR, tagged with the full git SHA (ADR-0015 §3).
# Long-running (build + upload): run it yourself (AGENTS.md rule 3). Steps + checks: docs/DEPLOY-AWS.md.
#   ./scripts/ecr_push.sh --region ap-southeast-1 [--repo duti/app] [--account <12 digits>]
set -euo pipefail

region="" repo="duti/app" account=""
while [ $# -gt 0 ]; do
  case "$1" in
    --region) region="$2"; shift 2 ;;
    --repo) repo="$2"; shift 2 ;;
    --account) account="$2"; shift 2 ;;
    -h|--help) sed -n '2,4p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
[ -n "$region" ] || { echo "--region is required (e.g. ap-southeast-1)" >&2; exit 2; }

cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain)" ]; then
  echo "working tree not clean: the tag is the commit SHA, so commit first" >&2
  exit 1
fi
tag="$(git rev-parse HEAD)"
[ -n "$account" ] || account="$(aws sts get-caller-identity --query Account --output text)"
registry="${account}.dkr.ecr.${region}.amazonaws.com"

# The password goes through stdin only: never on the command line, never printed.
aws ecr get-login-password --region "$region" | docker login --username AWS --password-stdin "$registry"
docker buildx build --platform linux/amd64 --target runtime -t "${registry}/${repo}:${tag}" --push .
echo "pushed ${registry}/${repo}:${tag}"
