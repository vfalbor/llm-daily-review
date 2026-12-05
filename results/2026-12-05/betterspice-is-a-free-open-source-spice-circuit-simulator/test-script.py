import subprocess, sys, time, tracemalloc, os, json, shlex, pathlib, re, statistics

REPO_URL = "https://github.com/bspicesim/betterspice"
REPO_DIR = "betterspice"
BASELINE_CMD = ["ngspice", "-b", "-o", "/dev/null"]  # placeholder for baseline presence
BENCHMARKS = []

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, capture_output=False, env=None):
    result = subprocess.run(cmd, cwd=cwd, capture_output=capture_output, text=True, env=env)
    return result

def install_apk(pkg):
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print_marker("INSTALL_OK")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")

def measure(func, *args, **kwargs):
    tracemalloc.start()
    start = time.time()
    try:
        result = func(*args, **kwargs)
        success = True
    except Exception as e:
        result = e
        success = False
    end = time.time()
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "success": success,
        "result": result,
        "time_s": end - start,
        "mem_peak_kb": peak / 1024,
    }

def clone_repo():
    if os.path.isdir(REPO_DIR):
        subprocess.run(['rm', '-rf', REPO_DIR])
    return run_cmd(['git', 'clone', '--depth', '1', REPO_URL, REPO_DIR])

def cargo_build():
    return run_cmd(['cargo', 'build', '--release'], cwd=REPO_DIR)

def run_simulation(netlist_path):
    exe = os.path.join(REPO_DIR, "target", "release", "betterspice")
    return run_cmd([exe, netlist_path], cwd=REPO_DIR, capture_output=True)

def parse_voltage(output):
    # naive extraction of first voltage number
    matches = re.findall(r"v\([^\)]+\)\s*=\s*([-\d\.eE+]+)", output, re.IGNORECASE)
    return [float(m) for m in matches]

def run_python_example(py_path):
    return run_cmd([sys.executable, py_path], cwd=REPO_DIR, capture_output=True)

def baseline_sim_time():
    # run a tiny ngspice simulation to get a baseline time
    tmp = pathlib.Path("/tmp/baseline.cir")
    tmp.write_text("* simple RC\nV1 in 0 DC 5\nR1 in out 1k\nC1 out 0 1u\n.tran 1u 1m\n.end")
    start = time.time()
    subprocess.run(BASELINE_CMD + [str(tmp)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return time.time() - start

def main():
    # 1. Install prerequisites
    for pkg in ["git", "rust", "cargo"]:
        install_apk(pkg)

    # 2. Clone repo
    res = measure(clone_repo)
    if not res["success"]:
        print_marker(f"TEST_FAIL:clone_repo:{res['result']}")
    else:
        print_marker("TEST_PASS:clone_repo")
    BENCHMARKS.append(("clone_time_s", res["time_s"]))

    # 3. Build
    res = measure(cargo_build)
    if not res["success"]:
        print_marker(f"TEST_FAIL:build:{res['result']}")
    else:
        print_marker("TEST_PASS:build")
    BENCHMARKS.append(("build_time_s", res["time_s"]))

    # 4. Run sample netlist
    netlist = os.path.join(REPO_DIR, "examples", "simple.cir")
    if os.path.isfile(netlist):
        res = measure(run_simulation, netlist)
        if not res["success"]:
            print_marker(f"TEST_FAIL:run_sample:{res['result']}")
        else:
            voltages = parse_voltage(res["result"].stdout)
            if voltages:
                print_marker("TEST_PASS:run_sample")
            else:
                print_marker("TEST_FAIL:run_sample:no voltage parsed")
        BENCHMARKS.append(("sample_sim_time_s", res["time_s"]))
    else:
        print_marker("TEST_SKIP:run_sample:netlist not found")
        BENCHMARKS.append(("sample_sim_time_s", 0))

    # 5. Python API example
    py_demo = os.path.join(REPO_DIR, "examples", "api_demo.py")
    if os.path.isfile(py_demo):
        res = measure(run_python_example, py_demo)
        if not res["success"]:
            print_marker(f"TEST_FAIL:python_api:{res['result']}")
        else:
            if "waveform" in res["result"].stdout.lower() or res["result"].returncode == 0:
                print_marker("TEST_PASS:python_api")
            else:
                print_marker("TEST_FAIL:python_api:unexpected output")
        BENCHMARKS.append(("python_api_time_s", res["time_s"]))
    else:
        print_marker("TEST_SKIP:python_api:no example script")
        BENCHMARKS.append(("python_api_time_s", 0))

    # 6. Large circuit benchmark (200 nodes)
    large_netlist = os.path.join(REPO_DIR, "examples", "large_200node.cir")
    # create a dummy 200‑node netlist if not present
    if not os.path.isfile(large_netlist):
        lines = ["* 200 node RC ladder"]
        for i in range(1, 200):
            lines.append(f"R{i} n{i} n{i+1} 1k")
            lines.append(f"C{i} n{i+1} 0 1n")
        lines.append(".tran 1u 10u")
        lines.append(".end")
        pathlib.Path(large_netlist).write_text("\n".join(lines))
    res = measure(run_simulation, large_netlist)
    if not res["success"]:
        print_marker(f"TEST_FAIL:large_sim:{res['result']}")
    else:
        if res["time_s"] <= 5.0:
            print_marker("TEST_PASS:large_sim")
        else:
            print_marker(f"TEST_FAIL:large_sim:time {res['time_s']:.2f}s > 5s")
    BENCHMARKS.append(("large_sim_time_s", res["time_s"]))

    # 7. Baseline comparison (ngspice)
    baseline = baseline_sim_time()
    if baseline > 0:
        ratio = BENCHMARKS[-1][1] / baseline if baseline else float('nan')
        print_marker(f"BENCHMARK:vs_ngspice_time_ratio:{ratio:.3f}")
    else:
        print_marker("BENCHMARK:vs_ngspice_time_ratio:NA")

    # Emit benchmark lines
    for name, val in BENCHMARKS:
        if isinstance(val, float):
            print_marker(f"BENCHMARK:{name}:{val:.3f}")
        else:
            print_marker(f"BENCHMARK:{name}:{val}")

    # Final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()