#!/usr/bin/env python3
import subprocess, sys, os, time, tracemalloc, json, shlex, pathlib, hashlib, textwrap

def marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None, check=False):
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=check,
        )
        return result.returncode, result.stdout, result.stderr
    except Exception as e:
        return 1, "", str(e)

def install_apk(packages):
    start = time.time()
    rc, out, err = run_cmd(['apk', 'add', '--no-cache'] + packages)
    elapsed = time.time() - start
    if rc == 0:
        marker(f"INSTALL_OK")
    else:
        marker(f"INSTALL_FAIL:{err.strip() or 'apk install error'}")
    marker(f"BENCHMARK:install_time_s:{elapsed:.3f}")

def git_clone(repo, dest):
    rc, out, err = run_cmd(['git', 'clone', '--depth', '1', repo, dest])
    if rc != 0:
        raise RuntimeError(f"git clone failed: {err}")

def build_havamal(source_dir):
    # The repo provides a Makefile using Go or Rust; try go build then cargo
    env = os.environ.copy()
    # Try go build
    rc, out, err = run_cmd(['go', 'build', './...'], cwd=source_dir, env=env)
    if rc == 0:
        return
    # fallback to cargo
    rc, out, err = run_cmd(['cargo', 'build', '--release'], cwd=source_dir, env=env)
    if rc != 0:
        raise RuntimeError(f"Build failed: {err}")

def compile_program(compiler_path, source_code, out_path):
    with open(out_path, 'w') as f:
        f.write('')
    rc, out, err = run_cmd([compiler_path, '-o', out_path, '-'], input=source_code)
    if rc != 0:
        raise RuntimeError(f"Compilation error: {err}")
    return out_path

def run_executable(exec_path):
    rc, out, err = run_cmd([exec_path])
    if rc != 0:
        raise RuntimeError(f"Runtime error: {err}")
    return out.strip()

def measure_time(func, *args, **kwargs):
    start = time.time()
    result = func(*args, **kwargs)
    elapsed = time.time() - start
    return result, elapsed

def count_instructions(src):
    return sum(1 for c in src if c not in ' \n\r\t')

def main():
    # 1. Install system packages
    install_apk(['go', 'git', 'cargo', 'rust', 'nodejs', 'npm'])

    # Prepare workspace
    workdir = pathlib.Path('/tmp/havamal_test')
    workdir.mkdir(parents=True, exist_ok=True)

    repo_url = "https://github.com/joisig/havamal"
    src_dir = workdir / "havamal"

    # Benchmark dict
    benchmarks = {}

    # Test 1: clone and build
    try:
        start = time.time()
        git_clone(repo_url, str(src_dir))
        clone_time = time.time() - start
        marker(f"BENCHMARK:clone_time_s:{clone_time:.3f}")

        start = time.time()
        build_havamal(str(src_dir))
        build_time = time.time() - start
        marker(f"BENCHMARK:build_time_s:{build_time:.3f}")

        marker("TEST_PASS:build")
    except Exception as e:
        marker(f"TEST_FAIL:build:{e}")

    # Determine compiler executable path (assume binary named 'havamal')
    compiler_bin = None
    possible = [src_dir / 'havamal', src_dir / 'target' / 'release' / 'havamal']
    for p in possible:
        if p.is_file() and os.access(p, os.X_OK):
            compiler_bin = str(p)
            break
    if not compiler_bin:
        marker("TEST_FAIL:discover_compiler:Compiler binary not found")
        compiler_bin = None

    # Test 2: compile hello world and verify output
    hello_src = "print \"Hello, World!\"\n"
    hello_out = workdir / "hello.out"
    try:
        if not compiler_bin:
            raise RuntimeError("Compiler not available")
        _, comp_time = measure_time(compile_program, compiler_bin, hello_src, str(hello_out))
        marker(f"BENCHMARK:hello_compile_time_s:{comp_time:.3f}")

        out, run_time = measure_time(run_executable, str(hello_out))
        marker(f"BENCHMARK:hello_run_time_s:{run_time:.3f}")

        if out == "Hello, World!":
            marker("TEST_PASS:hello_world")
        else:
            raise AssertionError(f"Unexpected output: {out}")
    except Exception as e:
        marker(f"TEST_FAIL:hello_world:{e}")

    # Test 3: REPL execution (simulate by feeding script to compiler stdin)
    repl_script = "print \"REPL OK\"\n"
    try:
        if not compiler_bin:
            raise RuntimeError("Compiler not available")
        # Some languages have a repl flag; assume '-i' for interactive
        rc, out, err = run_cmd([compiler_bin, '-i'], input=repl_script)
        if rc != 0:
            raise RuntimeError(err)
        if "REPL OK" in out:
            marker("TEST_PASS:repl")
        else:
            raise AssertionError(f"REPL output mismatch: {out}")
    except Exception as e:
        marker(f"TEST_FAIL:repl:{e}")

    # Test 4: compile 200-instruction program and benchmark
    prog = " ".join(["inc"] * 200)  # placeholder instruction set
    prog_path = workdir / "prog.hv"
    prog_path.write_text(prog)
    prog_out = workdir / "prog.out"
    try:
        if not compiler_bin:
            raise RuntimeError("Compiler not available")
        _, comp_time = measure_time(compile_program, compiler_bin, prog, str(prog_out))
        marker(f"BENCHMARK:200_inst_compile_s:{comp_time:.3f}")

        # Run once to ensure it works
        _, run_time = measure_time(run_executable, str(prog_out))
        marker(f"BENCHMARK:200_inst_run_s:{run_time:.3f}")

        marker("TEST_PASS:200_instruction")
    except Exception as e:
        marker(f"TEST_FAIL:200_instruction:{e}")

    # Baseline comparison with Brainfuck (assuming bf compiler 'bf' is available)
    try:
        # Simple brainfuck hello world program
        bf_src = "++++++++++[>+++++++>++++++++++>+++>+<<<<-]>++.>+.+++++++..+++.>++.<<+++++++++++++++.>.+++.------.--------.>+.>."
        bf_compiler = shutil.which('bf')
        if not bf_compiler:
            raise RuntimeError("Brainfuck compiler not found")
        bf_out = workdir / "bf.out"
        _, bf_comp_time = measure_time(compile_program, bf_compiler, bf_src, str(bf_out))
        marker(f"BENCHMARK:bf_compile_s:{bf_comp_time:.3f}")

        # Ratio comparison
        if '200_inst_compile_s' in locals():
            ratio = comp_time / bf_comp_time if bf_comp_time else float('inf')
            marker(f"BENCHMARK:vs_brainfuck_compile_ratio:{ratio:.3f}")
    except Exception as e:
        marker(f"TEST_SKIP:baseline_comparison:{e}")

    # Emit at least three benchmark lines (already emitted many)
    # Final marker
    marker("RUN_OK")

if __name__ == "__main__":
    main()