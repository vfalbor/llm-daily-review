import subprocess, sys, os, time, tracemalloc, shutil, json, pathlib, shlex, textwrap

REPO_URL = "https://github.com/anthropics/rattle"
REPO_DIR = "/tmp/rattle"
HELLO_SRC = "/tmp/hello.rtl"
RUST_HELLO_SRC = "/tmp/hello.rs"
BASELINE_TOOL = "rustc"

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

def apk_install(pkg):
    res = run_cmd(["apk", "add", "--no-cache", pkg])
    if res and res.returncode == 0:
        print("INSTALL_OK")
        return True
    else:
        reason = res.stderr.strip() if res else str(e)
        print(f"INSTALL_FAIL:{reason}")
        return False

def install_system_packages():
    pkgs = ["go", "git", "cargo", "rust", "nodejs", "npm"]
    for p in pkgs:
        apk_install(p)

def clone_repo():
    if os.path.isdir(REPO_DIR):
        shutil.rmtree(REPO_DIR)
    res = run_cmd(["git", "clone", REPO_URL, REPO_DIR])
    if res and res.returncode == 0:
        print("INSTALL_OK")
        return True
    else:
        reason = (res.stderr if res else "git clone failed")
        print(f"INSTALL_FAIL:{reason}")
        return False

def build_rattle():
    # Assume the repo has a Makefile or cargo based build
    # Try `cargo build --release` inside repo
    start = time.time()
    res = run_cmd(["cargo", "build", "--release"], cwd=REPO_DIR)
    elapsed = time.time() - start
    if res and res.returncode == 0:
        print("INSTALL_OK")
        print(f"BENCHMARK:install_time_s:{elapsed:.3f}")
        return True
    else:
        reason = (res.stderr if res else "build failed")
        print(f"INSTALL_FAIL:{reason}")
        print(f"BENCHMARK:install_time_s:{elapsed:.3f}")
        return False

def write_hello_program():
    code = textwrap.dedent("""\
        fn main() {
            println!("Hello, world!");
        }
    """)
    with open(HELLO_SRC, "w") as f:
        f.write(code)

def write_rust_hello():
    code = textwrap.dedent("""\
        fn main() {
            println!("Hello, world!");
        }
    """)
    with open(RUST_HELLO_SRC, "w") as f:
        f.write(code)

def compile_hello():
    compiler = os.path.join(REPO_DIR, "target", "release", "rattle")
    if not os.path.isfile(compiler):
        print("TEST_FAIL:compile_hello:compiler not found")
        return False
    start = time.time()
    res = run_cmd([compiler, "build", HELLO_SRC, "-o", "/tmp/hello_bin"], cwd=REPO_DIR)
    elapsed = time.time() - start
    if res and res.returncode == 0 and os.path.isfile("/tmp/hello_bin"):
        print(f"BENCHMARK:compile_time_ms:{elapsed*1000:.2f}")
        print("TEST_PASS:compile_hello")
        return True
    else:
        reason = (res.stderr if res else "compile failed")
        print(f"TEST_FAIL:compile_hello:{reason}")
        print(f"BENCHMARK:compile_time_ms:{elapsed*1000:.2f}")
        return False

def run_hello():
    exe = "/tmp/hello_bin"
    if not os.path.isfile(exe):
        print("TEST_FAIL:run_hello:executable missing")
        return False
    start = time.time()
    res = run_cmd([exe], capture=True)
    elapsed = time.time() - start
    if res and res.returncode == 0 and "Hello, world!" in res.stdout:
        print(f"BENCHMARK:run_time_ms:{elapsed*1000:.2f}")
        print("TEST_PASS:run_hello")
        return True
    else:
        reason = (res.stderr if res else "runtime error")
        print(f"TEST_FAIL:run_hello:{reason}")
        print(f"BENCHMARK:run_time_ms:{elapsed*1000:.2f}")
        return False

def repl_test():
    compiler = os.path.join(REPO_DIR, "target", "release", "rattle")
    if not os.path.isfile(compiler):
        print("TEST_SKIP:repl_test:compiler missing")
        return False
    # Launch REPL with -e to evaluate expression if supported; else simulate via stdin
    cmd = [compiler, "repl"]
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        proc.stdin.write("2 + 3\n")
        proc.stdin.flush()
        time.sleep(0.5)
        proc.stdin.write("exit\n")
        proc.stdin.flush()
        out, err = proc.communicate(timeout=5)
        if "5" in out:
            print("TEST_PASS:repl_test")
            return True
        else:
            print(f"TEST_FAIL:repl_test:unexpected output {out.strip()}")
            return False
    except Exception as e:
        print(f"TEST_FAIL:repl_test:{e}")
        return False

def benchmark_vs_rust():
    # compile Rust hello
    start = time.time()
    res = run_cmd([BASELINE_TOOL, RUST_HELLO_SRC, "-O", "-o", "/tmp/rust_hello"], capture=True)
    rust_elapsed = time.time() - start
    if not (res and res.returncode == 0):
        print("TEST_SKIP:benchmark_vs_rust:rust compile failed")
        return
    # compile Rattle hello (already compiled)
    # Use previously measured compile_time_ms if available, else recompile
    # Here we simply recompile to get fresh timing
    start = time.time()
    compile_hello()
    rattle_elapsed = time.time() - start
    ratio = rattle_elapsed / rust_elapsed if rust_elapsed > 0 else float('inf')
    print(f"BENCHMARK:vs_rust_compile_ratio:{ratio:.3f}")

def vec_test():
    # Write a small program using Vec
    program = textwrap.dedent("""\
        fn main() {
            let mut v = Vec::new();
            v.push(1);
            v.push(2);
            v.push(3);
            println!("{:?}", v);
        }
    """)
    path = "/tmp/vec.rtl"
    with open(path, "w") as f:
        f.write(program)
    compiler = os.path.join(REPO_DIR, "target", "release", "rattle")
    exe = "/tmp/vec_bin"
    res = run_cmd([compiler, "build", path, "-o", exe], cwd=REPO_DIR)
    if res and res.returncode == 0 and os.path.isfile(exe):
        out = run_cmd([exe], capture=True)
        if out and out.returncode == 0 and "[1, 2, 3]" in out.stdout:
            print("TEST_PASS:vec_test")
            return True
    print("TEST_FAIL:vec_test:Vec functionality broken")
    return False

def main():
    try:
        install_system_packages()
        if not clone_repo():
            raise RuntimeError("Clone failed")
        if not build_rattle():
            raise RuntimeError("Build failed")
        write_hello_program()
        write_rust_hello()
        compile_hello()
        run_hello()
        repl_test()
        vec_test()
        benchmark_vs_rust()
        # Additional generic benchmarks
        tracemalloc.start()
        start = time.time()
        for _ in range(100000):
            a = [i for i in range(10)]
        duration = time.time() - start
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(f"BENCHMARK:memory_alloc_mb:{peak/1024/1024:.3f}")
        print(f"BENCHMARK:loop_time_ms:{duration*1000:.2f}")
    except Exception as e:
        print(f"TEST_FAIL:main:{e}")
    finally:
        print("RUN_OK")

if __name__ == "__main__":
    main()