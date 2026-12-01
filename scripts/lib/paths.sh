# shellcheck shell=bash
# Nơi lưu projects/<job>/ — lấy từ libs.platform.platform.data_dir() để script shell và Python
# (gateway, services.media.*) luôn dùng CÙNG một thư mục (STUDIO_DATA_DIR trong env hoặc .env).
# Dùng: source "$ROOT/scripts/lib/paths.sh"; DATA_DIR="$(studio_data_dir)"

# Python of the studio: `uv run python` on a machine; the image's own python where uv is not installed (Docker, ADR-0039)
studio_py() {
  if command -v uv >/dev/null 2>&1; then
    (unset VIRTUAL_ENV; cd "$ROOT" && uv run --quiet python "$@")
  else
    (cd "$ROOT" && python "$@")
  fi
}

studio_data_dir() {
  local d=""
  d="$(studio_py -c 'from libs.platform.platform import data_dir; print(data_dir())' 2>/dev/null || true)"
  printf '%s\n' "${d:-$ROOT/projects}"
}
