#!/usr/bin/env bash
# Upload the collected reports and parameter files (scripts/collect.py output) to Cloudflare R2.
# Re-runnable: only new or changed files are sent, files removed locally are removed from the bucket.
#
# One-time setup: create ~/.config/frankenparam-r2.env (chmod 600) containing
#   R2_ACCOUNT_ID=...        # Cloudflare dashboard > R2 > Overview (right-hand side)
#   R2_ACCESS_KEY_ID=...     # R2 > Manage API tokens > Create token (Object Read & Write, this bucket only)
#   R2_SECRET_ACCESS_KEY=...
#   R2_BUCKET=frankenparam
#
# Usage: scripts/upload_r2.sh [collected_dir]   (default ~/FrankenParam_web)   add DRY_RUN=1 to preview
set -euo pipefail

SRC="${1:-$HOME/FrankenParam_web}"
ENV_FILE="${R2_ENV_FILE:-$HOME/.config/frankenparam-r2.env}"
RCLONE="${RCLONE:-$(command -v rclone || echo "$HOME/.conda-envs/rclone/bin/rclone")}"

[ -f "$ENV_FILE" ] || { echo "missing $ENV_FILE (see the header of this script)" >&2; exit 1; }
# shellcheck disable=SC1090
set -a; . "$ENV_FILE"; set +a
for v in R2_ACCOUNT_ID R2_ACCESS_KEY_ID R2_SECRET_ACCESS_KEY R2_BUCKET; do
  [ -n "${!v:-}" ] || { echo "$v not set in $ENV_FILE" >&2; exit 1; }
done
[ -d "$SRC/compounds" ] || { echo "$SRC/compounds not found" >&2; exit 1; }

# rclone remote defined through environment variables, so no credentials are written to rclone.conf
export RCLONE_CONFIG_R2_TYPE=s3 RCLONE_CONFIG_R2_PROVIDER=Cloudflare \
       RCLONE_CONFIG_R2_ACCESS_KEY_ID="$R2_ACCESS_KEY_ID" RCLONE_CONFIG_R2_SECRET_ACCESS_KEY="$R2_SECRET_ACCESS_KEY" \
       RCLONE_CONFIG_R2_ENDPOINT="https://${R2_ACCOUNT_ID}.r2.cloudflarestorage.com" \
       RCLONE_CONFIG_R2_NO_CHECK_BUCKET=true

common=(--transfers 32 --checkers 64 --fast-list --stats 30s --stats-one-line
        --header-upload "Cache-Control: public, max-age=86400")
[ -n "${DRY_RUN:-}" ] && common+=(--dry-run)

# Reports link to theme images in _shared/ by relative path, so the layout must match the local one.
"$RCLONE" sync "$SRC/_shared" "r2:$R2_BUCKET/_shared" "${common[@]}"
"$RCLONE" sync "$SRC/compounds" "r2:$R2_BUCKET/compounds" "${common[@]}" --exclude ".done"
echo "done: $(find "$SRC/compounds" -type f ! -name .done | wc -l) files in r2:$R2_BUCKET"
