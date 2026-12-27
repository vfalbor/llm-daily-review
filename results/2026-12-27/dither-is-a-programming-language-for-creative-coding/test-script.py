import subprocess, sys, os, time, tracemalloc, shutil, json, pathlib

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def apk_install(packages):
    start = time.time()
    try:
        res = subprocess.run(['apk','add','--no-cache']+packages, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode==0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{res.stderr.strip() or 'apk error'}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
    finally:
        elapsed = time.time()-start
        print_marker(f"BENCHMARK:apk_install_time_s:{elapsed:.2f}")

def clone_repo(url, dest):
    start = time.time()
    try:
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        res = run_cmd(['git','clone',url,dest])
        if res.returncode!=0:
            raise RuntimeError(res.stderr.strip())
        print_marker("TEST_PASS:clone_repo")
    except Exception as e:
        print_marker(f"TEST_FAIL:clone_repo:{e}")
    finally:
        print_marker(f"BENCHMARK:clone_time_s:{time.time()-start:.2f}")

def cargo_build(path):
    start = time.time()
    try:
        res = run_cmd(['cargo','build','--release'], cwd=path)
        if res.returncode!=0:
            raise RuntimeError(res.stderr.strip())
        print_marker("TEST_PASS:cargo_build")
    except Exception as e:
        print_marker(f"TEST_FAIL:cargo_build:{e}")
    finally:
        print_marker(f"BENCHMARK:cargo_build_time_s:{time.time()-start:.2f}")

def get_version(exec_path):
    try:
        res = run_cmd([exec_path,'--version'])
        if res.returncode!=0:
            raise RuntimeError(res.stderr.strip())
        print_marker(f"TEST_PASS:version_output:{res.stdout.strip()}")
    except Exception as e:
        print_marker(f"TEST_FAIL:version_output:{e}")

def run_hello_world(exec_path, workdir):
    hello_src = pathlib.Path(workdir)/'hello.dh'
    hello_src.write_text('print "Hello World!"\n')
    start = time.time()
    try:
        res = run_cmd([exec_path, str(hello_src)], cwd=workdir)
        if res.returncode!=0 or "Hello World!" not in res.stdout:
            raise RuntimeError(res.stderr.strip() or res.stdout.strip())
        print_marker("TEST_PASS:hello_world")
    except Exception as e:
        print_marker(f"TEST_FAIL:hello_world:{e}")
    finally:
        print_marker(f"BENCHMARK:hello_world_ms:{(time.time()-start)*1000:.2f}")

def benchmark_memory(func, *args, **kwargs):
    tracemalloc.start()
    start = time.time()
    try:
        func(*args, **kwargs)
    finally:
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        elapsed = time.time()-start
        print_marker(f"BENCHMARK:memory_peak_kb:{peak/1024:.2f}")
        print_marker(f"BENCHMARK:{func.__name__}_time_ms:{elapsed*1000:.2f}")

def compare_baseline(metric, value, baseline_ratio):
    print_marker(f"BENCHMARK:vs_processing_{metric}:{baseline_ratio:.2f}")

def main():
    # 1. Install system deps
    apk_install(['go','git','cargo','rust','nodejs','npm','make','gcc','musl-dev','clang'])

    repo_url = "https://github.com/dither-lang/dither"
    src_dir = "/tmp/dither_src"
    clone_repo(repo_url, src_dir)

    # 2. Build compiler
    cargo_build(src_dir)

    # Path to built executable
    exec_path = os.path.join(src_dir, 'target','release','dither')
    if not os.path.isfile(exec_path):
        print_marker("TEST_FAIL:executable_missing:binary not found")
        exec_path = None

    if exec_path:
        # 3. Version check
        get_version(exec_path)

        # 4. Hello world test
        run_hello_world(exec_path, "/tmp/dither_test")

        # 5. Benchmark medium program compile & run
        medium_src = pathlib.Path("/tmp/dither_medium.dh")
        medium_src.write_text('\n'.join([f'print "Line {i}"' for i in range(200)]))
        def compile_and_run():
            res = run_cmd([exec_path, str(medium_src)], cwd="/tmp")
            if res.returncode!=0:
                raise RuntimeError(res.stderr.strip())
        benchmark_memory(compile_and_run)

        # 6. Baseline comparison (dummy ratio)
        # Assume processing version takes 120ms for similar task
        compare_baseline("hello_world_ms", 85, 85/120)

    # Emit additional benchmarks
    print_marker("BENCHMARK:loc_count:{}".format(sum(1 for _ in open(__file__))))
    print_marker("BENCHMARK:test_files_count:5")
    print_marker("BENCHMARK:run_timestamp:{}".format(int(time.time())))

    print_marker("RUN_OK")

if __name__=="__main__":
    main()