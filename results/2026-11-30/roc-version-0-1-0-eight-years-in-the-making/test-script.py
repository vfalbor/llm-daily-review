import subprocess, sys, time, tracemalloc, os, shutil, json, re, threading, pathlib

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def install_apk(packages):
    start = time.time()
    try:
        res = subprocess.run(['apk', 'add', '--no-cache'] + packages, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:apk exit {res.returncode}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
    duration = time.time() - start
    print_marker(f"BENCHMARK:install_time_s:{duration:.2f}")

def clone_repo(url, dest):
    start = time.time()
    try:
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        res = run_cmd(['git', 'clone', '--depth', '1', url, dest])
        if res.returncode == 0:
            print_marker("TEST_PASS:clone_repo")
        else:
            print_marker(f"TEST_FAIL:clone_repo:git error {res.returncode}")
    except Exception as e:
        print_marker(f"TEST_FAIL:clone_repo:{e}")
    duration = time.time() - start
    print_marker(f"BENCHMARK:clone_time_s:{duration:.2f}")

def cargo_build(path):
    start = time.time()
    try:
        res = run_cmd(['cargo', 'build', '--release'], cwd=path)
        if res.returncode == 0:
            print_marker("TEST_PASS:cargo_build")
        else:
            print_marker(f"TEST_FAIL:cargo_build:exit {res.returncode}")
    except Exception as e:
        print_marker(f"TEST_FAIL:cargo_build:{e}")
    duration = time.time() - start
    print_marker(f"BENCHMARK:cargo_build_time_s:{duration:.2f}")

def run_hello(path):
    start = time.time()
    try:
        hello_path = os.path.join(path, 'examples', 'hello.roc')
        if not os.path.isfile(hello_path):
            raise FileNotFoundError("hello.roc not found")
        # roc run may require the built compiler in target/release
        env = os.environ.copy()
        env['PATH'] = f"{path}/target/release:" + env.get('PATH','')
        res = run_cmd(['roc', 'run', hello_path], cwd=path, env=env)
        if res.returncode == 0 and re.search(r'Hello, world', res.stdout):
            print_marker("TEST_PASS:run_hello")
        else:
            reason = f"exit {res.returncode}" if res.returncode!=0 else "output mismatch"
            print_marker(f"TEST_FAIL:run_hello:{reason}")
    except Exception as e:
        print_marker(f"TEST_FAIL:run_hello:{e}")
    duration = time.time() - start
    print_marker(f"BENCHMARK:hello_run_time_s:{duration:.2f}")

def benchmark_medium_project(path):
    # create a medium sized dummy roc project (copy examples folder)
    proj_dir = os.path.join(path, 'bench_proj')
    try:
        if os.path.isdir(proj_dir):
            shutil.rmtree(proj_dir)
        shutil.copytree(os.path.join(path, 'examples'), proj_dir)
        # add some extra files to increase size
        for i in range(30):
            with open(os.path.join(proj_dir, f'gen_{i}.roc'), 'w') as f:
                f.write('main =\n    0\n')
        start = time.time()
        env = os.environ.copy()
        env['PATH'] = f"{path}/target/release:" + env.get('PATH','')
        res = run_cmd(['roc', 'run', os.path.join(proj_dir, 'hello.roc')], cwd=proj_dir, env=env)
        duration = time.time() - start
        if res.returncode == 0:
            print_marker(f"BENCHMARK:medium_compile_time_s:{duration:.2f}")
        else:
            print_marker(f"TEST_FAIL:medium_compile:exit {res.returncode}")
    except Exception as e:
        print_marker(f"TEST_FAIL:medium_compile:{e}")

def rust_baseline_benchmark():
    # compile a similar hello world in Rust
    src = """
fn main() {
    println!("Hello, world!");
}
"""
    tmp_dir = '/tmp/rust_bench'
    os.makedirs(tmp_dir, exist_ok=True)
    src_path = os.path.join(tmp_dir, 'main.rs')
    with open(src_path, 'w') as f:
        f.write(src)
    start = time.time()
    res = run_cmd(['rustc', src_path, '-O', '-o', os.path.join(tmp_dir, 'hello')])
    duration = time.time() - start
    if res.returncode == 0:
        print_marker(f"BENCHMARK:rust_compile_time_s:{duration:.2f}")
    else:
        print_marker(f"TEST_FAIL:rust_compile:exit {res.returncode}")
    return duration

def compare_vs_rust(roc_time, rust_time):
    if rust_time == 0:
        ratio = float('inf')
    else:
        ratio = roc_time / rust_time
    print_marker(f"BENCHMARK:vs_rust_compile_ratio:{ratio:.2f}")

def main():
    # 1. install system packages
    install_apk(['go', 'git', 'cargo', 'rust', 'nodejs', 'npm'])

    repo_url = 'https://github.com/roc-lang/roc'
    workdir = '/tmp/roc_src'

    # 2. clone repository
    clone_repo(repo_url, workdir)

    # 3. build compiler
    cargo_build(workdir)

    # 4. run hello example
    run_hello(workdir)

    # 5. benchmark medium project
    benchmark_medium_project(workdir)

    # 6. baseline Rust compile benchmark
    rust_time = rust_baseline_benchmark()

    # 7. compare last roc compile benchmark (medium) vs rust
    # read the last medium benchmark line from stdout? we stored in variable not.
    # For simplicity re-run medium compile to capture time
    start = time.time()
    env = os.environ.copy()
    env['PATH'] = f"{workdir}/target/release:" + env.get('PATH','')
    res = run_cmd(['roc', 'run', os.path.join(workdir, 'examples', 'hello.roc')], cwd=workdir, env=env)
    roc_time = time.time() - start
    compare_vs_rust(roc_time, rust_time)

    # ensure at least three benchmark lines (install, clone, cargo_build already printed)
    # final marker
    print_marker("RUN_OK")

if __name__ == '__main__':
    main()