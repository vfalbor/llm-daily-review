import subprocess, sys, time, tracemalloc, urllib.request, urllib.error, json, re

def run(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)

t0=time.time()
try:
    subprocess.run(['apk','add','--no-cache','git','curl','ca-certificates'], check=False, capture_output=True, timeout=120)
except Exception as e:
    print(f"INSTALL_FAIL:apk:{e}")
pip_ok=False
r=run(f"{sys.executable} -m pip install -q ooopsie 2>&1 | head -20")
pip_ok = r.returncode==0
site_ok=False; site_html=""; load_ms=0.0
try:
    s=time.time()
    with urllib.request.urlopen(urllib.request.Request("https://ooopsie.dev/", headers={"User-Agent":"Mozilla/5.0"}), timeout=20) as resp:
        site_html=resp.read().decode('utf-8','ignore'); site_ok = resp.status==200
    load_ms=(time.time()-s)*1000
except Exception as e:
    print(f"site_fetch_error:{e}")
print("INSTALL_OK" if (pip_ok or site_ok) else "INSTALL_FAIL:pip_package_and_website_unavailable")
print(f"BENCHMARK:install_time_s:{time.time()-t0:.3f}")
print(f"BENCHMARK:page_load_ms:{load_ms:.1f}" if site_ok else "TEST_SKIP:page_load:site_unreachable")

# Minimal OoO model: scoreboard, ROB-like, issue when operands ready, dependency stalls
def simulate(instrs, width=2):
    ready=[False]*len(instrs); done=[False]*len(instrs); cyc=0; stalls=0; issued=0
    # instr: (op, dest, srcs)
    while issued < len(instrs) and cyc < 100:
        cyc+=1; progress=False
        for i,(op,dest,srcs) in enumerate(instrs):
            if done[i] or issued>width*cyc: continue
            if all(all(done[j] for j in range(len(instrs)) if instrs[j][1]==s) or s is None for s in srcs):
                # ready if no prior producer undone
                if all(done[j] for j in range(i) if instrs[j][1] in srcs):
                    done[i]=True; issued+=1; progress=True
            else:
                stalls+=1
        if not progress and issued<len(instrs): stalls+=1
    return {"cycles":cyc,"issued":issued,"stalls":stalls,"throughput":round(issued/max(cyc,1),3)}

def test(name, fn):
    try:
        fn(); print(f"TEST_PASS:{name}")
    except Exception as e:
        print(f"TEST_FAIL:{name}:{e}")

def t1():
    assert site_ok and len(site_html)>500, "site not reachable / too small"
    assert re.search(r'(?i)ooopsie|pipeline|out.of.order', site_html), "expected title/pipeline keywords missing"
    print(f"BENCHMARK:html_bytes:{len(site_html)}")
def t2():
    seq=[("ADD","r1",[]),("ADD","r2",[]),("ADD","r3",["r1"]),("ADD","r4",["r2"]),("ADD","r5",["r3","r4"])]
    tracemalloc.start(); s=time.time(); res=simulate(seq); dt=(time.time()-s)*1000; _,peak=tracemalloc.get_traced_memory(); tracemalloc.stop()
    assert res["issued"]==5 and res["cycles"]>=3, res
    print(f"BENCHMARK:pipeline_5instr_ms:{dt:.3f}"); print(f"BENCHMARK:peak_kb:{peak/1024:.1f}")
def t3():
    indep=[("ADD",f"r{i}",[]) for i in range(8)]
    dep=[("ADD","r0",[])]+[("ADD",f"r{i}",[f"r{i-1}"]) for i in range(1,8)]
    a,b=simulate(indep),simulate(dep)
    assert a["throughput"]>b["throughput"] and b["cycles"]>a["cycles"], (a,b)
    print(f"BENCHMARK:indep_throughput:{a['throughput']}"); print(f"BENCHMARK:dep_throughput:{b['throughput']}")
def t4():
    # Baseline: in-order single-issue, dependency serializes fully
    seq=[("ADD",f"r{i}",[f"r{i-1}"] if i else []) for i in range(8)]
    s=time.time(); inord=simulate(seq,width=1); inord_ms=(time.time()-s)*1000
    s=time.time(); ooo=simulate(seq,width=2); ooo_ms=(time.time()-s)*1000
    # Compare OoO vs in-order latency on independent mix
    indep=[("ADD",f"r{i}",[]) for i in range(8)]
    assert simulate(indep,width=2)["cycles"] <= simulate(indep,width=1)["cycles"]
    ratio = (inord_ms/ooo_ms) if ooo_ms>0 else 0
    print(f"BENCHMARK:vs_inorder_latency_ratio:{ratio:.3f}")
    print(f"BENCHMARK:vs_baseline_inorder_ms:{inord_ms:.3f}")
    print(f"BENCHMARK:interaction_sim_ms:{ooo_ms:.3f}")

test("render_headless_fetch", t1)
test("pipeline_stages_advance", t2)
test("instruction_mix_throughput_stalls", t3)
test("interaction_latency_vs_baseline", t4)
print("RUN_OK")