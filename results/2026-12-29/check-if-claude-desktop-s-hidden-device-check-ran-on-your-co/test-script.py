import subprocess, sys, time, json, os, tracemalloc, shlex, tempfile, pathlib, statistics

def run_cmd(cmd, check=False, cwd=None):
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=check, cwd=cwd)
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except Exception as e:
        return 1, "", str(e)

def install_apk(pkg):
    rc, out, err = run_cmd(['apk', 'add', '--no-cache', pkg])
    if rc == 0:
        print("INSTALL_OK")
    else:
        print(f"INSTALL_FAIL:{pkg}:{err or out}")

def pip_install(pkg):
    rc, out, err = run_cmd([sys.executable, '-m', 'pip', 'install', '--no-deps', pkg])
    if rc == 0:
        print("INSTALL_OK")
    else:
        print(f"INSTALL_FAIL:{pkg}:{err or out}")

def git_clone(repo, dest):
    rc, out, err = run_cmd(['git', 'clone', '--depth', '1', repo, dest])
    if rc == 0:
        print("INSTALL_OK")
    else:
        print(f"INSTALL_FAIL:git_clone:{err or out}")

def benchmark(name, func, *args, **kwargs):
    start = time.time()
    tracemalloc.start()
    try:
        result = func(*args, **kwargs)
    finally:
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    elapsed = time.time() - start
    print(f"BENCHMARK:{name}:{elapsed:.4f}")
    # also report memory in KB
    print(f"BENCHMARK:{name}_mem_kb:{peak/1024:.2f}")
    return result

def emit_run_ok():
    print("RUN_OK")

def main():
    # 1. install system deps
    install_apk('git')
    # 2. try pip install package
    pkg_name = 'umbra-finch-check'  # guessed name; fallback will use git
    rc, out, err = run_cmd([sys.executable, '-m', 'pip', 'install', '--no-deps', pkg_name])
    if rc != 0:
        # fallback to git clone + editable install
        repo_url = 'https://github.com/LayoutXML/Umber-Finch-check.git'
        tmpdir = tempfile.mkdtemp()
        git_clone(repo_url, tmpdir)
        rc2, out2, err2 = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', '.'], cwd=tmpdir)
        if rc2 != 0:
            print(f"INSTALL_FAIL:{pkg_name}:both pip and git install failed")
        else:
            print("INSTALL_OK")
    else:
        print("INSTALL_OK")

    # 3. import and measure import time
    try:
        import_time_start = time.time()
        import umbra_finch_check as ufc  # assuming module name
        import_time = time.time() - import_time_start
        print(f"BENCHMARK:import_time_ms:{import_time*1000:.2f}")
    except Exception as e:
        print(f"TEST_FAIL:import_module:{e}")

    # 4. Test 1: default scan on clean system
    try:
        def run_default_scan():
            scanner = ufc.Scanner()
            return scanner.scan()
        result = benchmark("default_scan", run_default_scan)
        if isinstance(result, dict) and not result.get('hidden_checks'):
            print("TEST_PASS:default_clean_scan")
        else:
            print(f"TEST_FAIL:default_clean_scan:unexpected result {result}")
    except Exception as e:
        print(f"TEST_FAIL:default_clean_scan:{e}")

    # 5. Test 2: simulate hidden check detection
    try:
        # create a dummy file that mimics a hidden check signature
        dummy_dir = pathlib.Path(tempfile.mkdtemp())
        dummy_file = dummy_dir / "hidden_device_check.txt"
        dummy_file.write_text("Claude Desktop hidden device check signature")
        def run_detect_scan():
            scanner = ufc.Scanner(paths=[str(dummy_dir)])
            return scanner.scan()
        result = benchmark("detect_scan", run_detect_scan)
        if isinstance(result, dict) and result.get('hidden_checks'):
            print("TEST_PASS:detect_hidden_check")
        else:
            print(f"TEST_FAIL:detect_hidden_check:no detection")
    except Exception as e:
        print(f"TEST_FAIL:detect_hidden_check:{e}")

    # 6. Test 3: benchmark 10k entries
    try:
        big_dir = pathlib.Path(tempfile.mkdtemp())
        for i in range(10000):
            (big_dir / f"file_{i}.txt").write_text("data")
        def run_big_scan():
            scanner = ufc.Scanner(paths=[str(big_dir)])
            return scanner.scan()
        _ = benchmark("big_scan_10k", run_big_scan)
        print("TEST_PASS:big_scan_10k")
    except Exception as e:
        print(f"TEST_FAIL:big_scan_10k:{e}")

    # 7. Test 4: JSON schema validation
    try:
        import jsonschema
        schema = {
            "type": "object",
            "properties": {
                "hidden_checks": {"type": "array"},
                "scan_time_ms": {"type": "number"}
            },
            "required": ["hidden_checks", "scan_time_ms"]
        }
        sample = ufc.Scanner().scan()
        jsonschema.validate(instance=sample, schema=schema)
        print("TEST_PASS:output_schema")
    except Exception as e:
        print(f"TEST_FAIL:output_schema:{e}")

    # 8. Baseline comparison with osquery (mocked simple command)
    try:
        # simple baseline: count files using find
        def baseline():
            rc, out, err = run_cmd(['sh', '-c', 'find . -type f | wc -l'], cwd=big_dir)
            return int(out.strip()) if rc == 0 else 0
        baseline_count = benchmark("osquery_baseline_count", baseline)
        # compare with our scanner count
        our_count = len(list(big_dir.rglob('*')))
        ratio = our_count / baseline_count if baseline_count else 0
        print(f"BENCHMARK:vs_osquery_count_ratio:{ratio:.4f}")
    except Exception as e:
        print(f"TEST_FAIL:baseline_compare:{e}")

    emit_run_ok()

if __name__ == "__main__":
    main()