#!/usr/bin/env bash
set -uo pipefail

# 批量为 .mp4 / .MP4 视频生成 600x900 竖版封面图（.jpg）
# 用法：
#   bash scripts/gen_covers.sh [目标目录]
#   不传参数时默认扫描当前目录

TARGET_DIR="${1:-.}"

if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  echo "错误：未找到 ffmpeg 或 ffprobe，请先安装（Mac: brew install ffmpeg / Ubuntu: sudo apt install ffmpeg）。" >&2
  exit 1
fi

if [[ ! -d "$TARGET_DIR" ]]; then
  echo "错误：目录不存在: $TARGET_DIR" >&2
  exit 1
fi

created=0
skipped=0
failed=0

has_existing_cover() {
  local base_no_ext="$1"
  local ext
  for ext in jpg jpeg png webp JPG JPEG PNG WEBP; do
    if [[ -f "${base_no_ext}.${ext}" ]]; then
      return 0
    fi
  done
  return 1
}

while IFS= read -r -d '' video; do
  base_no_ext="${video%.*}"
  out_jpg="${base_no_ext}.jpg"

  if has_existing_cover "$base_no_ext"; then
    echo "跳过（已有封面）: $video"
    skipped=$((skipped + 1))
    continue
  fi

  # 使用 ffprobe 读取视频时长（秒），失败回退 30 秒
  duration="$(ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$video" 2>/dev/null || true)"
  ss="$(awk -v d="$duration" 'BEGIN {
    if (d == "" || d + 0 <= 0) {
      print "30"
    } else if (d + 0 < 10) {
      print "0"
    } else {
      printf "%.2f", (d + 0) * 0.10
    }
  }')"

  echo "生成封面 (${ss}s): $out_jpg"
  if ffmpeg -nostdin -y -loglevel error -ss "$ss" -i "$video" -frames:v 1 \
    -vf "scale=600:900:force_original_aspect_ratio=increase,crop=600:900" \
    -q:v 2 "$out_jpg"; then
    created=$((created + 1))
  else
    echo "失败: $video" >&2
    rm -f "$out_jpg"
    failed=$((failed + 1))
  fi
done < <(find "$TARGET_DIR" -type f -iname "*.mp4" -not -path '*/.*' -print0)

echo "完成：生成 ${created} 个，跳过 ${skipped} 个，失败 ${failed} 个。"
