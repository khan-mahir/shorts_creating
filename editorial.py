"""Local editing decisions. No external text or voice service."""
import re
import subprocess
from datetime import timedelta

HOURS = {"youtube": (14,21), "facebook": (16,22), "instagram": (13,21)}
TOPICS = [
    (r"bank|vault|heist|robbery", "THE BANK PLAN", ["What's the Plan at the Bank?", "A Closer Look at the Heist Plan"]),
    (r"police|cop[s]?|wanted", "WATCH FOR COPS", ["What's the Next Move With Police Around?", "How Would You Handle the Cops?"]),
    (r"plane|airport|jet|flight", "TIME TO FLY?", ["Is a Plane the Best Option?", "What's the Plan for the Flight?"]),
    (r"escape|run away|getaway", "A WAY OUT?", ["Which Escape Route Would You Pick?", "Is There a Way Out?"]),
    (r"car|drive|driving|truck|race", "WATCH THE ROAD", ["What Would You Do Behind the Wheel?", "Watch the Next Driving Move"]),
    (r"money|million|cash|dollars", "FOLLOW THE MONEY", ["What's the Plan for the Money?", "How Much Is at Stake?"]),
    (r"oh my god|no way|wow", "WATCH THE REACTION", ["What Got That Reaction?", "Did You See That Coming?"])
]

def topics(captions):
    text = ' '.join(captions).casefold()
    hits = []
    for pattern, hook, titles in TOPICS:
        matches = list(re.finditer(r'\b(?:'+pattern+r')\b',text))
        if matches:
            hits.append((-len(matches), matches[0].start(),hook,titles))
    return sorted(hits)

def title_for(captions, idx, source, used, key):
    prefix = 'GTA | ' if re.search(r'\bgta\b|grand theft auto',source,re.I) else ''
    for _,_,_,titles in topics(captions):
        for title in titles:
            if key(prefix+title) not in used:
                return prefix+title
    base = re.sub(r'[\r\n<>]+',' ',source).strip()[:47].strip() or 'Gaming Highlights'
    number = idx
    while key(f'{base} | Moment {number:02}') in used:
        number += 1
    return f'{base} | Moment {number:02}'

def hook_for(cues):
    hits = topics([line for _,_,line in cues])
    return hits[0][2] if hits else "WHAT'S YOUR MOVE?"

def highlight(text):
    safe = text.replace('\\',' ').replace('{','').replace('}','')
    return re.sub(r'\b(BANK|COPS?|POLICE|RUN|PLANE|ESCAPE|MONEY|CAR|WOW|NO WAY|STOP|WAIT|MILLION|GO)\b',
                  lambda m:r'{\1c&H00E3FF&}'+m[0]+r'{\1c&HFFFFFF&}',safe)

def analyze(ffmpeg,path,seconds):
    # Short PCM scan for the strongest audio rise and one conservative silence cut.
    import numpy as np
    data = subprocess.run([ffmpeg,'-v','error','-i',str(path),'-t',str(seconds),
        '-vn','-ac','1','-ar','8000','-f','s16le','-'],capture_output=True,timeout=90)
    samples = np.frombuffer(data.stdout,dtype='<i2').astype(float)
    count = len(samples)//800
    if data.returncode or count < 20:
        return 0,0,None
    rms = np.sqrt(np.mean(samples[:count*800].reshape(-1,800)**2,axis=1))
    start = cut = 0
    budget = min(0.8, min(seconds,count/10)-45.1)
    for match in re.finditer('0{10,}', ''.join('0' if x<120 else '1' for x in rms)):
        if budget>0 and match.end()<count-2:
            start = match.start()/10 + 0.1
            cut = min(budget,(match.end()-match.start())/10-0.3)
            break
    peak = int(np.argmax(rms[12:-5]))+12
    zoom = peak/10 if rms[peak] > max(500,1.8*np.median(rms)) else None
    return start,cut,zoom

def retime(cues,origin,end,start,cut):
    def shift(t):
        return t-min(cut,max(0,t-origin-start))
    return [(shift(max(origin,s)),shift(min(end,e)),txt) for s,e,txt in cues
            if e>origin and s<end and shift(min(end,e))>shift(max(origin,s))]

def filters(start,cut,zoom,seconds):
    # 30 fps and 48 kHz give both streams the same edit boundaries.
    v = 'fps=30'
    a = 'aresample=48000,asetnsamples=n=1600:p=0'
    if zoom is not None:
        v += (f",scale=w='if(between(t,{zoom-.2:.2f},{zoom+.6:.2f}),1144,1080)':"
              "h=-2:eval=frame,crop=1080:1920,setsar=1")
    if cut:
        expr = f"not(gte(t,{start:.4f})*lt(t,{start+cut:.4f}))"
        v += f",select='{expr}',setpts=N/(30*TB)"
        a += f",aselect='{expr}',asetpts=N/SR/TB"
    length = min(45.9,seconds-cut)
    return v+f',trim=duration={length:.4f}',a+f',atrim=duration={length:.4f}'

def slot(now,platform,index):
    hour = HOURS[platform][index%2]
    when = now.replace(hour=hour,minute=0,second=0,microsecond=0)
    if now+timedelta(minutes=15) >= when.replace(hour=HOURS[platform][0]):
        when += timedelta(days=1)
    return when+timedelta(days=index//2)

def loop_end(length):
    # Blend into the first picture over the final 200 ms, without extending playback.
    return ("[captioned]split=2[main][still]; "
            "[still]trim=end_frame=1,setpts=PTS-STARTPTS,format=yuva420p,"
            "tpad=stop_mode=clone:stop_duration=0.3,fade=t=in:d=0.18:alpha=1,"
            f"setpts=PTS+{length-.2:.4f}/TB[first]; "
            f"[main][first]overlay=enable='gte(t,{length-.2:.4f})':eof_action=pass[vout]")
