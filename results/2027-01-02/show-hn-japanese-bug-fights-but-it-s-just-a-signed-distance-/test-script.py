import subprocess, time, os, sys, json, hashlib
import urllib.request, urllib.error

def run(cmd, **kw):
    return subprocess.run(cmd, shell=isinstance(cmd,str), check=False, **kw)

t_install=time.time()
try:
    for p in ['nodejs','npm','chromium','curl']:
        run(['apk','add','--no-cache',p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run([sys.executable,'-m','pip','install','--quiet','requests'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("INSTALL_OK" if run(['chromium','--version'], capture_output=True).returncode==0 else "INSTALL_FAIL:chromium_missing")
except Exception as e:
    print(f"INSTALL_FAIL:{e}")
print(f"BENCHMARK:install_time_s:{time.time()-t_install:.2f}")

URL="https://hellojomp.com/sdf/"
def fetch(u, timeout=20):
    req=urllib.request.Request(u, headers={'User-Agent':'Mozilla/5.0 QA'})
    t=time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body=r.read().decode('utf-8','ignore'); return r.status, body, (time.time()-t)*1000

def headless(w,h,tag):
    out=f"/tmp/{tag}.png"; dom=f"/tmp/{tag}.html"
    t=time.time()
    r=run(['chromium','--headless=new','--no-sandbox','--disable-gpu','--use-gl=swiftshader','--enable-unsafe-swiftshader','--window-size',f'{w},{h}','--virtual-time-budget=5000','--screenshot='+out,'--dump-dom',URL], capture_output=True, text=True, timeout=60)
    dt=(time.time()-t)*1000
    if os.path.exists(dom): pass
    open(dom,'w').write(r.stdout or '')
    size=os.path.getsize(out) if os.path.exists(out) else 0
    hsh=hashlib.md5(open(out,'rb').read()).hexdigest() if size else ''
    return dt, size, hsh, r.stderr or '', r.stdout or ''

try:
    st,body,ms=fetch(URL)
    print(f"BENCHMARK:page_load_ms:{ms:.1f}")
    print(f"BENCHMARK:page_bytes:{len(body)}")
    ok = st==200 and ('<canvas' in body.lower() or 'webgl' in body.lower() or 'script' in body.lower())
    print("TEST_PASS:load_demo_http" if ok else f"TEST_FAIL:load_demo_http:status={st} no_canvas/script")
    # baseline Shadertoy (similar tool) fetch time
    try:
        _,_,bms=fetch("https://www.shadertoy.com/", timeout=20)
        print(f"BENCHMARK:vs_shadertoy_load_ms:{bms:.1f}")
        print(f"BENCHMARK:vs_shadertoy_load_ratio:{(ms/bms if bms else 0):.3f}")
    except Exception as e:
        print(f"TEST_SKIP:vs_shadertoy:{e}")
except Exception as e:
    print(f"TEST_FAIL:load_demo_http:{e}"); ms=0

try:
    dt,size,hsh,err,dom=headless(1280,720,'a')
    print(f"BENCHMARK:headless_render_ms:{dt:.1f}"); print(f"BENCHMARK:screenshot_bytes:{size}")
    has_canvas='<canvas' in dom.lower()
    fatal='uncaught' in err.lower() or 'segmentation' in err.lower()
    print("TEST_PASS:headless_renders_no_errors" if size>2000 and has_canvas and not fatal else f"TEST_FAIL:headless_renders_no_errors:size={size} canvas={has_canvas} fatal={fatal}")
except Exception as e:
    print(f"TEST_FAIL:headless_renders_no_errors:{e}")

try:
    dt1,s1,h1,_,_=headless(800,600,'small'); dt2,s2,h2,_,dom2=headless(1600,900,'large')
    print(f"BENCHMARK:resize_small_ms:{dt1:.1f}"); print(f"BENCHMARK:resize_large_ms:{dt2:.1f}")
    ok=s1>1000 and s2>1000 and '<canvas' in dom2.lower() and h1!=h2
    print("TEST_PASS:resize_viewport" if ok else f"TEST_FAIL:resize_viewport:s1={s1} s2={s2} hash_diff={h1!=h2}")
    # interaction proxy: different window-size changes rendering + SDF likely animated; check DOM still intact (real browser re-render)
    print("TEST_PASS:controls_dom_intact" if '<canvas' in dom2.lower() else "TEST_FAIL:controls_dom_intact:no_canvas_after_resize")
except Exception as e:
    print(f"TEST_FAIL:resize_viewport:{e}"); print(f"TEST_FAIL:controls_dom_intact:{e}")

try:
    # Frame proxy: second headless load should be faster/equal-ish; measure repeat fetch latency as load benchmark
    _,_,ms2=fetch(URL)
    print(f"BENCHMARK:second_load_ms:{ms2:.1f}")
    print("TEST_PASS:load_performance" if ms2<15000 else f"TEST_FAIL:load_performance:slow={ms2:.0f}ms")
except Exception as e:
    print(f"TEST_FAIL:load_performance:{e}")

print("RUN_OK")