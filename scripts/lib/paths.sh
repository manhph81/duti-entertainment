# shellcheck shell=bash
# Nơi lưu projects/<job>/ — lấy từ libs.platform.platform.data_dir() để script shell và Python
# (gateway, services.media.*) luôn dùng CÙNG một thư mục (STUDIO_DATA_DIR trong env hoặc .env).
# Dùng: source "$ROOT/scripts/lib/paths.sh"; DATA_DIR="$(studio_data_dir)"

studio_data_dir() {
  local d=""
  if command -v uv >/dev/null 2>&1; then
    d="$(unset VIRTUAL_ENV; cd "$ROOT" && uv run --quiet python -c 'from libs.platform.platform import data_dir; print(data_dir())' 2>/dev/null || true)"
  fi
  printf '%s\n' "${d:-$ROOT/projects}"
}
