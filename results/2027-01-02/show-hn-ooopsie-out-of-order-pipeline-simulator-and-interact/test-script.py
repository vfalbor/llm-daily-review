#!/usr/bin/env python3
import subprocess, sys, time, tracemalloc, json, os, shlex, traceback

def print_marker(line):
    sys.stdout.write(line + "\n")
    sys.stdout.flush()

def apk_add(pkg):
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass  # ignore, continue

def run_cmd(cmd, capture=False):
    try:
        result = subprocess.run(cmd, shell=True, check=True, stdout=subprocess.PIPE if capture else None, stderr=subprocess.PIPE if capture else None, text=True)
        return (True, result.stdout if capture else "")
    except subprocess.CalledProcessError as e:
        return (False, e.stderr if capture else "")

def measure_memory(func, *args, **kwargs):
    tracemalloc.start()
    start = time.time()
    try:
        func(*args, **kwargs)
    finally:
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    elapsed = time.time() - start
    return elapsed, peak / 1024  # KB

# 1. Install required system packages
for pkg in ['nodejs', 'npm', 'git', 'cargo', 'rust']:
    apk_add(pkg)

# 2. Install ooopsie via npm
install_start = time.time()
npm_success, _ = run_cmd('npm install -g ooopsie')
install_time = time.time() - install_start
if npm_success:
    print_marker(f"INSTALL_OK")
else:
    print_marker(f"INSTALL_FAIL:npm install failed, trying source build")
    # fallback to source build
    src_dir = "/tmp/ooopsie_src"
    if os.path.isdir(src_dir):
        subprocess.run(['rm', '-rf', src_dir])
    git_clone_ok, _ = run_cmd(f'git clone https://github.com/ooopsie/ooopsie {src_dir}')
    if not git_clone_ok:
        print_marker("INSTALL_FAIL:git clone failed")
    else:
        # try npm install locally then link
        npm_local_ok, _ = run_cmd(f'cd {src_dir} && npm install')
        if npm_local_ok:
            link_ok, _ = run_cmd(f'cd {src_dir} && npm link')
            if link_ok:
                print_marker("INSTALL_OK")
            else:
                print_marker("INSTALL_FAIL:npm link failed")
        else:
            print_marker("INSTALL_FAIL:npm install in source failed")
print_marker(f"BENCHMARK:install_time_s:{install_time:.3f}")

# Helper to run a test and capture failures
def run_test(name, func):
    try:
        func()
        print_marker(f"TEST_PASS:{name}")
    except Exception as e:
        reason = str(e).replace('\n', ' ')[:200]
        print_marker(f"TEST_FAIL:{name}:{reason}")

# 3. Test --help
def test_help():
    success, out = run_cmd('ooopsie --help', capture=True)
    if not success or 'usage' not in out.lower():
        raise RuntimeError('Help output missing or command failed')
run_test("help_output", test_help)

# 4. Simulate example.cfg (use a tiny example)
def test_simulate_example():
    # create a minimal config if not exists
    cfg_path = "/tmp/example.cfg"
    if not os.path.isfile(cfg_path):
        with open(cfg_path, "w") as f:
            f.write("""pipeline:
  stages: 5
  width: 4
  latency: 1
""")
    success, out = run_cmd(f'ooopsie simulate {cfg_path}', capture=True)
    if not success or 'simulation' not in out.lower():
        raise RuntimeError('Simulation failed')
run_test("simulate_example", test_simulate_example)

# 5. Measure execution time of a 100‑stage pipeline
def benchmark_100_stage():
    cfg_path = "/tmp/100stage.cfg"
    with open(cfg_path, "w") as f:
        f.write("""pipeline:
  stages: 100
  width: 8
  latency: 1
""")
    start = time.time()
    success, out = run_cmd(f'ooopsie simulate {cfg_path}', capture=True)
    elapsed = time.time() - start
    if not success:
        raise RuntimeError('100-stage simulation failed')
    print_marker(f"BENCHMARK:simulate_100stage_ms:{elapsed*1000:.2f}")
benchmark_100_stage()

# 6. Verify web explorer cycle count (run with --web flag, then query a known endpoint)
def test_web_explorer():
    cfg_path = "/tmp/example.cfg"
    # start the web server in background
    proc = subprocess.Popen(f'ooopsie simulate {cfg_path} --web', shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)  # give it time to start
    try:
        # fetch a JSON endpoint assuming it exists
        success, out = run_cmd('curl -s http://localhost:8000/api/state', capture=True)
        if not success:
            raise RuntimeError('Web endpoint not reachable')
        data = json.loads(out)
        if 'cycle' not in data:
            raise RuntimeError('Cycle count missing in response')
    finally:
        proc.terminate()
        proc.wait()
run_test("web_explorer_cycle", test_web_explorer)

# 7. Baseline comparison with SimPy (install simple simpy script)
def install_simpy_baseline():
    # pip install simpy for baseline script
    subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'simpy'], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
install_simpy_baseline()

def run_simpy_benchmark():
    script = """
import simpy, time
def pipeline(env, stages):
    for i in range(stages):
        yield env.timeout(1)
env = simpy.Environment()
start = time.time()
env.process(pipeline(env, 100))
env.run()
print(time.time()-start)
"""
    path = "/tmp/simpy_bench.py"
    with open(path, "w") as f:
        f.write(script)
    start = time.time()
    success, out = run_cmd(f'{sys.executable} {path}', capture=True)
    elapsed = float(out.strip()) if success else None
    return elapsed

simpy_time = run_simpy_benchmark()
if simpy_time is not None:
    # compare with earlier ooopsie benchmark (stored in variable)
    # reuse last measured ooopsie 100stage time from earlier printed line if needed
    # For simplicity, recompute ooopsie time here
    cfg_path = "/tmp/100stage.cfg"
    start = time.time()
    subprocess.run(f'ooopsie simulate {cfg_path}', shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ooopsie_time = time.time() - start
    ratio = ooopsie_time / simpy_time if simpy_time else 0
    print_marker(f"BENCHMARK:vs_simpy_simulate_ratio:{ratio:.3f}")
else:
    print_marker("BENCHMARK:vs_simpy_simulate_ratio:0")

# Emit at least three benchmark lines (install_time already emitted, plus two above)
# Ensure RUN_OK at end
print_marker("RUN_OK")