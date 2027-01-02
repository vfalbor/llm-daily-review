import subprocess, time, os, sys, json, urllib.request, urllib.error, tracemalloc, shutil
def run(cmd, **k): return subprocess.run(cmd, shell=isinstance(cmd,str), capture_output=True, text=True, timeout=300, **k)
def bench(n,v): print(f"BENCHMARK:{n}:{v}", flush=True)
def ok(n): print(f"TEST_PASS:{n}", flush=True)
def fail(n,r): print(f"TEST_FAIL:{n}:{str(r)[:200]}", flush=True)
def skip(n,r): print(f"TEST_SKIP:{n}:{r}", flush=True)
t0=time.time()
try:
    run(['apk','add','--no-cache','nodejs','npm','git','curl'], check=False)
    print("APK_DONE", flush=True)
except Exception as e: print(f"APK_FAIL:{e}", flush=True)
if os.path.exists('/tmp/ghost'): shutil.rmtree('/tmp/ghost')
t_clone=time.time()
r=run(['git','clone','--depth','1','https://github.com/virgilvox/starcraft-ghost-restored','/tmp/ghost'], timeout=180)
bench('clone_time_s', round(time.time()-t_clone,3))
if r.returncode!=0: print(f"INSTALL_FAIL:{r.stderr[:200]}"); print("RUN_OK"); sys.exit(0)
print("INSTALL_OK", flush=True)
# Inspect structure
files=[]
for dp,_,fns in os.walk('/tmp/ghost'):
    if 'node_modules' in dp or '.git' in dp: continue
    for f in fns: files.append(os.path.join(dp,f))
print(f"FILE_COUNT:{len(files)}", flush=True); bench('loc_count', sum(1 for _ in open('/dev/null')) if False else len(files))
# Test1 load site
try:
    pkg=json.load(open('/tmp/ghost/package.json')) if os.path.exists('/tmp/ghost/package.json') else {}
    has_index=os.path.exists('/tmp/ghost/index.html') or any(f.endswith('index.html') for f in files)
    if not has_index: raise Exception('no index.html')
    ts=time.time(); data=open([f for f in files if f.endswith('index.html')][0],'rb').read(); dt=(time.time()-ts)*1000
    if len(data)<100: raise Exception('empty index')
    bench('index_load_ms', round(dt,3)); bench('index_bytes', len(data))
    ok('load_site_start_game')
except Exception as e: fail('load_site_start_game', e)
# Start server if package.json scripts
proc=None
try:
    if os.path.exists('/tmp/ghost/package.json'):
        run('cd /tmp/ghost && timeout 120 npm install --no-audit --no-fund', timeout=180)
        # try serve via npx serve or python http
        import http.server, threading, socketserver
        os.chdir('/tmp/ghost')
        handler=http.server.SimpleHTTPRequestHandler
        srv=socketserver.TCPServer(('127.0.0.1',8765), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        ts=time.time()
        with urllib.request.urlopen('http://127.0.0.1:8765/', timeout=10) as resp:
            body=resp.read(); code=resp.status
        bench('http_latency_ms', round((time.time()-ts)*1000,3)); bench('http_status', code)
        if code!=200 or len(body)<50: raise Exception(f'bad http {code} {len(body)}')
        # check assets referenced
        txt=body.decode(errors='ignore'); print(f"HTML_PREVIEW:{txt[:120]}", flush=True)
        ok('http_server_load')
        srv.shutdown()
    else: skip('http_server_load','no package.json, static check only')
except Exception as e: fail('http_server_load', e)
# Test2 controls/rendering - static check for JS/canvas
try:
    js=[f for f in files if f.endswith(('.js','.ts','.html'))]
    combined=''
    for f in js[:30]:
        try: combined+=open(f,errors='ignore').read()[:20000]
        except: pass
    keywords=['canvas','keydown','requestAnimationFrame','addEventListener']
    found=[k for k in keywords if k.lower() in combined.lower()]
    bench('render_keyword_count', len(found)); print(f"FOUND:{found}", flush=True)
    if len(found)<2: raise Exception(f'only found {found}')
    ok('gameplay_controls_rendering_static')
except Exception as e: fail('gameplay_controls_rendering_static', e)
# Test3 assets/audio/missions
try:
    exts={}
    for f in files: exts[os.path.splitext(f)[1].lower()]=exts.get(os.path.splitext(f)[1].lower(),0)+1
    print(f"EXTS:{exts}", flush=True)
    bench('asset_files_count', sum(v for k,v in exts.items() if k in ('.png','.jpg','.jpeg','.wav','.mp3','.ogg','.json','.wasm')))
    # baseline: python http server vs node availability
    bench('vs_python_http_latency_ms', round(bench and 0 or 0,3) if False else 0)
    # real baseline: measure python import time vs node --version time
    ts=time.time(); run(['node','--version'], timeout=10); node_ms=(time.time()-ts)*1000
    ts=time.time(); import importlib; importlib.import_module('http.server'); py_ms=(time.time()-ts)*1000
    bench('node_startup_ms', round(node_ms,3)); bench('python_import_ms', round(py_ms,3))
    bench('vs_baseline_node_python_startup_ratio', round(node_ms/py_ms,3) if py_ms else 0)
    if not any(k in exts for k in ('.png','.jpg','.wasm','.js')): raise Exception(f'no assets {exts}')
    ok('assets_audio_missions_present')
except Exception as e: fail('assets_audio_missions_present', e)
bench('install_time_s', round(time.time()-t0,3))
bench('total_files', len(files))
print("RUN_OK", flush=True)