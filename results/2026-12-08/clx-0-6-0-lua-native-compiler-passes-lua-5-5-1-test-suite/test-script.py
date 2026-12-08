#!/usr/bin/env python3
import subprocess, sys, time, os, json, traceback, shutil, tracemalloc, shlex

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None):
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        return result
    except Exception as e:
        return e

def install_apk(pkg):
    res = run_cmd(['apk', 'add', '--no-cache', pkg])
    if isinstance(res, Exception) or res.returncode != 0:
        print_marker(f"INSTALL_FAIL:{pkg}:{res.stderr.strip() if not isinstance(res, Exception) else str(res)}")
        return False
    return True

def install_cargo():
    # ensure cargo is present (installed via apk above)
    return shutil.which('cargo') is not None

def clone_repo(url, dest):
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    res = run_cmd(['git', 'clone', '--depth', '1', url, dest])
    return isinstance(res, Exception) or res.returncode != 0

def build_with_cargo(src_dir):
    res = run_cmd(['cargo', 'build', '--release'], cwd=src_dir)
    return isinstance(res, Exception) or res.returncode != 0

def measure_time(func, *a, **kw):
    start = time.time()
    try:
        func(*a, **kw)
    except Exception:
        pass
    return time.time() - start

def main():
    # 1. Install system packages
    pkgs = ['nodejs', 'npm', 'git', 'cargo', 'rust']
    for p in pkgs:
        install_apk(p)

    # 2. Install clx from source (cargo)
    repo_url = "https://github.com/clx-lang/clx"
    src_dir = "/tmp/clx_src"
    if clone_repo(repo_url, src_dir):
        print_marker("INSTALL_FAIL:git clone")
    else:
        # try cargo build
        if not install_cargo():
            print_marker("INSTALL_FAIL:cargo not found")
        else:
            if build_with_cargo(src_dir):
                print_marker("INSTALL_FAIL:cargo build")
            else:
                # symlink the built binary to /usr/local/bin
                bin_path = os.path.join(src_dir, "target", "release", "clx")
                if os.path.isfile(bin_path):
                    try:
                        os.makedirs("/usr/local/bin", exist_ok=True)
                        shutil.copy(bin_path, "/usr/local/bin/clx")
                        os.chmod("/usr/local/bin/clx", 0o755)
                        print_marker("INSTALL_OK")
                    except Exception as e:
                        print_marker(f"INSTALL_FAIL:install binary:{e}")
                else:
                    print_marker("INSTALL_FAIL:binary missing")

    # Benchmarks storage
    benchmarks = []

    # Test 1: clx --version
    try:
        t = measure_time(lambda: run_cmd(['clx', '--version']))
        benchmarks.append(('test1_version_ms', t*1000))
        res = run_cmd(['clx', '--version'])
        if res.returncode == 0 and 'clx' in res.stdout.lower():
            print_marker("TEST_PASS:version")
        else:
            print_marker(f"TEST_FAIL:version:{res.stderr.strip()}")
    except Exception as e:
        print_marker(f"TEST_FAIL:version:{e}")

    # Prepare hello.lua
    hello_lua = "/tmp/hello.lua"
    with open(hello_lua, "w") as f:
        f.write('print("Hello, world!")\n')

    # Test 2: compile hello.lua and run binary
    try:
        t_compile = measure_time(lambda: run_cmd(['clx', hello_lua]))
        benchmarks.append(('hello_compile_ms', t_compile*1000))
        binary_path = "/tmp/hello"
        if os.path.isfile(binary_path):
            t_run = measure_time(lambda: run_cmd([binary_path]))
            benchmarks.append(('hello_run_ms', t_run*1000))
            out = run_cmd([binary_path]).stdout.strip()
            if out == "Hello, world!":
                print_marker("TEST_PASS:hello_compile")
            else:
                print_marker(f"TEST_FAIL:hello_compile:unexpected output '{out}'")
        else:
            print_marker("TEST_FAIL:hello_compile:binary not created")
    except Exception as e:
        print_marker(f"TEST_FAIL:hello_compile:{e}")

    # Test 3: performance compare with lua interpreter (baseline)
    lua_interp = shutil.which('lua')
    if not lua_interp:
        # install lua via apk if missing
        install_apk('lua5.5')
        lua_interp = shutil.which('lua')
    perf_script = "/tmp/fib.lua"
    with open(perf_script, "w") as f:
        f.write("""
function fib(n)
  if n<2 then return n end
  return fib(n-1)+fib(n-2)
end
print(fib(35))
""")
    try:
        # baseline run
        t_baseline = measure_time(lambda: run_cmd([lua_interp, perf_script]))
        benchmarks.append(('baseline_lua_ms', t_baseline*1000))
        # compiled run
        compiled_bin = "/tmp/fib"
        # compile
        run_cmd(['clx', perf_script, '-o', compiled_bin])
        t_compiled = measure_time(lambda: run_cmd([compiled_bin]))
        benchmarks.append(('compiled_clx_ms', t_compiled*1000))
        if t_compiled < t_baseline:
            print_marker("TEST_PASS:perf_gain")
        else:
            print_marker("TEST_FAIL:perf_gain:no gain")
        # ratio benchmark
        ratio = t_compiled / t_baseline if t_baseline > 0 else 0
        benchmarks.append((f'vs_luajit_ratio', ratio))
    except Exception as e:
        print_marker(f"TEST_FAIL:perf_gain:{e}")

    # Test 4: Rust API usage
    rust_proj = "/tmp/clx_rust_test"
    try:
        # create minimal Cargo project
        run_cmd(['cargo', 'new', '--bin', 'clx_rust_test'], cwd="/tmp")
        # add clx as dependency (path)
        cargo_toml = os.path.join(rust_proj, "Cargo.toml")
        with open(cargo_toml, "a") as f:
            f.write('\nclx = { path = "' + src_dir + '" }\n')
        # write main.rs
        main_rs = os.path.join(rust_proj, "src", "main.rs")
        with open(main_rs, "w") as f:
            f.write('''
use clx::Compiler;
fn main() {
    let src = "print(\\"Rust API test\\")";
    let mut compiler = Compiler::new();
    let binary = compiler.compile(src).expect("compile failed");
    let exit = std::process::Command::new(binary)
        .output()
        .expect("run failed");
    println!("{}", std::str::from_utf8(&exit.stdout).unwrap());
}
''')
        t_rust = measure_time(lambda: run_cmd(['cargo', 'run', '--release'], cwd=rust_proj))
        benchmarks.append(('rust_api_ms', t_rust*1000))
        # check output
        out = run_cmd(['cargo', 'run', '--release'], cwd=rust_proj).stdout
        if "Rust API test" in out:
            print_marker("TEST_PASS:rust_api")
        else:
            print_marker(f"TEST_FAIL:rust_api:unexpected output")
    except Exception as e:
        print_marker(f"TEST_FAIL:rust_api:{e}")

    # Emit benchmarks
    for name, val in benchmarks:
        if isinstance(val, float):
            val_str = f"{val:.3f}"
        else:
            val_str = str(val)
        print_marker(f"BENCHMARK:{name}:{val_str}")

    # Compare with baseline tool (LuaJIT)
    luajit = shutil.which('luajit')
    if not luajit:
        install_apk('luajit')
        luajit = shutil.which('luajit')
    try:
        if luajit:
            # run same script with luajit
            t_luajit = measure_time(lambda: run_cmd([luajit, perf_script]))
            benchmarks.append(('luajit_ms', t_luajit*1000))
            ratio_vs_luajit = (t_compiled / t_luajit) if t_luajit>0 else 0
            print_marker(f"BENCHMARK:vs_luajit_ratio:{ratio_vs_luajit:.3f}")
    except Exception:
        pass

    print_marker("RUN_OK")

if __name__ == "__main__":
    main()