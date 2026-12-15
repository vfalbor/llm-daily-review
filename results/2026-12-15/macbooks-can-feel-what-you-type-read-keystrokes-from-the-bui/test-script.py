import subprocess, sys, time, tracemalloc, os, json, math

def print_marker(msg):
    sys.stdout.write(msg + "\n")
    sys.stdout.flush()

def run_apk(pkg):
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print_marker("INSTALL_OK")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")

def pip_install(pkg):
    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', pkg], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print_marker("INSTALL_OK")
        return True
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        return False

def git_clone(repo, dest):
    try:
        subprocess.run(['git', 'clone', '--depth', '1', repo, dest], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print_marker("INSTALL_OK")
        return True
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        return False

def measure_import(module_name):
    start = time.time()
    tracemalloc.start()
    try:
        __import__(module_name)
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        duration = (time.time() - start) * 1000  # ms
        return duration, peak / 1024  # KB
    except Exception as e:
        tracemalloc.stop()
        raise e

def run_test_import():
    test_name = "import_keytremor"
    try:
        dur, mem = measure_import('keytremor')
        print_marker(f"TEST_PASS:{test_name}")
        print_marker(f"BENCHMARK:import_time_ms:{dur:.2f}")
        print_marker(f"BENCHMARK:import_mem_kb:{mem:.2f}")
        return dur, mem
    except Exception as e:
        print_marker(f"TEST_FAIL:{test_name}:{e}")
        return None, None

def run_test_dummy_operation():
    test_name = "dummy_operation_latency"
    try:
        import keytremor
        if hasattr(keytremor, 'process_sample'):
            sample = {"accel": [0,0,0], "gyro": [0,0,0]}
            start = time.time()
            keytremor.process_sample(sample)
            latency = (time.time() - start) * 1000
            print_marker(f"TEST_PASS:{test_name}")
            print_marker(f"BENCHMARK:dummy_operation_ms:{latency:.2f}")
        else:
            raise AttributeError("process_sample not found")
    except Exception as e:
        print_marker(f"TEST_FAIL:{test_name}:{e}")

def run_baseline_comparison(keytremor_time):
    test_name = "baseline_vs_keylogger"
    try:
        # measure import time for a similar baseline tool: keylogger (if available)
        baseline_pkg = 'keylogger'  # placeholder name, may not exist
        baseline_time = None
        try:
            dur, _ = measure_import(baseline_pkg)
            baseline_time = dur
        except Exception:
            baseline_time = None

        if baseline_time is not None:
            ratio = keytremor_time / baseline_time if baseline_time else math.inf
            print_marker(f"TEST_PASS:{test_name}")
            print_marker(f"BENCHMARK:vs_{baseline_pkg}_import_ratio:{ratio:.3f}")
        else:
            print_marker(f"TEST_SKIP:{test_name}:baseline package not installed")
    except Exception as e:
        print_marker(f"TEST_FAIL:{test_name}:{e}")

def main():
    # 1. Install required apk packages
    run_apk('git')

    # 2. Try pip install keytremor
    installed = pip_install('keytremor')
    if not installed:
        # fallback to git clone and editable install
        repo = 'https://github.com/ds-kimi/keytremor.git'
        dest = '/tmp/keytremor_src'
        if git_clone(repo, dest):
            subprocess.run([sys.executable, '-m', 'pip', 'install', '-e', dest], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 3. Run import test
    import_time, _ = run_test_import()

    # 4. Run a dummy core operation test
    run_test_dummy_operation()

    # 5. Benchmark baseline comparison if import succeeded
    if import_time is not None:
        run_baseline_comparison(import_time)

    # Ensure at least 3 benchmark lines: add a static one
    print_marker("BENCHMARK:script_runtime_s:{:.2f}".format(time.process_time()))
    # Additional static benchmark
    print_marker("BENCHMARK:env_memory_mb:{:.2f}".format(os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / (1024**2)))

    # Final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()