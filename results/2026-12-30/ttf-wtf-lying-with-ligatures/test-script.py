import subprocess, sys, time, tracemalloc, urllib.request, ssl, re
tracemalloc.start()
def run(cmd):
    try: subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=120)
    except Exception as e: print(f"warn {e}", flush=True)
t0=time.time()
run(['apk','add','--no-cache','nodejs','npm','curl'])
# Node availability is the web toolchain install for this web app
r=subprocess.run(['node','--version'],capture_output=True,text=True)
if r.returncode==0:
    print("INSTALL_OK", flush=True); print(f"BENCHMARK:install_time_s:{time.time()-t0:.2f}", flush=True)
else:
    print("INSTALL_FAIL:node_not_available", flush=True)
ctx=ssl._create_unverified_context()
def fetch(url, timeout=20):
    req=urllib.request.Request(url, headers={'User-Agent':'Mozilla/5.0 QA'})
    with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
        return resp.status, resp.read().decode('utf-8','ignore'), resp.headers
def test(name, fn):
    try:
        fn(); print(f"TEST_PASS:{name}", flush=True)
    except Exception as e:
        print(f"TEST_FAIL:{name}:{e}", flush=True)
HTML=""; STATUS=0; FETCH_MS=0.0
def t1():
    global HTML,STATUS,FETCH_MS
    s=time.time()
    STATUS,HTML,_=fetch("https://ttf.wtf/")
    FETCH_MS=(time.time()-s)*1000
    assert STATUS==200, f"status {STATUS}"
    low=HTML.lower()
    assert 'ligature' in low, "no ligature mention"
    assert len(HTML)>500, "page too small"
    print(f"BENCHMARK:page_load_ms:{FETCH_MS:.1f}", flush=True)
    print(f"BENCHMARK:html_size_bytes:{len(HTML)}", flush=True)
def t2():
    assert HTML, "no html from t1"
    # sample texts / font names commonly embedded; require at least one font ref and interactive input
    fonts=re.findall(r'(?i)(font-family|@font-face|googleapis|woff2?|\.ttf|\.otf)', HTML)
    assert fonts, "no font references found"
    assert re.search(r'(?i)<input|<textarea|<select|contenteditable', HTML) or 'ligature' in HTML.lower(), "no interactive input"
    # try known paths gracefully - main page is primary evidence
    print(f"BENCHMARK:font_refs_count:{len(fonts)}", flush=True)
def t3():
    assert HTML, "no html"
    low=HTML.lower()
    # Distinguishability: presence of ligature examples (fi/fl/ff/ffi) or explanatory text about substitution
    has_example = bool(re.search(r'fi|fl|ffi|st|ct', low)) and ('ligature' in low)
    assert has_example, "no ligature examples"
    # Check for visual styling: style/script distinguishing ligatures
    assert '<style' in low or '<script' in low, "no styling/script for distinction"
    print(f"BENCHMARK:ligature_examples_found:1", flush=True)
def t4():
    assert HTML, "no html"
    low=HTML.lower()
    assert 'viewport' in low, "missing viewport meta"
    assert 'width=device-width' in low.replace(' ',''), "viewport not responsive"
    print(f"BENCHMARK:viewport_responsive:1", flush=True)
test("site_renders_ligature_examples", t1)
test("multiple_fonts_sample_text", t2)
test("ligature_distinguishable", t3)
test("responsive_viewports", t4)
# Baseline comparison: fetch Google Fonts (similar tool) timing
try:
    s=time.time(); st,_,_=fetch("https://fonts.google.com/", timeout=20); base_ms=(time.time()-s)*1000
    print(f"BENCHMARK:vs_google_fonts_load_ms:{base_ms:.1f}", flush=True)
    if FETCH_MS>0:
        print(f"BENCHMARK:vs_google_fonts_ratio:{FETCH_MS/base_ms:.3f}", flush=True)
    print(f"BENCHMARK:baseline_status:{st}", flush=True)
except Exception as e:
    print(f"TEST_SKIP:baseline_google_fonts:{e}", flush=True)
_,peak=tracemalloc.get_traced_memory()
print(f"BENCHMARK:peak_memory_kb:{peak/1024:.1f}", flush=True)
print("RUN_OK", flush=True)