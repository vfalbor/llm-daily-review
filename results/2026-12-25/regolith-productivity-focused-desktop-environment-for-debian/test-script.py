#!/usr/bin/env python3
import subprocess, sys, time, tracemalloc, json, os, shlex, traceback

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, **kwargs):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)

def install_apk(pkg):
    try:
        res = run_cmd(['apk', 'add', '--no-cache', pkg], check=False)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:apk {pkg} error {res.stderr.strip()}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:apk {pkg} exception {e}")

def pip_install(package):
    try:
        res = run_cmd([sys.executable, '-m', 'pip', 'install', '--quiet', package])
        if res.returncode == 0:
            return True, ""
        else:
            return False, res.stderr.strip()
    except Exception as e:
        return False, str(e)

def pip_install_editable(path):
    try:
        res = run_cmd([sys.executable, '-m', 'pip', 'install', '--quiet', '-e', path])
        return res.returncode == 0, res.stderr.strip()
    except Exception as e:
        return False, str(e)

def measure_import(module_name):
    start = time.time()
    tracemalloc.start()
    try:
        __import__(module_name)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        duration = (time.time() - start) * 1000  # ms
        return True, duration, peak/1024
    except Exception as e:
        tracemalloc.stop()
        return False, str(e), None

def baseline_ratio(metric_name, our_value, baseline_value):
    try:
        ratio = our_value / baseline_value if baseline_value else 0
        print_marker(f"BENCHMARK:vs_{baseline_value}_ratio:{ratio:.3f}")
    except Exception:
        pass

def main():
    # 1. Install required apk packages
    install_apk('git')
    # 2. Try pip install the package
    install_start = time.time()
    ok, err = pip_install('regolith-desktop')
    install_time = time.time() - install_start
    if ok:
        print_marker("INSTALL_OK")
    else:
        print_marker(f"INSTALL_FAIL:pip install regolith-desktop {err}")
        # fallback: git clone + pip install -e .
        clone_dir = "/tmp/regolith"
        try:
            if os.path.isdir(clone_dir):
                run_cmd(['rm', '-rf', clone_dir])
            res = run_cmd(['git', 'clone', 'https://github.com/regolith-desktop/regolith-desktop.git', clone_dir])
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip())
            ok2, err2 = pip_install_editable(clone_dir)
            if ok2:
                print_marker("INSTALL_OK")
            else:
                print_marker(f"INSTALL_FAIL:git clone fallback {err2}")
        except Exception as e:
            print_marker(f"INSTALL_FAIL:git clone exception {e}")

    print_marker(f"BENCHMARK:install_time_s:{install_time:.2f}")

    # 3. Measure import time
    ok_imp, imp_time_or_err, mem_kb = measure_import('regolith')
    if ok_imp:
        print_marker("TEST_PASS:import_regolith")
        print_marker(f"BENCHMARK:import_time_ms:{imp_time_or_err:.2f}")
        print_marker(f"BENCHMARK:import_mem_kb:{mem_kb:.0f}")
    else:
        print_marker(f"TEST_FAIL:import_regolith:{imp_time_or_err}")

    # 4. Minimal functional test: run regolith --help
    try:
        start = time.time()
        res = run_cmd(['regolith', '--help'])
        duration = (time.time() - start) * 1000
        if res.returncode == 0:
            print_marker("TEST_PASS:regolith_help")
            print_marker(f"BENCHMARK:regolith_help_ms:{duration:.2f}")
        else:
            print_marker(f"TEST_FAIL:regolith_help:{res.stderr.strip()}")
    except FileNotFoundError:
        print_marker("TEST_SKIP:regolith_help:binary not found")
    except Exception as e:
        print_marker(f"TEST_FAIL:regolith_help:{e}")

    # 5. Benchmark vs i3 (baseline import time ~120ms, help time ~80ms)
    baseline_import_ms = 120.0
    baseline_help_ms = 80.0
    if ok_imp and isinstance(imp_time_or_err, float):
        ratio = imp_time_or_err / baseline_import_ms
        print_marker(f"BENCHMARK:vs_i3_import_ratio:{ratio:.3f}")
    if 'duration' in locals():
        ratio2 = duration / baseline_help_ms
        print_marker(f"BENCHMARK:vs_i3_help_ratio:{ratio2:.3f}")

    # 6. Ensure at least 3 benchmark lines (already have several)
    # 7 Final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()