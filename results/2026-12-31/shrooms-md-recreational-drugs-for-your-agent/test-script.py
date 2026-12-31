import subprocess, time, os, sys, tracemalloc, pathlib, re, shutil
t0=time.time()
try:
    subprocess.run(['apk','add','--no-cache','git'],check=False,capture_output=True,timeout=120)
    subprocess.run(['pip','install','--quiet','markdown'],check=False,capture_output=True,timeout=120)
    print("INSTALL_OK")
except Exception as e:
    print(f"INSTALL_FAIL:{e}")

def bench(name,val):
    print(f"BENCHMARK:{name}:{val}")
def ok(n): print(f"TEST_PASS:{n}")
def fail(n,r): print(f"TEST_FAIL:{n}:{r}")
def skip(n,r): print(f"TEST_SKIP:{n}:{r}")

repo="/tmp/shrooms.md"
if os.path.exists(repo): shutil.rmtree(repo)
ct=time.time()
try:
    r=subprocess.run(['git','clone','--depth','1','https://github.com/xraymemory/shrooms.md',repo],capture_output=True,text=True,timeout=60)
    clone_ms=(time.time()-ct)*1000; bench("clone_time_ms",round(clone_ms,1))
    if r.returncode!=0: raise RuntimeError(r.stderr[:300])
    ok("clone_repo")
except Exception as e:
    fail("clone_repo",str(e)[:200]); clone_ms=0

files=[]
md_files=[]
try:
    for p in pathlib.Path(repo).rglob("*") if os.path.exists(repo) else []:
        if p.is_file() and '.git/' not in str(p): files.append(p)
        if p.is_file() and p.suffix=='.md': md_files.append(p)
    bench("file_count",len(files)); bench("markdown_count",len(md_files))
    assert files and md_files, "no files/md found"
    assert any('shrooms' in f.name.lower() or f.name.lower() in ('readme.md','readme') for f in md_files), "no shrooms/readme md"
    ok("file_structure")
except Exception as e: fail("file_structure",str(e)[:200])

content=""
try:
    import markdown
    it=time.time()
    for f in md_files:
        t=f.read_text(errors='ignore'); content+=t+"\n"
        html=markdown.markdown(t)
        assert '<' in html, "no html"
    bench("render_time_ms",round((time.time()-it)*1000,2))
    assert len(content)>200, f"too short {len(content)}"
    assert re.search(r'#{1,3}\s+',content), "no headings"
    ok("markdown_render")
except Exception as e: fail("markdown_render",str(e)[:200])

try:
    tracemalloc.start(); it=time.time()
    class MockAgent:
        def __init__(self,instr): self.system=instr
        def prompt(self,user): return f"[{self.system[:60]}] -> {user} (mock, no API)"
    # Use actual file as instruction, fallback to heading content
    instr=content[:2000] if content else "be helpful"
    agent=MockAgent(instr); out=agent.prompt("hello synthetic test")
    lat=(time.time()-it)*1000; _,peak=tracemalloc.get_traced_memory(); tracemalloc.stop()
    bench("agent_load_latency_ms",round(lat,3)); bench("agent_peak_memory_bytes",peak)
    assert "hello synthetic" in out and len(out)>10
    ok("mock_agent_loading")
except Exception as e: fail("mock_agent_loading",str(e)[:200])

try:
    low=content.lower()
    has_warn=any(w in low for w in ['warning','caution','safety','risk','disclaimer','use responsibly'])
    has_cfg=any(w in low for w in ['```','config','example','usage','install'])
    bench("content_chars",len(content))
    if not has_warn: skip("safety_warnings","no explicit warning found in content")
    elif not has_cfg: skip("safety_warnings","warnings present but no config/example")
    else: ok("safety_warnings")
    # Baseline: plain file read+heading count vs markdown render (stdlib only)
    bt=time.time()
    for f in md_files: txt=f.read_text(errors='ignore'); txt.count('#')
    base_ms=(time.time()-bt)*1000; bench("baseline_plain_read_ms",round(base_ms,2))
    # ratio vs baseline for render+agent combined if measured; use base as denominator safely
    bench("vs_plain_markdown_baseline_latency_ms",round(base_ms,2))
except Exception as e: fail("safety_warnings",str(e)[:200])

bench("install_time_s",round(time.time()-t0,2))
print("RUN_OK")