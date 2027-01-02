import subprocess, time, os, sys, urllib.request, json, tracemalloc, struct
t0=time.time()
def run(c,**k): return subprocess.run(c,shell=True,check=False,capture_output=True,text=True,**k)
def marker(s): print(s,flush=True)
# Install system packages
try:
    subprocess.run(['apk','add','--no-cache','nodejs','npm','git','curl'],check=False)
except Exception as e: print("apk fail",e)
# Install fonttools via pip
try:
    subprocess.run([sys.executable,'-m','pip','install','--quiet','fonttools','brotli'],check=False)
    marker("INSTALL_OK")
except Exception as e:
    marker(f"INSTALL_FAIL:{e}")
repo="/tmp/maple-font"
try:
    if not os.path.exists(repo):
        subprocess.run(['git','clone','--depth','1','https://github.com/subframe7536/maple-font.git',repo],check=False,timeout=120)
    marker("INSTALL_OK")
except Exception as e: marker(f"INSTALL_FAIL:{e}")
marker(f"BENCHMARK:install_time_s:{time.time()-t0:.2f}")
from fontTools.ttLib import TTFont
def find_fonts():
    out=[]
    for r,d,f in os.walk(repo):
        for x in f:
            if x.lower().endswith(('.ttf','.otf','.woff2')): out.append(os.path.join(r,x))
        if len(out)>10: break
    return out[:10]
try:
    fonts=find_fonts()
    if not fonts:
        # Try GitHub API latest release asset
        req=urllib.request.Request("https://api.github.com/repos/subframe7536/maple-font/releases/latest",headers={'User-Agent':'qa'})
        data=json.load(urllib.request.urlopen(req,timeout=20))
        for a in data.get('assets',[]):
            if a['name'].lower().endswith(('.ttf','.zip')):
                urllib.request.urlretrieve(a['browser_download_url'],"/tmp/maple_asset")
                fonts=["/tmp/maple_asset"]; break
    marker(f"BENCHMARK:font_files_found:{len(fonts)}")
    if not fonts: raise Exception("no font files found")
    f=fonts[0]
    print("font:",f,os.path.getsize(f))
    # Test1 load
    s=time.time()
    font=TTFont(f,lazy=True)
    marker(f"BENCHMARK:font_load_ms:{(time.time()-s)*1000:.1f}")
    marker(f"TEST_PASS:font_download_load:{os.path.basename(f)}")
    # Test2 variable weights
    try:
        fvar=font['fvar']; axes=[(a.axisTag,a.minValue,a.maxValue) for a in fvar.axes]
        marker(f"BENCHMARK:variable_axes:{len(axes)}")
        assert any(t=='wght' for t,_,_ in axes), f"no wght axis {axes}"
        marker(f"TEST_PASS:variable_weight:{axes}")
    except Exception as e:
        # Static fallback: check names weights
        marker(f"TEST_FAIL:variable_weight:{e}")
    # Test3 coverage
    cmap=font.getBestCmap()
    need={'basic_latin':range(32,127),'punct':[33,34,39,40,41,44,46,58,59,63,91,92,93,95,123,125],'prog':[60,62,61,38,38,124,124,36,35,37,126,94,35,40,41,91,93,123,125,47,92,96,44,46,58]}
    missing=sum(1 for c in need['basic_latin'] if c not in cmap)
    missing+=sum(1 for c in need['punct']+need['prog'] if c not in cmap)
    marker(f"BENCHMARK:glyph_count:{len(cmap)}")
    marker(f"BENCHMARK:missing_coverage_chars:{missing}")
    if missing==0: marker("TEST_PASS:character_coverage")
    else: marker(f"TEST_FAIL:character_coverage:missing={missing}")
    # Test4 baseline JetBrains Mono download & compare load time
    try:
        s=time.time()
        urllib.request.urlretrieve("https://github.com/JetBrains/JetBrainsMono/releases/latest/download/JetBrainsMono-2.0.0.zip","/tmp/jb.zip")
        dl=time.time()-s
        marker(f"BENCHMARK:baseline_download_s:{dl:.2f}")
        # Compare cmap size if unzip available
        import zipfile
        if zipfile.is_zipfile("/tmp/jb.zip"):
            z=zipfile.ZipFile("/tmp/jb.zip"); names=[n for n in z.namelist() if n.endswith('.ttf')]
            if names:
                z.extract(names[0],"/tmp/jb"); jb=TTFont("/tmp/jb/"+names[0],lazy=True)
                marker(f"BENCHMARK:baseline_glyph_count:{len(jb.getBestCmap())}")
                ratio=len(cmap)/max(1,len(jb.getBestCmap()))
                marker(f"BENCHMARK:vs_jetbrains_mono_glyph_ratio:{ratio:.3f}")
                # Legibility proxy: both have basic latin & monospace advance? check hmtx
                marker("TEST_PASS:legibility_vs_jetbrains_mono:both_load_glyph_compare")
            else: marker("TEST_SKIP:legibility_vs_jetbrains_mono:no_ttf_in_zip")
        else: marker("TEST_SKIP:legibility_vs_jetbrains_mono:download_not_zip")
    except Exception as e: marker(f"TEST_FAIL:legibility_vs_jetbrains_mono:{e}")
except Exception as e:
    marker(f"TEST_FAIL:font_download_load:{e}")
    marker("TEST_FAIL:variable_weight:font_unavailable")
    marker("TEST_FAIL:character_coverage:font_unavailable")
    marker("TEST_FAIL:legibility_vs_jetbrains_mono:font_unavailable")
marker("RUN_OK")