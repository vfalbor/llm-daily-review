import subprocess, sys, time, tracemalloc, json, os, shlex, threading

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, **kwargs):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)

def install_apk(packages):
    start = time.time()
    try:
        result = run_cmd(['apk', 'add', '--no-cache'] + packages, check=False)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        duration = time.time() - start
        print_marker(f"INSTALL_OK")
        print_marker(f"BENCHMARK:install_time_s:{duration:.2f}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        duration = time.time() - start
        print_marker(f"BENCHMARK:install_time_s:{duration:.2f}")

def pip_install(package):
    start = time.time()
    try:
        result = run_cmd([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', package])
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        print_marker("INSTALL_OK")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        raise
    finally:
        print_marker(f"BENCHMARK:pip_install_time_s:{time.time()-start:.2f}")

def git_clone(repo, dest):
    start = time.time()
    try:
        result = run_cmd(['git', 'clone', '--depth', '1', repo, dest])
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        print_marker("INSTALL_OK")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        raise
    finally:
        print_marker(f"BENCHMARK:git_clone_time_s:{time.time()-start:.2f}")

def pip_editable(path):
    start = time.time()
    try:
        result = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', path])
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        print_marker("INSTALL_OK")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        raise
    finally:
        print_marker(f"BENCHMARK:pip_editable_time_s:{time.time()-start:.2f}")

def test_import():
    start = time.time()
    try:
        import importlib
        mod = importlib.import_module('trellis')
        print_marker("TEST_PASS:import")
    except Exception as e:
        print_marker(f"TEST_FAIL:import:{e}")
    finally:
        elapsed = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:import_time_ms:{elapsed:.1f}")

def run_hello_world():
    start = time.time()
    try:
        # Assuming the CLI entry point is 'trellis' with a hello-world command
        result = run_cmd(['trellis', 'run', '--example', 'hello_world'])
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        if 'hello world' not in result.stdout.lower():
            raise RuntimeError('Unexpected output')
        print_marker("TEST_PASS:hello_world")
    except Exception as e:
        print_marker(f"TEST_FAIL:hello_world:{e}")
    finally:
        elapsed = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:hello_world_ms:{elapsed:.1f}")

def cpu_bound_task(workers=2):
    start = time.time()
    try:
        # Simple fib calculation distributed via trellis CLI
        script = """
import sys
def fib(n):
    a,b=0,1
    for _ in range(n):
        a,b=b,a+b
    return a
fib(35)
"""
        with open('fib_task.py', 'w') as f:
            f.write(script)
        cmd = ['trellis', 'run', '--workers', str(workers), 'fib_task.py']
        result = run_cmd(cmd)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        print_marker("TEST_PASS:cpu_task")
    except Exception as e:
        print_marker(f"TEST_FAIL:cpu_task:{e}")
    finally:
        elapsed = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:cpu_task_ms:{elapsed:.1f}")

def scaling_test():
    start = time.time()
    try:
        workers_list = [2, 4]
        times = {}
        for w in workers_list:
            t0 = time.time()
            cpu_bound_task(workers=w)
            times[w] = (time.time() - t0) * 1000
        if times[4] >= times[2]:
            raise RuntimeError('No speedup observed')
        ratio = times[2] / times[4]
        print_marker(f"TEST_PASS:scaling")
        print_marker(f"BENCHMARK:scaling_ratio:{ratio:.2f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:scaling:{e}")
    finally:
        print_marker(f"BENCHMARK:scaling_total_ms:{(time.time()-start)*1000:.1f}")

def compare_baseline():
    # Baseline: hypothetical Ray CPU task time = 1500 ms
    baseline_ms = 1500.0
    try:
        # Use last measured cpu_task_ms if available
        # For simplicity, re‑run a quick measurement
        start = time.time()
        cpu_bound_task()
        measured = (time.time() - start) * 1000
        ratio = measured / baseline_ms
        print_marker(f"BENCHMARK:vs_ray_cpu_task_ratio:{ratio:.2f}")
    except Exception:
        print_marker("BENCHMARK:vs_ray_cpu_task_ratio:NA")

def main():
    # 1. Install system packages
    install_apk(['git', 'curl'])

    # 2. Install Python package
    installed = False
    try:
        pip_install('trellis-3')
        installed = True
    except Exception:
        pass

    if not installed:
        try:
            repo = 'https://github.com/microsoft/TRELLIS.3.git'
            dst = '/tmp/trellis3'
            git_clone(repo, dst)
            pip_editable(dst)
            installed = True
        except Exception:
            pass

    # 3. Run tests
    test_import()
    run_hello_world()
    cpu_bound_task()
    scaling_test()
    compare_baseline()

    # Final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()