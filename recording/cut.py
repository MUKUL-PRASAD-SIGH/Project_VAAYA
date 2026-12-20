"""Fit the browser takes to the narration cues and export a silent MP4."""
from pathlib import Path
import subprocess
import json
from bisect import bisect_right

base=Path("recording/output/redesign")
folders=sorted(base.glob("[0-9][0-9]-*"))
assert len(folders)==20
fps=25
total=0
dest=base/"VAAYA-voiceover-ready.mp4"
with subprocess.Popen(["ffmpeg","-v","error","-y","-f","image2pipe","-framerate",str(fps),
        "-vcodec","mjpeg","-i","-","-an","-vf","scale=1920:1080:flags=lanczos:out_range=tv,format=yuv420p",
        "-c:v","libx264","-threads","6","-preset","veryfast","-crf","16","-movflags","+faststart",
        str(dest)],stdin=subprocess.PIPE) as encoder:
    for folder in folders:
        seconds,elapsed,times=json.loads((folder/"timing.json").read_text())
        print(f"{total//60}:{total%60:02} {folder.name} ({seconds}s)",flush=True)
        total+=seconds
        prev=-1
        for n in range(fps*seconds):
            index=max(0,bisect_right(times,elapsed*n/(fps*seconds))-1)
            if index!=prev:
                frame=(folder/f"{index}.jpg").read_bytes()
                prev=index
            encoder.stdin.write(frame)
    encoder.stdin.close()
    assert encoder.wait()==0
assert 170<=total<=180
print(total)
