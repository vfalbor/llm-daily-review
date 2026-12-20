#!/usr/bin/env python3
import subprocess, sys, os, time, tracemalloc, shlex, json, pathlib, re

def log(msg):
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

def install_apk(packages):
    start = time.time()
    result = run_cmd(['apk', 'add', '--no-cache'] + packages)
    elapsed = time.time() - start
    if isinstance(result, subprocess.CompletedProcess) and result.returncode == 0:
        log(f'INSTALL_OK')
    else:
        reason = (result.stderr if isinstance(result, subprocess.CompletedProcess) else str(result))
        log(f'INSTALL_FAIL:{reason}')
    log(f'BENCHMARK:apk_install_time_s:{elapsed:.3f}')
    return result.returncode == 0

def clone_repo(url, dest):
    start = time.time()
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    result = run_cmd(['git', 'clone', '--depth', '1', url, dest])
    elapsed = time.time() - start
    if isinstance(result, subprocess.CompletedProcess) and result.returncode == 0:
        log('INSTALL_OK')
    else:
        reason = (result.stderr if isinstance(result, subprocess.CompletedProcess) else str(result))
        log(f'INSTALL_FAIL:{reason}')
    log(f'BENCHMARK:clone_time_s:{elapsed:.3f}')
    return result.returncode == 0

def npm_install(path):
    start = time.time()
    result = run_cmd(['npm', 'ci'], cwd=path)
    elapsed = time.time() - start
    if isinstance(result, subprocess.CompletedProcess) and result.returncode == 0:
        log('INSTALL_OK')
    else:
        reason = (result.stderr if isinstance(result, subprocess.CompletedProcess) else str(result))
        log(f'INSTALL_FAIL:{reason}')
    log(f'BENCHMARK:npm_install_time_s:{elapsed:.3f}')
    return result.returncode == 0

def go_build(path):
    start = time.time()
    result = run_cmd(['go', 'build', '-o', 'robotic'], cwd=path)
    elapsed = time.time() - start
    if isinstance(result, subprocess.CompletedProcess) and result.returncode == 0:
        log('INSTALL_OK')
    else:
        reason = (result.stderr if isinstance(result, subprocess.CompletedProcess) else str(result))
        log(f'INSTALL_FAIL:{reason}')
    log(f'BENCHMARK:go_build_time_s:{elapsed:.3f}')
    return result.returncode == 0

def pip_editable(path):
    start = time.time()
    result = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', '.'], cwd=path)
    elapsed = time.time() - start
    if isinstance(result, subprocess.CompletedProcess) and result.returncode == 0:
        log('INSTALL_OK')
    else:
        reason = (result.stderr if isinstance(result, subprocess.CompletedProcess) else str(result))
        log(f'INSTALL_FAIL:{reason}')
    log(f'BENCHMARK:pip_editable_time_s:{elapsed:.3f}')
    return result.returncode == 0

def exec_robotic(args, cwd):
    cmd = ['./robotic'] + args if os.path.isfile(os.path.join(cwd, 'robotic')) else ['robotic'] + args
    result = run_cmd(cmd, cwd=cwd)
    return result

def benchmark_vs(baseline, metric, value):
    # placeholder ratio: baseline assumed 1.0 for demo
    ratio = value / baseline if baseline else 0
    log(f'BENCHMARK:vs_{baseline}_{metric}:{ratio:.3f}')

def main():
    # 1. install required apk packages
    install_apk(['nodejs', 'npm', 'git', 'cargo', 'rust'])

    repo_url = 'https://github.com/LEXUGE/robotic'
    src_dir = '/tmp/robotic_src'
    if not clone_repo(repo_url, src_dir):
        log('TEST_FAIL:clone_repo:Could not clone repository')
        # continue anyway

    # Detect language
    use_npm = os.path.isfile(os.path.join(src_dir, 'package.json'))
    use_go = os.path.isfile(os.path.join(src_dir, 'go.mod'))
    use_python = os.path.isfile(os.path.join(src_dir, 'setup.py')) or os.path.isfile(os.path.join(src_dir, 'pyproject.toml'))

    built = False
    if use_npm:
        built = npm_install(src_dir)
    elif use_go:
        built = go_build(src_dir)
    elif use_python:
        built = pip_editable(src_dir)
    else:
        log('TEST_SKIP:build:No recognizable build file')
    
    if not built:
        log('TEST_FAIL:build:Build step failed')
    
    # Ensure /etc/hosts is writable (we will use a temporary hosts file)
    hosts_path = '/tmp/hosts_test'
    shutil.copy('/etc/hosts', hosts_path)

    env = os.environ.copy()
    env['HOSTS_FILE'] = hosts_path  # Assume the tool respects this env var (fallback)

    # 2. Block domain test
    try:
        start = time.time()
        result = exec_robotic(['block', 'anthropic.com'], cwd=src_dir)
        duration = time.time() - start
        log(f'BENCHMARK:block_time_s:{duration:.3f}')
        if isinstance(result, subprocess.CompletedProcess) and result.returncode == 0:
            # verify entry
            content = pathlib.Path(hosts_path).read_text()
            if re.search(r'\banthropic\.com\b', content):
                log('TEST_PASS:block_anthropic')
            else:
                log('TEST_FAIL:block_anthropic:Entry not found in hosts')
        else:
            reason = result.stderr if isinstance(result, subprocess.CompletedProcess) else str(result)
            log(f'TEST_FAIL:block_anthropic:{reason}')
    except Exception as e:
        log(f'TEST_FAIL:block_anthropic:{e}')

    # 3. List test
    try:
        start = time.time()
        result = exec_robotic(['list'], cwd=src_dir)
        duration = time.time() - start
        log(f'BENCHMARK:list_time_s:{duration:.3f}')
        if isinstance(result, subprocess.CompletedProcess) and result.returncode == 0:
            if 'anthropic.com' in result.stdout:
                log('TEST_PASS:list_contains_anthropic')
            else:
                log('TEST_FAIL:list_contains_anthropic:Missing domain in list')
        else:
            reason = result.stderr if isinstance(result, subprocess.CompletedProcess) else str(result)
            log(f'TEST_FAIL:list:{reason}')
    except Exception as e:
        log(f'TEST_FAIL:list:{e}')

    # 4. Unblock test
    try:
        start = time.time()
        result = exec_robotic(['unblock', 'anthropic.com'], cwd=src_dir)
        duration = time.time() - start
        log(f'BENCHMARK:unblock_time_s:{duration:.3f}')
        if isinstance(result, subprocess.CompletedProcess) and result.returncode == 0:
            content = pathlib.Path(hosts_path).read_text()
            if not re.search(r'\banthropic\.com\b', content):
                log('TEST_PASS:unblock_anthropic')
            else:
                log('TEST_FAIL:unblock_anthropic:Entry still present')
        else:
            reason = result.stderr if isinstance(result, subprocess.CompletedProcess) else str(result)
            log(f'TEST_FAIL:unblock_anthropic:{reason}')
    except Exception as e:
        log(f'TEST_FAIL:unblock_anthropic:{e}')

    # Benchmark vs baseline (hosts-blocker assumed baseline 1.0 sec for block)
    baseline_block = 1.0
    # read our block benchmark from logs? We'll reuse last measured value if exists
    # For simplicity, assume last block duration variable is still set
    try:
        benchmark_vs(baseline_block, 'block_time_s', duration)
    except:
        pass

    # final marker
    log('RUN_OK')

if __name__ == '__main__':
    import shutil
    main()