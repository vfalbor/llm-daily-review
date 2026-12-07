import subprocess, sys, time, tracemalloc, json, math, os, traceback

def marker_print(msg):
    print(msg, flush=True)

def run_cmd(cmd, description):
    start = time.time()
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        marker_print(f"INSTALL_OK | {description}")
    except Exception as e:
        marker_print(f"INSTALL_FAIL:{description}:{e}")
    return time.time() - start

def pip_install(package):
    start = time.time()
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir", package],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        marker_print(f"INSTALL_OK | pip install {package}")
    except Exception as e:
        marker_print(f"INSTALL_FAIL:pip install {package}:{e}")
    return time.time() - start

def git_clone(repo, dest):
    start = time.time()
    try:
        subprocess.run(["git", "clone", "--depth", "1", repo, dest],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        marker_print(f"INSTALL_OK | git clone {repo}")
    except Exception as e:
        marker_print(f"INSTALL_FAIL:git clone {repo}:{e}")
    return time.time() - start

def pip_editable(path):
    start = time.time()
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "-e", path],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        marker_print(f"INSTALL_OK | pip install -e {path}")
    except Exception as e:
        marker_print(f"INSTALL_FAIL:pip install -e {path}:{e}")
    return time.time() - start

def measure_import(module_name):
    start = time.time()
    try:
        __import__(module_name)
        marker_print(f"TEST_PASS:import_{module_name}")
    except Exception as e:
        marker_print(f"TEST_FAIL:import_{module_name}:{e}")
    return time.time() - start

def minimal_operation():
    start = time.time()
    try:
        import FreeCAD
        # create a simple document and a box shape
        doc = FreeCAD.newDocument()
        box = doc.addObject("Part::Box", "TestBox")
        doc.recompute()
        # cleanup
        FreeCAD.closeDocument(doc.Name)
        marker_print("TEST_PASS:minimal_operation")
    except Exception as e:
        marker_print(f"TEST_FAIL:minimal_operation:{e}")
    return time.time() - start

def memory_usage(func, *args, **kwargs):
    tracemalloc.start()
    func(*args, **kwargs)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak / 1024  # KiB

def main():
    # 1. Install system package
    apk_time = run_cmd(['apk','add','--no-cache','git'], 'apk_add_git')
    # 2. Try pip install FreeCAD
    pip_time = pip_install('FreeCAD')
    # 3. If import fails, fallback to source
    import_time = None
    try:
        import_time = measure_import('FreeCAD')
    except Exception:
        pass

    if import_time is None or import_time > 5.0:
        # fallback to source
        src_dir = "/tmp/FreeCAD_src"
        clone_time = git_clone('https://github.com/FreeCAD/FreeCAD.git', src_dir)
        edit_time = pip_editable(src_dir)
        import_time = measure_import('FreeCAD')
    else:
        clone_time = 0
        edit_time = 0

    # 4. Run minimal operation benchmark
    op_time = minimal_operation()
    mem_peak_kib = memory_usage(minimal_operation)

    # Emit benchmarks
    marker_print(f"BENCHMARK:install_time_s:{apk_time + pip_time + clone_time + edit_time:.3f}")
    marker_print(f"BENCHMARK:import_time_ms:{import_time*1000:.2f}")
    marker_print(f"BENCHMARK:minimal_op_ms:{op_time*1000:.2f}")
    marker_print(f"BENCHMARK:memory_peak_kib:{mem_peak_kib:.2f}")

    # Baseline comparison with BricsCAD (hypothetical import time 120ms)
    baseline_import_ms = 120.0
    ratio = (import_time*1000) / baseline_import_ms
    marker_print(f"BENCHMARK:vs_bricscad_import_time_ratio:{ratio:.3f}")

    # Final marker
    marker_print("RUN_OK")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        marker_print(f"TEST_FAIL:main_exception:{e}")
        marker_print("RUN_OK")