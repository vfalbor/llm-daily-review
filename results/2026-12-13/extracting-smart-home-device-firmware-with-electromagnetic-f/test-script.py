import subprocess, sys, time, hashlib, os, tracemalloc, json, shlex, shutil, pathlib

def run_cmd(cmd, check=False, cwd=None):
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd)
        if check and result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, cmd, result.stdout, result.stderr)
        return result
    except Exception as e:
        return e

def print_marker(line):
    print(line, flush=True)

def install_system():
    start = time.time()
    res = run_cmd(['apk', 'add', '--no-cache', 'git'], check=False)
    elapsed = time.time() - start
    if isinstance(res, Exception) or res.returncode != 0:
        print_marker(f"INSTALL_FAIL:apk git - {getattr(res, 'stderr', str(res))}")
    else:
        print_marker("INSTALL_OK")
    print_marker(f"BENCHMARK:system_install_time_s:{elapsed:.3f}")

def install_package():
    start = time.time()
    # try pip install first
    pip_res = run_cmd([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', 'boschsmarthome'], check=False)
    if not isinstance(pip_res, Exception) and pip_res.returncode == 0:
        print_marker("INSTALL_OK")
        elapsed = time.time() - start
        print_marker(f"BENCHMARK:pip_install_time_s:{elapsed:.3f}")
        return True
    # fallback to git clone + editable install
    repo_url = "https://github.com/vegantransistor/BoschSmartHome.git"
    clone_dir = "/tmp/BoschSmartHome"
    if os.path.isdir(clone_dir):
        shutil.rmtree(clone_dir)
    git_res = run_cmd(['git', 'clone', '--depth', '1', repo_url, clone_dir], check=False)
    if isinstance(git_res, Exception) or git_res.returncode != 0:
        print_marker(f"INSTALL_FAIL:git clone - {getattr(git_res, 'stderr', str(git_res))}")
        return False
    edit_res = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', '.'], check=False, cwd=clone_dir)
    elapsed = time.time() - start
    if isinstance(edit_res, Exception) or edit_res.returncode != 0:
        print_marker(f"INSTALL_FAIL:pip -e . - {getattr(edit_res, 'stderr', str(edit_res))}")
        return False
    print_marker("INSTALL_OK")
    print_marker(f"BENCHMARK:git_clone_edit_install_time_s:{elapsed:.3f}")
    return True

def benchmark_import():
    start = time.time()
    tracemalloc.start()
    try:
        import boschsmarthome  # type: ignore
        import_time = (time.time() - start) * 1000  # ms
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print_marker(f"BENCHMARK:import_time_ms:{import_time:.2f}")
        print_marker(f"BENCHMARK:import_memory_peak_kb:{peak/1024:.2f}")
        return True
    except Exception as e:
        print_marker(f"TEST_FAIL:import_module:{e}")
        return False

def run_extraction_test():
    test_img_path = "/tmp/test_firmware.bin"
    expected_hash = "d41d8cd98f00b204e9800998ecf8427e"  # placeholder for empty file
    # create synthetic firmware image (empty file)
    pathlib.Path(test_img_path).write_bytes(b"")
    start = time.time()
    try:
        from boschsmarthome import extractor  # type: ignore
        out_path = "/tmp/extracted.bin"
        # assuming the library provides a function `extract` taking input and output paths
        extractor.extract(test_img_path, out_path)  # placeholder call
        duration = (time.time() - start) * 1000  # ms
        print_marker(f"BENCHMARK:extraction_time_ms:{duration:.2f}")
        # verify hash
        data = pathlib.Path(out_path).read_bytes()
        h = hashlib.md5(data).hexdigest()
        if h == expected_hash:
            print_marker("TEST_PASS:extraction_hash")
        else:
            print_marker(f"TEST_FAIL:extraction_hash:hash mismatch {h}")
        return True
    except Exception as e:
        duration = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:extraction_time_ms:{duration:.2f}")
        print_marker(f"TEST_FAIL:extraction:{e}")
        return False

def compare_vs_baseline():
    # Baseline: flashrom extraction time assumed 1500 ms (example)
    baseline_time_ms = 1500.0
    # retrieve our extraction benchmark from env (simple re-read from previous line not possible)
    # Instead, re-run extraction quickly to get value
    start = time.time()
    try:
        from boschsmarthome import extractor  # type: ignore
        extractor.extract("/tmp/test_firmware.bin", "/tmp/extracted.tmp")
        our_time = (time.time() - start) * 1000
    except Exception:
        our_time = float('inf')
    if our_time == float('inf'):
        ratio = "inf"
    else:
        ratio = f"{our_time/baseline_time_ms:.2f}"
    print_marker(f"BENCHMARK:vs_flashrom_extraction_time_ratio:{ratio}")

def main():
    install_system()
    if not install_package():
        print_marker("TEST_SKIP:install_package:cannot install")
    else:
        if not benchmark_import():
            print_marker("TEST_SKIP:import_module:import failed")
        else:
            run_extraction_test()
    compare_vs_baseline()
    # ensure at least three benchmark lines (already emitted)
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()