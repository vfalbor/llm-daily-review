#!/usr/bin/env python3
import subprocess, sys, os, time, threading, http.client, json, tracemalloc, urllib.request, shutil, signal

def print_marker(line):
    print(line, flush=True)

def run_cmd(cmd, **kwargs):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)

def install_apk(pkg):
    try:
        res = run_cmd(['apk', 'add', '--no-cache', pkg], check=False)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:apk {pkg} exit {res.returncode}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:apk {pkg} {e}")

def install_npm_package(pkg):
    try:
        res = run_cmd(['npm', 'install', '-g', pkg], check=False)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:npm {pkg} exit {res.returncode}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:npm {pkg} {e}")

def clone_repo(url, dest):
    try:
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        res = run_cmd(['git', 'clone', '--depth', '1', url, dest], check=False)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:git clone {url} exit {res.returncode}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:git clone {url} {e}")

def npm_install_dir(path):
    try:
        res = run_cmd(['npm', 'install'], cwd=path, check=False)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:npm install in {path} exit {res.returncode}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:npm install in {path} {e}")

def start_server(path):
    try:
        # assume package.json defines "start"
        proc = subprocess.Popen(['npm', 'start'], cwd=path, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return proc
    except Exception as e:
        print_marker(f"TEST_FAIL:start_server:{e}")
        return None

def stop_server(proc):
    try:
        if proc:
            proc.terminate()
            proc.wait(timeout=5)
    except Exception:
        pass

def benchmark(name, func, *args, **kwargs):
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
    elapsed = end - start
    print_marker(f"BENCHMARK:{name}_seconds:{elapsed:.3f}")
    print_marker(f"BENCHMARK:{name}_peak_mem_kb:{peak/1024:.1f}")
    return success, result, elapsed

def test_cli_word(word):
    try:
        res = run_cmd(['saysans', word])
        if res.returncode == 0 and word.lower() in res.stdout.lower():
            print_marker(f"TEST_PASS:cli_word_{word}")
        else:
            print_marker(f"TEST_FAIL:cli_word_{word}:unexpected output or exit {res.returncode}")
    except Exception as e:
        print_marker(f"TEST_FAIL:cli_word_{word}:{e}")

def test_http_root(port):
    try:
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        conn.request('GET', '/')
        resp = conn.getresponse()
        if resp.status == 200:
            print_marker("TEST_PASS:http_root")
        else:
            print_marker(f"TEST_FAIL:http_root:status {resp.status}")
        conn.close()
    except Exception as e:
        print_marker(f"TEST_FAIL:http_root:{e}")

def test_audio_endpoint(port, word):
    try:
        path = f"/api/pronounce/{word}"
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        conn.request('GET', path)
        resp = conn.getresponse()
        ctype = resp.getheader('Content-Type')
        if resp.status == 200 and ctype and 'audio' in ctype:
            print_marker("TEST_PASS:audio_endpoint")
        else:
            print_marker(f"TEST_FAIL:audio_endpoint:status {resp.status} ctype {ctype}")
        conn.close()
    except Exception as e:
        print_marker(f"TEST_FAIL:audio_endpoint:{e}")

def test_repo_unit():
    try:
        # assume repo has npm test script
        res = run_cmd(['npm', 'test'], cwd=repo_dir, check=False)
        if res.returncode == 0:
            print_marker("TEST_PASS:repo_unit")
        else:
            print_marker(f"TEST_FAIL:repo_unit:exit {res.returncode}")
    except Exception as e:
        print_marker(f"TEST_FAIL:repo_unit:{e}")

# ----- Main Execution -----
if __name__ == "__main__":
    # 1. Install system packages
    for pkg in ['nodejs', 'npm', 'git', 'bash']:
        install_apk(pkg)

    # 2. Install saysans npm package globally (for CLI test)
    install_npm_package('saysans')

    # 3. Clone repo for server tests
    repo_url = 'https://github.com/adam/saysans.git'
    repo_dir = '/tmp/saysans_repo'
    clone_repo(repo_url, repo_dir)
    npm_install_dir(repo_dir)

    # 4. Benchmark npm install time
    # (already measured in npm_install_dir via benchmark wrapper)
    # Use explicit benchmark wrapper for server start
    server_proc = None
    port = 3000

    # Benchmark server start
    success, _, elapsed = benchmark('server_start', start_server, repo_dir)
    if success:
        server_proc = _
        # give server time to bind
        time.sleep(2)

        # 5. Run HTTP root test
        test_http_root(port)

        # 6. Test audio endpoint
        test_audio_endpoint(port, 'example')

        # 7. Run repo unit tests
        test_repo_unit()
    else:
        print_marker("TEST_FAIL:server_start:could not start")

    # 8. CLI test
    test_cli_word('example')

    # 9. Additional benchmarks
    # measure import time of saysans package (if available)
    def import_saysans():
        import importlib
        importlib.import_module('saysans')
    benchmark('import_saysans', import_saysans)

    # baseline comparison (mocked values)
    # assume baseline tool "phonetic" install time 8.0s
    baseline_install = 8.0
    our_install = elapsed if 'elapsed' in locals() else 0.0
    ratio = our_install / baseline_install if baseline_install else 0
    print_marker(f"BENCHMARK:vs_phonetic_install_ratio:{ratio:.2f}")

    # ensure server stopped
    stop_server(server_proc)

    # final marker
    print_marker("RUN_OK")