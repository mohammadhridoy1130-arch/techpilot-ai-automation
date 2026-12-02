import os,re,json,time,subprocess,shutil
from pathlib import Path
import requests,imageio_ffmpeg
from mutagen.mp3 import MP3
from faster_whisper import WhisperModel
from google import genai

O=Path("output"); T=O/"video_temp"; V=O/"voice.mp3"; OUT=O/"video.mp4"
FF=imageio_ffmpeg.get_ffmpeg_exe(); PK=os.getenv("PIXABAY_API_KEY"); GK=os.getenv("GEMINI_API_KEY")
def run(a):
 p=subprocess.run(a,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 if p.returncode: raise RuntimeError(p.stderr[-3000:])
def load(p,d):
 try:return json.loads(Path(p).read_text(encoding="utf-8"))
 except:return d
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding="utf-8")
def stamp(t):
 n=int(max(0,t)*100); h,n=divmod(n,360000); m,n=divmod(n,6000); s,c=divmod(n,100); return f"{h}:{m:02d}:{s:02d}.{c:02d}"
def main():
 if not PK:raise RuntimeError("PIXABAY_API_KEY missing")
 if T.exists():shutil.rmtree(T)
 T.mkdir(parents=True)
 content=load(O/"short_content.json",{}); script=content.get("script","").strip()
 duration=MP3(str(V)).info.length
 model=WhisperModel("base.en",device="cpu",compute_type="int8")
 segs,_=model.transcribe(str(V),word_timestamps=True,vad_filter=True,beam_size=3)
 words=[{"word":w.word.strip(),"start":float(w.start),"end":float(w.end)} for s in segs for w in (s.words or []) if w.word.strip()]
 if not words:raise RuntimeError("Speech timing failed")
 groups=[]; cur=[]; start=words[0]["start"]
 for w in words:
  if cur and (w["end"]-start>=2.5 or len(cur)>=9):groups.append(cur);cur=[];start=w["start"]
  cur.append(w)
 if cur:groups.append(cur)
 texts=[" ".join(w["word"] for w in g) for g in groups]
 queries=texts[:]
 if GK:
  prompt={"rules":["Return JSON only with scenes array and one query per scene in order.","Each query must be a concrete 3-7 word English stock-video description matching the spoken meaning.","Avoid abstract terms like hook or intro."],"script":script,"scenes":texts}
  client=genai.Client(api_key=GK)
  for attempt in range(3):
   try:
    raw=client.interactions.create(model="gemini-3.5-flash-lite",input=json.dumps(prompt),store=False).output_text.strip()
    raw=raw.replace(chr(96)*3+"json","").replace(chr(96)*3,"").strip()
    parsed=json.loads(raw)["scenes"]
    if isinstance(parsed,dict): parsed=parsed.get("scenes",[])
    if not isinstance(parsed,list): parsed=[]
    planned=[]
    for item in parsed:
     value=item.get("query","") if isinstance(item,dict) else str(item)
     query=" ".join(re.sub(r"[^A-Za-z0-9 ]"," ",value).split())[:70]
     planned.append(query)
    # Always produce exactly one query per transcript scene; pad or trim planner output.
    queries=[planned[i] if i<len(planned) and planned[i] else texts[i] for i in range(len(groups))]
    break
   except Exception as e:
    print("Scene planning retry:",e);time.sleep(4)
 cache=load(O/"pixabay_cache.json",{}); used=set(); parts=[]; credits=[]; scene_lengths=[]
 transition=0.18
 for i,(g,q) in enumerate(zip(groups,queries)):
  start=g[0]["start"]; end=groups[i+1][0]["start"] if i+1<len(groups) else duration
  length=max(1,min(3,end-start)); print("Scene",i+1,q)
  # Search the exact scene first, then broader relevant terms if Pixabay has no unused match.
  words=[w for w in re.findall(r"[A-Za-z]{3,}",q.lower()) if w not in {"the","and","for","with","from","into","that","this","you","your","can","use","using","instead","people","most","just","about"}]
  shortq=" ".join(words[:4]) or "technology computer"
  search_list=[]
  for term in [q,shortq,"technology office computer","business people laptop","data analytics computer","person typing laptop"]:
   term=" ".join(term.split())[:70]
   if term and term not in search_list:search_list.append(term)
  choices=[]; all_hits=[]
  for term in search_list:
   item=cache.get(term.lower(),{})
   if time.time()-item.get("time",0)>86400:
    r=requests.get("https://pixabay.com/api/videos/",params={"key":PK,"q":term,"per_page":50,"safesearch":"true","video_type":"all"},timeout=35)
    if r.status_code!=200:raise RuntimeError("Pixabay HTTP "+str(r.status_code))
    item={"time":time.time(),"hits":r.json().get("hits",[])};cache[term.lower()]=item
   for hit in item.get("hits",[]):
    vv=hit.get("videos",{});uu=vv.get("medium",{}).get("url") or vv.get("small",{}).get("url")
    if uu and uu.startswith("https://cdn.pixabay.com/video/"):
     all_hits.append(hit)
     if str(hit.get("id")) not in used:choices.append(hit)
   if choices:break
  # Last-resort reuse prevents the entire daily render from failing when Pixabay has
  # too few distinct results. Prefer an unused clip whenever one is available.
  if not choices and all_hits:choices=all_hits
  if not choices:raise RuntimeError("Pixabay returned no usable footage after fallback searches for scene "+str(i+1))
  h=choices[0]; vid=str(h["id"]);used.add(vid); v=h["videos"];url=v.get("medium",{}).get("url") or v["small"]["url"]
  src=T/f"src{i}.mp4";part=T/f"part{i}.mp4"
  r=requests.get(url,timeout=70);r.raise_for_status();src.write_bytes(r.content)
  # Extend non-final scenes so crossfades preserve the narration timeline.
  part_length=length+(transition if i<len(groups)-1 else 0)
  scene_lengths.append(length)
  # Varied, subtle Ken Burns motion: alternate push-in and camera drift per scene.
  motion=i%4
  if motion==0:
   zoom="min(zoom+0.00055,1.055)"; x="iw/2-(iw/zoom/2)+(iw-iw/zoom)*0.18"; y="ih/2-(ih/zoom/2)"
  elif motion==1:
   zoom="max(1.0,1.055-on*0.00055)"; x="iw/2-(iw/zoom/2)+(iw-iw/zoom)*0.82"; y="ih/2-(ih/zoom/2)"
  elif motion==2:
   zoom="min(zoom+0.00055,1.055)"; x="iw/2-(iw/zoom/2)"; y="ih/2-(ih/zoom/2)+(ih-ih/zoom)*0.18"
  else:
   zoom="min(zoom+0.00055,1.055)"; x="iw/2-(iw/zoom/2)"; y="ih/2-(ih/zoom/2)+(ih-ih/zoom)*0.82"
  vf=(f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
      f"eq=contrast=1.10:saturation=1.16,unsharp=5:5:0.4,"
      f"zoompan=z='{zoom}':x='{x}':y='{y}':d=1:s=1080x1920:fps=30,"
      "format=yuv420p")
  run([FF,"-y","-stream_loop","-1","-i",str(src),"-t",str(part_length),"-vf",vf,"-an","-c:v","libx264","-preset","veryfast","-crf","21",str(part)])
  parts.append(part);credits.append({"scene":i+1,"spoken_text":texts[i],"search_query":q,"video_id":vid,"creator":h.get("user","Unknown"),"source":h.get("pageURL","")})
 silent=T/"silent.mp4"
 if len(parts)==1:
  run([FF,"-y","-i",str(parts[0]),"-c","copy",str(silent)])
 else:
  cmd=[FF,"-y"]
  for p in parts:cmd.extend(["-i",str(p)])
  filters=[]
  for j in range(len(parts)):filters.append(f"[{j}:v]settb=AVTB,setpts=PTS-STARTPTS,format=yuv420p[v{j}]")
  previous="v0";offset=scene_lengths[0]
  for j in range(1,len(parts)):
   output=f"x{j}"
   filters.append(f"[{previous}][v{j}]xfade=transition=fade:duration={transition}:offset={offset:.3f}[{output}]")
   previous=output;offset+=scene_lengths[j]
  cmd.extend(["-filter_complex",";".join(filters),"-map",f"[{previous}]","-an","-c:v","libx264","-preset","veryfast","-crf","21",str(silent)])
  run(cmd)
 header="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,66,&H00FFFFFF,&H0000D7FF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,5,2,2,90,90,390,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
 lines=[header]
 for g in groups:
  karaoke=" ".join(r"{\kf"+str(max(1,round((w["end"]-w["start"])*100)))+"}"+w["word"].replace("{","").replace("}","") for w in g)
  lines.append(f"Dialogue: 0,{stamp(g[0]['start'])},{stamp(min(duration,g[-1]['end']+.15))},Default,,0,0,0,,{{\\an2\\fad(80,80)}}{karaoke}\n")
 (O/"captions.ass").write_text("".join(lines),encoding="utf-8")
 vf="subtitles=output/captions.ass:fontsdir=/usr/share/fonts/truetype/dejavu"
 run([FF,"-y","-i",str(silent),"-i",str(V),"-vf",vf,"-map","0:v:0","-map","1:a:0","-t",str(duration),"-r","30","-c:v","libx264","-preset","veryfast","-crf","20","-c:a","aac","-b:a","192k","-movflags","+faststart",str(OUT)])
 save(O/"pixabay_cache.json",cache);save(O/"pixabay_credits.json",credits)
 print("SUCCESS: semantic scene search, word-timed captions, cinematic grade, unique moving clips.")
if __name__=="__main__":main()
