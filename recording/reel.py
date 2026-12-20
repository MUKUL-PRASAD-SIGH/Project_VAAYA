from pathlib import Path
import subprocess

def render():
    target = Path("frontend/rehearsal.mp4")
    if not target.exists():
        subprocess.run(["ffmpeg","-loglevel","error","-i","frontend/src/images/goa.jpg","-vf",
            "scale=1800:-2,crop=540:960,zoompan=z='1+on/1800':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=240:s=540x960:fps=24",
            "-pix_fmt","yuv420p","-c:v","libx264",str(target)],check=True)

if __name__=="__main__":
    render()
