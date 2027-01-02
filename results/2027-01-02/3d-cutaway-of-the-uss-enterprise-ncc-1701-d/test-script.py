import subprocess, sys, time, os, tracemalloc, json, re
import urllib.request, urllib.error

def run(cmd):
    try:
        r=subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=180)
        return r
    except Exception as e:
        print(f"apk/pip error {e}", flush=True); return None

t0=time.time()
# 1 Install apk
for pkg in ['nodejs','npm','curl']:
    run(['apk','add','--no-cache',pkg])
run([sys.executable,'-m','pip','install','--quiet','--break-system-packages','requests'])
try:
    import requests
    print("INSTALL_OK", flush=True)
except Exception as e:
    print(f"INSTALL_FAIL:{e}", flush=True)
    requests=None

URL="https://42-decks.vercel.app/"
BASELINE_URL="https://threejs.org/"
tracemalloc.start()

def fetch(url, ua=None, timeout=30):
    t=time.time()
    try:
        headers={'User-Agent': ua or 'Mozilla/5.0 QA/1.0'}
        if requests:
            r=requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
            dt=(time.time()-t)*1000
            return r.status_code, r.text, dt, len(r.content)
        req=urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body=resp.read().decode('utf-8','ignore')
            return resp.status, body, (time.time()-t)*1000, len(body.encode())
    except Exception as e:
        return None, str(e), (time.time()-t)*1000, 0

# Test1 load site
try:
    s,body,ms,sz=fetch(URL)
    BENCHMARK_MS=ms
    if s==200 and sz>1000 and ('html' in body.lower() or '<!doctype' in body.lower()):
        print("TEST_PASS:site_loads", flush=True)
    else:
        print(f"TEST_FAIL:site_loads:status={s} size={sz} ms={ms:.1f}", flush=True)
    print(f"BENCHMARK:site_load_ms:{ms:.2f}", flush=True)
    print(f"BENCHMARK:site_size_bytes:{sz}", flush=True)
    print(f"BENCHMARK:install_time_s:{time.time()-t0:.2f}", flush=True)
    open('/tmp/index.html','w').write(body[:2000000])
except Exception as e:
    print(f"TEST_FAIL:site_loads:{e}", flush=True)

# Test2 decks selectable / 3D scene markers in HTML/JS
try:
    html=open('/tmp/index.html').read() if os.path.exists('/tmp/index.html') else ''
    low=html.lower()
    # try discover JS assets
    assets=re.findall(r'(?:src|href)=["\']([^"\']+\.(?:js|mjs))', html)
    found_text=low
    for a in assets[:5]:
        u=a if a.startswith('http') else urllib.parse.urljoin(URL, a) if False else (URL.rstrip('/')+'/'+a.lstrip('/') if a.startswith('/') else URL+a)
        try:
            _,b,_,_=fetch(u, timeout=15); found_text+=b.lower()[:500000]
        except Exception: pass
    import urllib.parse
    has_canvas='canvas' in low or 'three' in found_text or 'webgl' in found_text
    has_deck='deck' in found_text
    has_interact=('rotate' in found_text or 'orbit' in found_text or 'select' in found_text or 'click' in found_text)
    if has_canvas and has_deck and has_interact:
        print("TEST_PASS:scene_and_decks", flush=True)
    else:
        print(f"TEST_FAIL:scene_and_decks:canvas={has_canvas} deck={has_deck} interact={has_interact} assets={len(assets)}", flush=True)
    print(f"BENCHMARK:js_assets_found:{len(assets)}", flush=True)
    print(f"BENCHMARK:html_keyword_chars:{len(found_text)}", flush=True)
except Exception as e:
    print(f"TEST_FAIL:scene_and_decks:{e}", flush=True)

# Test3 performance desktop vs mobile
try:
    _,_,dms,_=fetch(URL, ua='Mozilla/5.0 (X11; Linux x86_64) Chrome/120 Desktop')
    _,_,mms,_=fetch(URL, ua='Mozilla/5.0 (iPhone; CPU iPhone OS 17) Safari/604.1 Mobile')
    print(f"BENCHMARK:desktop_load_ms:{dms:.2f}", flush=True)
    print(f"BENCHMARK:mobile_load_ms:{mms:.2f}", flush=True)
    print(f"BENCHMARK:mobile_vs_desktop_ratio:{(mms/dms if dms else 0):.4f}", flush=True)
    if dms<10000 and mms<10000:
        print("TEST_PASS:performance_viewports", flush=True)
    else:
        print(f"TEST_FAIL:performance_viewports:desktop={dms:.0f}ms mobile={mms:.0f}ms", flush=True)
except Exception as e:
    print(f"TEST_FAIL:performance_viewports:{e}", flush=True)

# Test4 interactive layers / subresources + baseline comparison
try:
    s,body,ms,sz=fetch(URL)
    assets=re.findall(r'(?:src|href)=["\']([^"\']+)', body)
    ok=0; total=0
    import urllib.parse
    for a in assets[:8]:
        if a.startswith(('data:','#','javascript:')): continue
        u=urllib.parse.urljoin(URL, a); total+=1
        st,_,_,_=fetch(u, timeout=15)
        if st and st<400: ok+=1
    _,_,bms,_=fetch(BASELINE_URL, timeout=20)
    print(f"BENCHMARK:subresources_ok:{ok}/{max(total,1)}", flush=True)
    print(f"BENCHMARK:baseline_threejs_load_ms:{bms:.2f}", flush=True)
    print(f"BENCHMARK:vs_threejs_load_ratio:{(ms/bms if bms else 0):.4f}", flush=True)
    print(f"BENCHMARK:vs_threejs_load_ms_diff:{(ms-bms):.2f}", flush=True)
    _,peak=tracemalloc.get_traced_memory(); print(f"BENCHMARK:peak_memory_kb:{peak/1024:.1f}", flush=True)
    if total>0 and ok>=max(1,total//2):
        print("TEST_PASS:layers_load", flush=True)
    else:
        print(f"TEST_FAIL:layers_load:ok={ok} total={total}", flush=True)
except Exception as e:
    print(f"TEST_FAIL:layers_load:{e}", flush=True)
print("RUN_OK", flush=True)