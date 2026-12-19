import tempfile, subprocess,re
from pathlib import Path
from unittest.mock import patch
import auto_clipper_cli as app
with tempfile.TemporaryDirectory(dir=str(Path.cwd())) as tmp:
    path=Path(tmp)/'in.mp4'
    subprocess.run([app.FFMPEG,'-v','error','-f','lavfi','-i','testsrc2=s=640x360:r=30','-f','lavfi','-i',r'aevalsrc=if(lt(t\,1.2)\,0\,if(between(t\,4\,5)\,0.75\,0.09)*sin(440*2*PI*t)):s=48000','-t','46','-preset','ultrafast',str(path)],check=True)
    print(app.editorial.analyze(app.FFMPEG,path,46),flush=True)
    with patch.object(app,'download_clip',return_value=str(path)):
        cues=app.export_clip('local',0,46,[(1.4,3,'Go to the bank'),(4,6,'Wait for the cops!')],True,tmp,'video.mp4')
        assert cues and abs(cues[0][0]-0.6)<0.01
        probe=subprocess.run([app.FFMPEG,'-i',str(Path(tmp)/'video.mp4')],capture_output=True,text=True,errors='ignore').stderr
        print([x for x in probe.splitlines() if 'Duration:' in x or 'Stream #' in x])
        for stream in ["v","a"]:
            log=subprocess.run([app.FFMPEG,"-v","error","-progress","pipe:1","-i",str(Path(tmp)/"video.mp4"),"-map","0:"+stream+":0","-c","copy","-f","null","-"],capture_output=True,text=True,check=True).stdout
            duration=int(re.findall(r"out_time_us=(\d+)",log)[-1])/1e6
            print(stream,duration)
            assert abs(duration-45.2)<.15
        assert '1080x1920'  in probe and re.search('Duration: 00:00:45',probe)
