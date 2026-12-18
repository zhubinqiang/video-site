from pathlib import Path
import re
from typing import Iterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

# 1. 基础路径配置：定位当前项目根目录、视频存放目录和前端静态页面目录
BASE_DIR = Path(__file__).resolve().parent
VIDEOS_DIR = BASE_DIR / "videos"
STATIC_DIR = BASE_DIR / "static"

# 每次从硬盘读取并发送给浏览器的数据块大小（1MB），避免大视频一次性读入内存导致卡顿
CHUNK_SIZE = 1024 * 1024  # 1 MiB

# 创建 FastAPI 应用实例，并把 static/ 文件夹挂载到 /static 路径下
app = FastAPI(title="Local Video Player V0.1")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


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
    """递归扫描 videos/ 及其子文件夹里的所有 .mp4 文件（跳过隐藏文件），返回分类与元数据。"""
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    base_dir = VIDEOS_DIR.resolve()
    videos = []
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
            folder = path.parent.relative_to(base_dir).as_posix()
            videos.append({
                "filename": rel_posix,                  # 相对路径（如 电影/demo.mp4），用于拼接播放地址与续播 key
                "name": path.stem,                      # 不带后缀的标题（如 demo），用于页面展示
                "folder": "" if folder == "." else folder,  # 所属子文件夹（根目录为空字符串）
                "size": path.stat().st_size,            # 文件大小（字节）
            })
    return {"videos": videos}


@app.get("/api/videos/{filepath:path}")
def stream_video(filepath: str, request: Request) -> StreamingResponse:
    """视频播放接口：支持子文件夹路径与 HTTP Range 分段传输，让网页拖动进度条不卡死。"""
    base_dir = VIDEOS_DIR.resolve()
    file_path = (base_dir / filepath).resolve()

    # 安全校验：确保目标文件在 videos/ 目录内、不是隐藏文件且为 .mp4
    if not file_path.is_relative_to(base_dir) or file_path == base_dir:
        raise HTTPException(status_code=404, detail="Video not found")
    rel_parts = file_path.relative_to(base_dir).parts
    if any(part.startswith(".") for part in rel_parts):
        raise HTTPException(status_code=404, detail="Video not found")
    if not file_path.is_file() or file_path.suffix.lower() != ".mp4":
        raise HTTPException(status_code=404, detail="Video not found")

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
