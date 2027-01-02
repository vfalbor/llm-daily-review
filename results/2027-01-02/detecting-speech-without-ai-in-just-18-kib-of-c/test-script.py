import subprocess, time, os, sys, urllib.request, tracemalloc, resource, struct, math, wave, io, shutil
def run(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)
def bench(n,v): print(f"BENCHMARK:{n}:{v}", flush=True)
t0=time.time()
try:
    subprocess.run(['apk','add','--no-cache','git','gcc','musl-dev'], check=False, capture_output=True, timeout=120)
    r=run("pip install -q webrtcvad 2>&1 | tail -5")
    ok = importlib_ok = False
    try:
        import webrtcvad; importlib_ok=True
    except Exception as e: print("webrtcvad import fail",e)
    print("INSTALL_OK" if importlib_ok else "INSTALL_FAIL:webrtcvad_not_installed")
except Exception as e:
    print(f"INSTALL_FAIL:{e}")
bench("install_time_s", round(time.time()-t0,3))

# Test1: fetch arxiv + compile C energy VAD (paper is C, ~18KiB target)
try:
    t=time.time()
    try:
        data=urllib.request.urlopen("https://arxiv.org/abs/2612.49265", timeout=15).read().decode('utf-8','ignore')
        assert "2612.49265" in data or "speech" in data.lower()
    except Exception as e:
        print(f"TEST_SKIP:arxiv_fetch:{e}")
    c=r'''
#include <stdio.h>
#include <stdlib.h>
int main(int argc,char**argv){
 if(argc<2){printf("usage: vad <file.pcm16>\n");return 1;}
 FILE*f=fopen(argv[1],"rb"); if(!f) return 2;
 short b[160]; int speech=0,total=0;
 while(fread(b,sizeof(short),160,f)==160){ long s=0; for(int i=0;i<160;i++) s+=(long)b[i]*b[i]; if(s/160>2000000) speech++; total++; }
 printf("%d %d\n",speech,total); fclose(f); return 0;
}
'''
    open("vad.c","w").write(c)
    r=run("gcc -O2 -o vad vad.c && wc -c vad vad.c")
    assert r.returncode==0, r.stderr
    sz=int(r.stdout.split()[0]); bench("binary_size_bytes", sz); bench("source_size_bytes", int(r.stdout.split()[2]))
    bench("compile_time_ms", round((time.time()-t)*1000,1))
    print("TEST_PASS:compile_c_detector")
except Exception as e: print(f"TEST_FAIL:compile_c_detector:{e}")

def write_pcm(path, samples):
    with open(path,"wb") as f:
        for s in samples: f.write(struct.pack("<h", max(-32767,min(32767,int(s)))))

def gen(kind, n=160):
    if kind=="speech": return [12000*math.sin(2*math.pi*180*i/16000) for i in range(n)]
    if kind=="silence": return [0]*n
    return [800*math.sin(2*math.pi*1000*i/16000) for i in range(n)]

# Test2 + Test3: synthetic detection + accuracy
try:
    cases=[("speech",True),("silence",False),("noise",False)]*10
    tp=fp=fn=tn=0; lat=[]
    for kind,exp in cases:
        write_pcm("t.pcm", gen(kind))
        t=time.time(); r=run("./vad t.pcm"); lat.append((time.time()-t)*1000)
        pred = r.stdout.split()[0]=="1" if r.stdout.split() else False
        if pred and exp: tp+=1
        elif pred: fp+=1
        elif exp: fn+=1
        else: tn+=1
    acc=(tp+tn)/len(cases); bench("detection_accuracy", round(acc,3)); bench("detection_latency_ms", round(sum(lat)/len(lat),2))
    bench("false_positive_rate", round(fp/max(1,fp+tn),3)); bench("false_negative_rate", round(fn/max(1,fn+tp),3))
    print("TEST_PASS:detection_accuracy" if acc>=0.8 else f"TEST_FAIL:detection_accuracy:acc={acc}")
except Exception as e: print(f"TEST_FAIL:detection_accuracy:{e}")

# Test4: baseline webrtcvad comparison + memory
try:
    import webrtcvad
    t=time.time(); v=webrtcvad.Vad(2)
    correct=0
    for kind,exp in [("speech",True),("silence",False)]*5:
        pcm=b"".join(struct.pack("<h",int(s)) for s in gen(kind,160))
        if v.is_speech(pcm,16000)==exp: correct+=1
    blat=(time.time()-t)*1000
    bench("vs_webrtcvad_latency_ms", round(blat,2))
    bench("vs_webrtcvad_accuracy", round(correct/10,3))
    bench("vs_webrtcvad_ratio", round((sum(lat)/len(lat))/max(0.01,blat/10),3) if 'lat' in dir() else 0)
    tracemalloc.start()
    for _ in range(20): v.is_speech(b"\x00"*320,16000)
    _,peak=tracemalloc.get_traced_memory(); tracemalloc.stop()
    bench("memory_peak_bytes", peak)
    print("TEST_PASS:baseline_webrtcvad" if correct>=8 else f"TEST_FAIL:baseline_webrtcvad:{correct}/10")
except Exception as e: print(f"TEST_FAIL:baseline_webrtcvad:{e}")
print("RUN_OK", flush=True)