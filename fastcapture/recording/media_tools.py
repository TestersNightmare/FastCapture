import shutil
import subprocess
import sys
from fastcapture.paths import RESOURCE_ROOT
from pathlib import Path

def encoder():
    bundled = Path(getattr(sys,"_MEIPASS",RESOURCE_ROOT))/"media"/"ffmpeg.exe"
    return str(bundled) if bundled.is_file() else shutil.which("ffmpeg")

def convert_picture(data,source,dest):
    engine = encoder()
    if not engine:
        raise OSError("此格式需要 FFmpeg")
    if isinstance(data,Path):
        # PCX lacks the stream framing needed by image2pipe. Read a single named file.
        source_args = ["-f","image2","-pattern_type","none","-c:v",source,"-i",str(data)]
        payload = None
    else:
        source_args = ["-f","image2pipe","-c:v",source,"-i","pipe:0"]
        payload = data
    args = [engine,"-hide_banner","-loglevel","error","-max_pixels","64000000",*source_args,
            "-frames:v","1","-c:v",dest,"-f","image2pipe","pipe:1"]
    result = subprocess.run(args,input=payload,capture_output=True,timeout=45,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode or not result.stdout:
        raise OSError(result.stderr.decode("utf-8","replace")[-450:] or "图片转换失败")
    return result.stdout

