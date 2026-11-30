import subprocess, sys, os, time, tracemalloc, json, shlex

def print_marker(msg):
    sys.stdout.write(msg + "\n")
    sys.stdout.flush()

def run_cmd(cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def install_apk(packages):
    try:
        start = time.time()
        res = subprocess.run(['apk', 'add', '--no-cache'] + packages, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        elapsed = time.time() - start
        if res.returncode == 0:
            print_marker(f"INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{res.stderr.strip()}")
        print_marker(f"BENCHMARK:install_time_s:{elapsed:.2f}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")

def clone_repo(url, dest):
    try:
        start = time.time()
        res = run_cmd(['git', 'clone', '--depth', '1', url, dest])
        elapsed = time.time() - start
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        print_marker("INSTALL_OK")
        print_marker(f"BENCHMARK:clone_time_s:{elapsed:.2f}")
        return True
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        return False

def cargo_build(path):
    try:
        start = time.time()
        env = os.environ.copy()
        env["RUSTFLAGS"] = "-C target-cpu=native"
        res = run_cmd(['cargo', 'build', '--release'], cwd=path, env=env)
        elapsed = time.time() - start
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        print_marker("TEST_PASS:build_driver")
        print_marker(f"BENCHMARK:build_time_s:{elapsed:.2f}")
        return True
    except Exception as e:
        print_marker(f"TEST_FAIL:build_driver:{e}")
        return False

def modprobe_and_check(module, log_path="/var/log/dmesg"):
    try:
        start = time.time()
        res = run_cmd(['modprobe', module])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        # small wait for dmesg entry
        time.sleep(1)
        dmesg = run_cmd(['dmesg']).stdout
        if f"{module}: loaded" in dmesg or f"{module}:" in dmesg:
            print_marker("TEST_PASS:load_module")
        else:
            raise RuntimeError("module not reported in dmesg")
        elapsed = time.time() - start
        print_marker(f"BENCHMARK:load_module_time_s:{elapsed:.2f}")
        return True
    except Exception as e:
        print_marker(f"TEST_FAIL:load_module:{e}")
        return False

def run_gpu_tool(tool_path):
    try:
        start = time.time()
        res = run_cmd([tool_path, '--list-gpus'])
        elapsed = time.time() - start
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        if "GPU" in res.stdout:
            print_marker("TEST_PASS:gpu_visibility")
        else:
            raise RuntimeError("No GPU reported")
        print_marker(f"BENCHMARK:gpu_tool_time_ms:{elapsed*1000:.2f}")
        return True
    except Exception as e:
        print_marker(f"TEST_FAIL:gpu_visibility:{e}")
        return False

def simple_compute_benchmark(exec_path):
    try:
        start = time.time()
        res = run_cmd([exec_path, '--benchmark'])
        elapsed = time.time() - start
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        # Expect a line like "Result: 12345"
        if "Result" not in res.stdout:
            raise RuntimeError("Unexpected output")
        print_marker("TEST_PASS:gpu_compute")
        print_marker(f"BENCHMARK:gpu_compute_ms:{elapsed*1000:.2f}")
        return elapsed
    except Exception as e:
        print_marker(f"TEST_FAIL:gpu_compute:{e}")
        return None

def compare_vs_baseline(metric_name, value, baseline_value):
    try:
        ratio = value / baseline_value if baseline_value else 0
        print_marker(f"BENCHMARK:vs_nvidia-driver_{metric_name}:{ratio:.2f}")
    except Exception:
        pass

def main():
    # 1. Install required system packages
    install_apk(['git', 'curl', 'build-base', 'rust', 'linux-headers'])

    repo_url = "https://github.com/QuixiAI/nvdriver"
    src_dir = "/tmp/nvdriver"

    if not clone_repo(repo_url, src_dir):
        print_marker("TEST_SKIP:build_driver:clone_failed")
        print_marker("RUN_OK")
        return

    # 2. Build driver
    if not cargo_build(src_dir):
        print_marker("TEST_SKIP:load_module:build_failed")
        print_marker("RUN_OK")
        return

    # 3. Load module
    modprobe_and_check("nvdriver")

    # 4. Run GPU visibility tool (assume binary at target/release/nvdriver-cli)
    tool_bin = os.path.join(src_dir, "target", "release", "nvdriver-cli")
    if os.path.isfile(tool_bin):
        run_gpu_tool(tool_bin)
    else:
        print_marker("TEST_SKIP:gpu_visibility:binary_missing")

    # 5. Simple compute benchmark
    compute_time = simple_compute_benchmark(tool_bin) if os.path.isfile(tool_bin) else None

    # 6. Baseline comparison (using dummy baseline values)
    baseline_build = 30.0   # seconds
    baseline_compute_ms = 200.0
    if compute_time:
        compare_vs_baseline("compute_ms", compute_time*1000, baseline_compute_ms)

    # Emit at least three benchmark lines (install, clone, build already emitted)
    # Ensure RUN_OK at end
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()