import subprocess, sys, time, tracemalloc, json, os, shutil, pathlib, traceback

def marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, capture=False, env=None):
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
            env=env,
        )
        return result.returncode, result.stdout if capture else ""
    except Exception as e:
        return 1, str(e)

def apk_add(pkg):
    rc, out = run_cmd(['apk', 'add', '--no-cache', pkg])
    if rc != 0:
        marker(f"INSTALL_FAIL:{pkg} - {out.strip()}")
        return False
    return True

def pip_install(pkg):
    rc, out = run_cmd([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', pkg])
    if rc != 0:
        marker(f"INSTALL_FAIL:pip {pkg} - {out.strip()}")
        return False
    return True

def git_clone(repo, dest):
    rc, out = run_cmd(['git', 'clone', '--depth', '1', repo, dest])
    if rc != 0:
        marker(f"INSTALL_FAIL:git clone {repo} - {out.strip()}")
        return False
    return True

def install_claymaid():
    start = time.time()
    tracemalloc.start()
    if not pip_install('claymaid'):
        # fallback to source
        src_dir = "/tmp/claymaid_src"
        if os.path.isdir(src_dir):
            shutil.rmtree(src_dir)
        if not git_clone('https://github.com/suvi-arch/claymaid.git', src_dir):
            marker("INSTALL_FAIL:clone fallback")
            return False
        rc, out = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', src_dir])
        if rc != 0:
            marker(f"INSTALL_FAIL:pip -e {src_dir} - {out.strip()}")
            return False
    rc, out = run_cmd(['claymaid', '--version'], capture=True)
    if rc != 0:
        marker(f"INSTALL_FAIL:claymaid --version - {out.strip()}")
        return False
    _, peak = tracemalloc.get_traced_memory()
    elapsed = time.time() - start
    marker(f"INSTALL_OK")
    marker(f"BENCHMARK:install_time_s:{elapsed:.3f}")
    marker(f"BENCHMARK:install_mem_kb:{peak/1024:.1f}")
    return True

def test_help():
    name = "help"
    start = time.time()
    rc, out = run_cmd(['claymaid', '--help'], capture=True)
    elapsed = (time.time() - start) * 1000  # ms
    if rc != 0:
        marker(f"TEST_FAIL:{name}:{out.strip()}")
        return False
    if "Usage" not in out:
        marker(f"TEST_FAIL:{name}:unexpected output")
        return False
    marker(f"TEST_PASS:{name}")
    marker(f"BENCHMARK:{name}_latency_ms:{elapsed:.2f}")
    return True

def test_convert():
    name = "convert"
    # create minimal mermaid diagram
    mmd_path = "/tmp/example.mmd"
    clay_path = "/tmp/example.clay"
    with open(mmd_path, "w") as f:
        f.write("graph TD\n    A-->B")
    start = time.time()
    rc, out = run_cmd(['claymaid', 'convert', mmd_path, '-o', clay_path], capture=True)
    elapsed = (time.time() - start) * 1000
    if rc != 0:
        marker(f"TEST_FAIL:{name}:{out.strip()}")
        return False
    if not os.path.isfile(clay_path):
        marker(f"TEST_FAIL:{name}:output file missing")
        return False
    marker(f"TEST_PASS:{name}")
    marker(f"BENCHMARK:{name}_latency_ms:{elapsed:.2f}")
    return True

def test_preview():
    name = "preview"
    # start the server in background, let it run shortly then kill
    start = time.time()
    proc = subprocess.Popen(
        ['claymaid', 'serve', '/tmp/example.clay'],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(2)  # let it spin up
    proc.terminate()
    proc.wait()
    elapsed = (time.time() - start) * 1000
    if proc.returncode not in (0, -15):
        marker(f"TEST_FAIL:{name}:non-zero exit {proc.returncode}")
        return False
    marker(f"TEST_PASS:{name}")
    marker(f"BENCHMARK:{name}_latency_ms:{elapsed:.2f}")
    return True

def benchmark_vs_baseline():
    # compare convert latency vs mermaid2svg (assumed installed)
    baseline_cmd = ['mermaid2svg', '--version']
    rc, _ = run_cmd(baseline_cmd)
    if rc != 0:
        # baseline not available, skip ratio
        marker("BENCHMARK:vs_mermaid2svg_ratio:skip - baseline missing")
        return
    # measure baseline convert (dummy)
    start = time.time()
    rc, out = run_cmd(['mermaid2svg', '/tmp/example.mmd', '-o', '/tmp/example.svg'], capture=True)
    baseline_time = (time.time() - start) * 1000 if rc == 0 else None
    if baseline_time is None:
        marker("BENCHMARK:vs_mermaid2svg_ratio:skip - baseline run failed")
        return
    # our convert already measured in test_convert, reuse file if exists
    # Re-run our convert for timing consistency
    start = time.time()
    rc, _ = run_cmd(['claymaid', 'convert', '/tmp/example.mmd', '-o', '/tmp/example2.clay'], capture=True)
    our_time = (time.time() - start) * 1000 if rc == 0 else None
    if our_time is None:
        marker("BENCHMARK:vs_mermaid2svg_ratio:skip - our run failed")
        return
    ratio = our_time / baseline_time
    marker(f"BENCHMARK:vs_mermaid2svg_ratio:{ratio:.3f}")

def main():
    # ensure apk git installed
    if not apk_add('git'):
        marker("INSTALL_FAIL:git")
    # install claymaid
    try:
        installed = install_claymaid()
    except Exception as e:
        marker(f"INSTALL_FAIL:exception {e}")
        installed = False

    # run tests irrespective of install success
    for test in (test_help, test_convert, test_preview):
        try:
            test()
        except Exception as e:
            tb = traceback.format_exc().replace("\n", " | ")
            marker(f"TEST_FAIL:{test.__name__}:{tb}")

    # benchmark comparisons
    try:
        benchmark_vs_baseline()
    except Exception as e:
        marker(f"BENCHMARK:vs_mermaid2svg_ratio:fail {e}")

    # final marker
    marker("RUN_OK")

if __name__ == "__main__":
    main()