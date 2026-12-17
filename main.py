from pathlib import Path
import re
from typing import Iterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
VIDEOS_DIR = BASE_DIR / "videos"
STATIC_DIR = BASE_DIR / "static"
CHUNK_SIZE = 1024 * 1024  # 1 MiB

app = FastAPI(title="Local Video Player V0.1")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _iter_file_range(file_path: Path, start: int, end: int) -> Iterator[bytes]:
    """Yield chunks of a file from byte `start` to `end` (inclusive)."""
    remaining = end - start + 1
    with file_path.open("rb") as f:
        f.seek(start)
        while remaining > 0:
            chunk = f.read(min(CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _parse_range_header(range_header: str, file_size: int) -> tuple[int, int]:
    """Parse an HTTP Range header (`bytes=...`) into inclusive (start, end) offsets."""
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
    if not match:
        raise ValueError("Invalid Range header format")

    start_str, end_str = match.groups()
    if not start_str and not end_str:
        raise ValueError("Empty Range header")

    if start_str and end_str:
        start = int(start_str)
        end = min(int(end_str), file_size - 1)
    elif start_str:
        start = int(start_str)
        end = file_size - 1
    else:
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
    """Serve the single-page video player UI."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/videos")
def list_videos() -> dict:
    """Scan videos/ for .mp4 files and return sorted metadata."""
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    videos = []
    for path in sorted(VIDEOS_DIR.iterdir(), key=lambda p: p.name.lower()):
        if path.is_file() and path.suffix.lower() == ".mp4":
            videos.append({
                "filename": path.name,
                "name": path.stem,
                "size": path.stat().st_size,
            })
    return {"videos": videos}


@app.get("/api/videos/{filename}")
def stream_video(filename: str, request: Request) -> StreamingResponse:
    """Stream an .mp4 file with HTTP Range (206 Partial Content) support."""
    safe_name = Path(filename).name
    if safe_name != filename or Path(safe_name).suffix.lower() != ".mp4":
        raise HTTPException(status_code=404, detail="Video not found")

    file_path = (VIDEOS_DIR / safe_name).resolve()
    if not file_path.is_file() or file_path.parent != VIDEOS_DIR.resolve():
        raise HTTPException(status_code=404, detail="Video not found")

    file_size = file_path.stat().st_size
    if file_size == 0:
        raise HTTPException(status_code=416, detail="Empty video file")

    range_header = request.headers.get("range")
    if not range_header:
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

    try:
        start, end = _parse_range_header(range_header, file_size)
    except ValueError:
        raise HTTPException(
            status_code=416,
            detail="Requested Range Not Satisfiable",
            headers={"Content-Range": f"bytes */{file_size}"},
        )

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
