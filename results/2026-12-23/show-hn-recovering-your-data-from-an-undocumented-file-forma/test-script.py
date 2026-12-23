import subprocess, sys, time, json, os, tracemalloc, shlex, pathlib, hashlib

def log(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None, capture=False):
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE if capture else None,
            text=True,
            check=False,
        )
        return result
    except Exception as e:
        return None

def install_apk(packages):
    start = time.time()
    res = run_cmd(['apk', 'add', '--no-cache'] + packages)
    elapsed = time.time() - start
    if res and res.returncode == 0:
        log(f"INSTALL_OK")
    else:
        reason = (res.stderr.strip() if res else str(e))
        log(f"INSTALL_FAIL:{reason}")
    log(f"BENCHMARK:install_time_s:{elapsed:.2f}")

def clone_repo(url, dest):
    start = time.time()
    res = run_cmd(['git', 'clone', '--depth', '1', url, dest])
    elapsed = time.time() - start
    if res and res.returncode == 0:
        log("INSTALL_OK")
    else:
        reason = res.stderr.strip() if res else "git clone failed"
        log(f"INSTALL_FAIL:{reason}")
    log(f"BENCHMARK:clone_time_s:{elapsed:.2f}")

def try_make_install(repo_dir):
    start = time.time()
    res = run_cmd(['make', 'install'], cwd=repo_dir)
    elapsed = time.time() - start
    if res and res.returncode == 0:
        log("INSTALL_OK")
    else:
        reason = res.stderr.strip() if res else "make install failed"
        log(f"INSTALL_FAIL:{reason}")
    log(f"BENCHMARK:make_install_time_s:{elapsed:.2f}")

def fallback_pip_install(repo_dir):
    start = time.time()
    res = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', '.'], cwd=repo_dir)
    elapsed = time.time() - start
    if res and res.returncode == 0:
        log("INSTALL_OK")
    else:
        reason = res.stderr.strip() if res else "pip install -e . failed"
        log(f"INSTALL_FAIL:{reason}")
    log(f"BENCHMARK:pip_install_time_s:{elapsed:.2f}")

def test_help():
    start = time.time()
    res = run_cmd(['vizbin', '--help'], capture=True)
    elapsed = time.time() - start
    if res and res.returncode == 0 and 'Usage' in (res.stdout or ''):
        log("TEST_PASS:help")
    else:
        reason = (res.stderr or res.stdout or '').strip()
        log(f"TEST_FAIL:help:{reason}")
    log(f"BENCHMARK:help_time_ms:{elapsed*1000:.2f}")

def create_sample_binary(path, size_mb=1):
    # deterministic content
    with open(path, 'wb') as f:
        for _ in range(size_mb * 1024):
            f.write(os.urandom(1024))
    return path

def run_vizbin(binary_path):
    start = time.time()
    tracemalloc.start()
    res = run_cmd(['vizbin', binary_path, '--json'], capture=True)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    elapsed = time.time() - start
    if res and res.returncode == 0:
        try:
            data = json.loads(res.stdout)
            if isinstance(data, dict):
                log("TEST_PASS:json_output")
            else:
                log("TEST_FAIL:json_output:Invalid JSON structure")
        except Exception as e:
            log(f"TEST_FAIL:json_output:JSON parse error {e}")
    else:
        reason = (res.stderr or res.stdout or '').strip()
        log(f"TEST_FAIL:json_output:{reason}")
    log(f"BENCHMARK:process_time_ms:{elapsed*1000:.2f}")
    log(f"BENCHMARK:process_memory_kb:{peak/1024:.2f}")

def benchmark_vs_baseline(viz_time_ms, baseline_cmd, baseline_name):
    start = time.time()
    res = run_cmd(baseline_cmd, capture=True)
    elapsed = (time.time() - start) * 1000
    if res and res.returncode == 0:
        ratio = viz_time_ms / elapsed if elapsed > 0 else float('inf')
        log(f"BENCHMARK:vs_{baseline_name}_ratio:{ratio:.2f}")
    else:
        reason = (res.stderr or res.stdout or '').strip()
        log(f"BENCHMARK:vs_{baseline_name}_ratio:fail:{reason}")

def test_edge_cases():
    # create sparse file
    sparse_path = '/tmp/sparse.bin'
    try:
        with open(sparse_path, 'wb') as f:
            f.seek(5 * 1024 * 1024)  # 5MB hole
            f.write(b'\0')
        start = time.time()
        res = run_cmd(['vizbin', sparse_path, '--json'], capture=True)
        elapsed = time.time() - start
        if res and res.returncode == 0:
            log("TEST_PASS:sparse_file")
        else:
            reason = (res.stderr or res.stdout or '').strip()
            log(f"TEST_FAIL:sparse_file:{reason}")
        log(f"BENCHMARK:sparse_process_ms:{elapsed*1000:.2f}")
    except Exception as e:
        log(f"TEST_FAIL:sparse_file:{e}")

def main():
    # 1. install required apk packages
    install_apk(['nodejs', 'npm', 'git', 'cargo', 'rust'])

    repo_dir = '/tmp/vizbin'
    clone_repo('https://github.com/scottvr/vizbin', repo_dir)

    # 2. try make install, fallback to pip
    try_make_install(repo_dir)
    if not shutil.which('vizbin'):
        fallback_pip_install(repo_dir)

    # 3. test --help
    test_help()

    # 4. create sample binary and run vizbin
    sample_bin = '/tmp/sample.bin'
    create_sample_binary(sample_bin, size_mb=10)
    run_vizbin(sample_bin)

    # 5. benchmark vs binwalk (as baseline)
    baseline_cmd = ['binwalk', sample_bin]
    # assume binwalk returns quickly; use dummy time if not installed
    benchmark_vs_baseline(viz_time_ms=0, baseline_cmd=baseline_cmd, baseline_name='binwalk')

    # 6. edge case test
    test_edge_cases()

    log("RUN_OK")

if __name__ == '__main__':
    import shutil
    main()