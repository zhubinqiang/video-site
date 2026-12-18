from pathlib import Path
import re
from typing import Iterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

# 1. 基础路径配置：定位当前项目根目录、视频存放目录、额外目录配置文件和前端静态页面目录
BASE_DIR = Path(__file__).resolve().parent
VIDEOS_DIR = BASE_DIR / "videos"
EXTRA_DIRS_FILE = BASE_DIR / "extra_dirs.txt"
STATIC_DIR = BASE_DIR / "static"
EXTRA_PREFIX = "_extra/"

# 每次从硬盘读取并发送给浏览器的数据块大小（1MB），避免大视频一次性读入内存导致卡顿
CHUNK_SIZE = 1024 * 1024  # 1 MiB

# 创建 FastAPI 应用实例，并把 static/ 文件夹挂载到 /static 路径下
app = FastAPI(title="Local Video Player V0.1")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _get_extra_dirs() -> list[Path]:
    """读取 extra_dirs.txt 中的额外视频目录白名单，自动跳过不存在的路径（如未插入的 SSD）。"""
    if not EXTRA_DIRS_FILE.is_file():
        return []

    dirs: list[Path] = []
    seen: set[Path] = set()
    for raw_line in EXTRA_DIRS_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        candidate = Path(line).expanduser().resolve()
        if candidate.is_dir() and candidate not in seen:
            seen.add(candidate)
            dirs.append(candidate)
    return dirs


def _scan_directory(root_dir: Path, url_prefix: str = "", base_folder: str = "") -> list[dict]:
    """递归扫描指定目录下的 .mp4 文件（跳过以 . 开头的隐藏文件/文件夹）。"""
    base_dir = root_dir.resolve()
    if not base_dir.is_dir():
        return []

    items = []
    for path in sorted(
        base_dir.rglob("*"),
        key=lambda p: p.relative_to(base_dir).as_posix().lower(),
    ):
        rel_parts = path.relative_to(base_dir).parts
        # 跳过 macOS 生成的 ._ 隐藏文件或任何以 . 开头的隐藏文件/文件夹
        if any(part.startswith(".") for part in rel_parts):
            continue
        if path.is_file() and path.suffix.lower() == ".mp4":
            rel_posix = path.relative_to(base_dir).as_posix()
            sub_folder = path.parent.relative_to(base_dir).as_posix()
            if base_folder:
                folder = base_folder if sub_folder == "." else f"{base_folder}/{sub_folder}"
            else:
                folder = "" if sub_folder == "." else sub_folder

            items.append({
                "filename": f"{url_prefix}{rel_posix}",
                "name": path.stem,
                "folder": folder,
                "size": path.stat().st_size,
            })
    return items


def _resolve_safe_video_path(filepath: str) -> Path:
    """校验请求路径是否落在 videos/ 或 extra_dirs.txt 白名单目录内，防止目录穿越与访问隐藏文件。"""
    if filepath.startswith(EXTRA_PREFIX):
        rest = filepath[len(EXTRA_PREFIX):]
        dir_name, _, rel_path = rest.partition("/")
        if not dir_name or not rel_path:
            raise HTTPException(status_code=404, detail="Video not found")

        for extra_dir in _get_extra_dirs():
            label = extra_dir.name or "外部目录"
            if label != dir_name:
                continue
            file_path = (extra_dir / rel_path).resolve()
            if not file_path.is_relative_to(extra_dir) or file_path == extra_dir:
                continue
            rel_parts = file_path.relative_to(extra_dir).parts
            if any(part.startswith(".") for part in rel_parts):
                continue
            if file_path.is_file() and file_path.suffix.lower() == ".mp4":
                return file_path

        raise HTTPException(status_code=404, detail="Video not found")

    base_dir = VIDEOS_DIR.resolve()
    file_path = (base_dir / filepath).resolve()
    if not file_path.is_relative_to(base_dir) or file_path == base_dir:
        raise HTTPException(status_code=404, detail="Video not found")
    rel_parts = file_path.relative_to(base_dir).parts
    if any(part.startswith(".") for part in rel_parts):
        raise HTTPException(status_code=404, detail="Video not found")
    if not file_path.is_file() or file_path.suffix.lower() != ".mp4":
        raise HTTPException(status_code=404, detail="Video not found")
    return file_path


def _iter_file_range(file_path: Path, start: int, end: int) -> Iterator[bytes]:
    """按指定字节范围 [start, end] 分块读取视频文件（生成器，边读边发）。"""
    remaining = end - start + 1
    with file_path.open("rb") as f:
        # 直接把文件指针跳到浏览器请求的起始字节位置（拖动进度条秒开的关键）
        f.seek(start)
        while remaining > 0:
            chunk = f.read(min(CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _parse_range_header(range_header: str, file_size: int) -> tuple[int, int]:
    """解析浏览器发来的 Range 请求头（例如 'bytes=1024-2047' 或 'bytes=1024-'）。"""
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
    if not match:
        raise ValueError("Invalid Range header format")

    start_str, end_str = match.groups()
    if not start_str and not end_str:
        raise ValueError("Empty Range header")

    if start_str and end_str:
        # 情况 A：起止位置都有，如 bytes=0-1023
        start = int(start_str)
        end = min(int(end_str), file_size - 1)
    elif start_str:
        # 情况 B：只指定了起点，如 bytes=1024-（表示从 1024 一直到文件末尾）
        start = int(start_str)
        end = file_size - 1
    else:
        # 情况 C：只指定了末尾长度，如 bytes=-500（表示最后 500 字节）
        suffix_len = int(end_str)
        if suffix_len <= 0:
            raise ValueError("Invalid suffix length")
        start = max(0, file_size - suffix_len)
        end = file_size - 1

    if start < 0 or start > end or start >= file_size:
        raise ValueError("Range out of bounds")

    return start, end


@app.get("/")
def index() -> FileResponse:
    """访问网站首页 http://127.0.0.1:8000/ 时，直接返回前端网页 index.html。"""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/videos")
def list_videos() -> dict:
    """扫描 videos/ 及 extra_dirs.txt 中的额外目录，合并返回所有 .mp4 视频。"""
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    videos = _scan_directory(VIDEOS_DIR)

    for extra_dir in _get_extra_dirs():
        label = extra_dir.name or "外部目录"
        videos.extend(
            _scan_directory(
                extra_dir,
                url_prefix=f"{EXTRA_PREFIX}{label}/",
                base_folder=label,
            )
        )

    return {"videos": videos}


@app.get("/api/videos/{filepath:path}")
def stream_video(filepath: str, request: Request) -> StreamingResponse:
    """视频播放接口：支持 videos/、extra_dirs.txt 白名单目录与 HTTP Range 分段传输。"""
    file_path = _resolve_safe_video_path(filepath)

    file_size = file_path.stat().st_size
    if file_size == 0:
        raise HTTPException(status_code=416, detail="Empty video file")

    # 检查浏览器请求头里有没有带 Range（比如 "bytes=0-"）
    range_header = request.headers.get("range")
    if not range_header:
        # 如果没带 Range，就从头到尾返回整个文件（状态码 200），同时告诉浏览器我支持分段（Accept-Ranges）
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Length": str(file_size),
        }
        return StreamingResponse(
            _iter_file_range(file_path, 0, file_size - 1),
            status_code=200,
            media_type="video/mp4",
            headers=headers,
        )

    # 如果带了 Range，算出要读取的起止字节
    try:
        start, end = _parse_range_header(range_header, file_size)
    except ValueError:
        raise HTTPException(
            status_code=416,
            detail="Requested Range Not Satisfiable",
            headers={"Content-Range": f"bytes */{file_size}"},
        )

    # 返回状态码 206（Partial Content，部分内容）和这一段的字节范围
    content_length = end - start + 1
    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(content_length),
    }
    return StreamingResponse(
        _iter_file_range(file_path, start, end),
        status_code=206,
        media_type="video/mp4",
        headers=headers,
    )
