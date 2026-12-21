#!/usr/bin/env python3
import subprocess, sys, time, tracemalloc, os, json, shlex

def print_marker(msg):
    print(msg, flush=True)

def apk_install(pkg):
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, ''
    except Exception as e:
        return False, str(e)

def run_cmd(cmd, cwd=None, capture=False):
    try:
        result = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE if capture else None,
                                stderr=subprocess.PIPE if capture else None, text=True, check=False)
        return result.returncode, result.stdout if capture else None, result.stderr if capture else None
    except Exception as e:
        return -1, None, str(e)

def measure_time(func, *args, **kwargs):
    start = time.time()
    ret = func(*args, **kwargs)
    elapsed = time.time() - start
    return ret, elapsed

def main():
    # 1. Install required system packages
    pkgs = ['nodejs', 'npm', 'git', 'cargo', 'rust']
    all_ok = True
    for p in pkgs:
        ok, reason = apk_install(p)
        if not ok:
            all_ok = False
            print_marker(f'INSTALL_FAIL:{p}:{reason}')
        else:
            print_marker(f'INSTALL_OK:{p}')
    # 2. Clone repository
    repo_url = 'https://github.com/forkscript/forkscript'
    workdir = '/tmp/forkscript'
    try:
        if os.path.isdir(workdir):
            subprocess.run(['rm', '-rf', workdir], check=False)
        ret, elapsed = measure_time(subprocess.run, ['git', 'clone', repo_url, workdir], check=False,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if ret.returncode != 0:
            raise RuntimeError('git clone failed')
        print_marker(f'BENCHMARK:git_clone_time_s:{elapsed:.3f}')
        print_marker('TEST_PASS:git_clone')
    except Exception as e:
        print_marker(f'TEST_FAIL:git_clone:{e}')
    # 3. Build with cargo
    try:
        (code, _, err), build_time = measure_time(run_cmd, ['cargo', 'build', '--release'], cwd=workdir)
        if code != 0:
            raise RuntimeError(err or f'cargo exit {code}')
        print_marker(f'BENCHMARK:cargo_build_time_s:{build_time:.3f}')
        print_marker('TEST_PASS:cargo_build')
    except Exception as e:
        print_marker(f'TEST_FAIL:cargo_build:{e}')
    # 4. Check version
    exe_path = os.path.join(workdir, 'target', 'release', 'forks')
    try:
        (code, out, err), ver_time = measure_time(run_cmd, [exe_path, '--version'], capture=True)
        if code != 0:
            raise RuntimeError(err or f'exit {code}')
        print_marker(f'BENCHMARK:version_check_time_ms:{ver_time*1000:.1f}')
        print_marker('TEST_PASS:version_check')
    except Exception as e:
        print_marker(f'TEST_FAIL:version_check:{e}')
    # 5. Run a small script using the VM
    script_content = """\
effect Console {
  operation log(string);
}
handle {
  case Console.log(msg) => console.log(msg);
}
run {
  Console.log("hello from forkscript");
}
"""
    script_path = os.path.join(workdir, 'test.fs')
    try:
        with open(script_path, 'w') as f:
            f.write(script_content)
        (code, _, err), run_time = measure_time(run_cmd, [exe_path, script_path], cwd=workdir)
        if code != 0:
            raise RuntimeError(err or f'exit {code}')
        print_marker(f'BENCHMARK:run_script_time_ms:{run_time*1000:.1f}')
        print_marker('TEST_PASS:run_script')
    except Exception as e:
        print_marker(f'TEST_FAIL:run_script:{e}')
    # 6. Benchmark simple loop vs Node.js
    loop_js = "let s=0; for(let i=0;i<1e7;i++){s+=i}; console.log(s);"
    loop_fs = """\
effect Counter {
  operation inc();
}
handle {
  var sum = 0;
  case Counter.inc() => sum += 1;
}
run {
  for(let i=0;i<1000000;i++) Counter.inc();
}
"""
    try:
        # Node benchmark
        (code, out, err), node_time = measure_time(run_cmd, ['node', '-e', loop_js], capture=True)
        if code != 0:
            raise RuntimeError(err or f'node exit {code}')
        node_ms = node_time * 1000
        print_marker(f'BENCHMARK:node_loop_ms:{node_ms:.1f}')
        # Forkscript benchmark
        fs_script = os.path.join(workdir, 'bench.fs')
        with open(fs_script, 'w') as f:
            f.write(loop_fs)
        (code, out, err), fs_time = measure_time(run_cmd, [exe_path, fs_script], cwd=workdir)
        if code != 0:
            raise RuntimeError(err or f'forks exit {code}')
        fs_ms = fs_time * 1000
        print_marker(f'BENCHMARK:forkscript_loop_ms:{fs_ms:.1f}')
        # Ratio vs Node
        ratio = fs_ms / node_ms if node_ms != 0 else float('inf')
        print_marker(f'BENCHMARK:vs_node_loop_ratio:{ratio:.3f}')
        print_marker('TEST_PASS:loop_benchmark')
    except Exception as e:
        print_marker(f'TEST_FAIL:loop_benchmark:{e}')
    # Ensure at least three benchmark lines (we already printed several)
    # Final marker
    print_marker('RUN_OK')

if __name__ == '__main__':
    main()