#!/usr/bin/env python3
import subprocess, sys, time, json, os, traceback, tracemalloc, socket, http.client, threading

def print_marker(msg):
    print(msg, flush=True)

def install_apk(pkg):
    try:
        start = time.time()
        res = subprocess.run(['apk','add','--no-cache',pkg], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        duration = time.time() - start
        if res.returncode == 0:
            print_marker(f"INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{res.stderr.strip() or 'apk error'}")
        return duration
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        return None

def pip_install(package):
    try:
        start = time.time()
        res = subprocess.run([sys.executable,'-m','pip','install',package], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        dur = time.time() - start
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{res.stderr.strip() or 'pip error'}")
        return dur
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        return None

def git_clone(repo, dest):
    try:
        start = time.time()
        res = subprocess.run(['git','clone',repo,dest], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        dur = time.time() - start
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{res.stderr.strip() or 'git error'}")
        return dur
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        return None

def measure_import(module_name):
    try:
        tracemalloc.start()
        start = time.time()
        __import__(module_name)
        import_time = (time.time() - start) * 1000  # ms
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print_marker(f"BENCHMARK:import_time_ms:{import_time:.2f}")
        return import_time
    except Exception as e:
        print_marker(f"TEST_FAIL:import_{module_name}:{e}")
        return None

def run_cli(args, cwd=None):
    try:
        start = time.time()
        res = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        dur = time.time() - start
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        return dur, res.stdout
    except Exception as e:
        raise

def test_generate():
    try:
        dur, out = run_cli([sys.executable,'-m','trapman','generate','--size','10','--output','maze.json'])
        print_marker(f"BENCHMARK:generate_time_s:{dur:.2f}")
        if not os.path.isfile('maze.json'):
            raise FileNotFoundError('maze.json not created')
        with open('maze.json') as f:
            data = json.load(f)
        if not isinstance(data, dict) or 'hosts' not in data:
            raise ValueError('Invalid JSON structure')
        if len(data['hosts']) != 10:
            raise AssertionError(f'expected 10 hosts, got {len(data["hosts"])}')
        print_marker("TEST_PASS:generate")
    except Exception as e:
        print_marker(f"TEST_FAIL:generate:{e}")

def test_serve():
    server_thread = None
    try:
        # start serve in background
        def target():
            subprocess.run([sys.executable,'-m','trapman','serve','--port','8000'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        server_thread = threading.Thread(target=target, daemon=True)
        server_thread.start()
        time.sleep(1)  # give time to start
        conn = http.client.HTTPConnection('127.0.0.1',8000, timeout=5)
        start = time.time()
        conn.request('GET','/health')
        resp = conn.getresponse()
        latency = (time.time() - start) * 1000
        body = resp.read().decode()
        conn.close()
        print_marker(f"BENCHMARK:serve_health_latency_ms:{latency:.2f}")
        if resp.status != 200:
            raise AssertionError(f'health status {resp.status}')
        print_marker("TEST_PASS:serve")
    except Exception as e:
        print_marker(f"TEST_FAIL:serve:{e}")
    finally:
        # attempt to stop server by terminating process (daemon thread will exit when script ends)
        pass

def benchmark_vs_baseline(metric, our_value, baseline_value):
    try:
        ratio = our_value / baseline_value if baseline_value else 0
        print_marker(f"BENCHMARK:vs_{baseline_value}_{metric}:{ratio:.2f}")
    except Exception:
        pass

def main():
    # 1. install apk packages
    apk_time = install_apk('git')
    if apk_time is not None:
        print_marker(f"BENCHMARK:apk_git_install_s:{apk_time:.2f}")

    # 2. pip install trapman
    pip_time = pip_install('trapman')
    if pip_time is not None:
        print_marker(f"BENCHMARK:pip_install_trapman_s:{pip_time:.2f}")

    # fallback to git clone if pip failed
    if pip_time is None:
        repo = 'https://github.com/colombo-77/trapman.git'
        clone_dir = '/tmp/trapman_src'
        clone_time = git_clone(repo, clone_dir)
        if clone_time is not None:
            print_marker(f"BENCHMARK:git_clone_s:{clone_time:.2f}")
            pip_time = pip_install('-e '+clone_dir)
            if pip_time is not None:
                print_marker(f"BENCHMARK:pip_editable_install_s:{pip_time:.2f}")

    # 3. measure import time
    import_time = measure_import('trapman')
    # baseline import time for similar tool (assume 150ms)
    baseline_import = 150.0
    if import_time is not None:
        benchmark_vs_baseline('import_time_ms', import_time, baseline_import)

    # 4. run generate test
    test_generate()

    # 5. run serve test
    test_serve()

    # 6. additional benchmark: count lines of generated file
    try:
        with open('maze.json') as f:
            lines = sum(1 for _ in f)
        print_marker(f"BENCHMARK:maze_json_lines:{lines}")
    except Exception as e:
        print_marker(f"TEST_FAIL:maze_line_count:{e}")

    # final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()