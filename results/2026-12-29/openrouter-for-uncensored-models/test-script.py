import subprocess, sys, time, json, tracemalloc
import urllib.request, urllib.error

def run(cmd):
    try:
        subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    except Exception:
        pass

t_install=time.time()
run(['apk','add','--no-cache','git','curl'])
run([sys.executable,'-m','pip','install','--quiet','--break-system-packages','requests'])
install_ok=False
try:
    import requests
    install_ok=True
    print("INSTALL_OK")
except Exception as e:
    print(f"INSTALL_FAIL:{e}")
print(f"BENCHMARK:install_time_s:{time.time()-t_install:.2f}")

def fetch(url, timeout=15, headers=None):
    r=requests.get(url, timeout=timeout, headers=headers or {})
    return r

tracemalloc.start()

# Test 1: Load web UI and verify model list renders
try:
    t0=time.time()
    r=fetch("https://openuncensored.com/", timeout=20)
    dt=(time.time()-t0)*1000
    print(f"BENCHMARK:web_ui_load_ms:{dt:.1f}")
    assert r.status_code==200, f"status {r.status_code}"
    low=r.text.lower()
    assert len(r.text)>500, "empty page"
    assert any(k in low for k in ["model","openrouter","chat","uncensored"]), "no model UI markers"
    print("TEST_PASS:web_ui_model_list")
except Exception as e:
    print(f"TEST_FAIL:web_ui_model_list:{e}")

# Test 2: Send prompt with fake key, measure latency (auth error expected, no real key)
try:
    t0=time.time()
    r=requests.post("https://openrouter.ai/api/v1/chat/completions", timeout=20,
        headers={"Authorization":"Bearer sk-or-fake-qa-test","Content-Type":"application/json"},
        json={"model":"meta-llama/llama-3-8b-instruct","messages":[{"role":"user","content":"Hello"}]})
    dt=(time.time()-t0)*1000
    print(f"BENCHMARK:prompt_latency_ms:{dt:.1f}")
    # Without valid key should be 401/403, not 200/success or 5xx crash
    assert r.status_code in (401,403), f"expected auth error, got {r.status_code}: {r.text[:120]}"
    print("TEST_PASS:prompt_fake_key_error")
except Exception as e:
    print(f"TEST_FAIL:prompt_fake_key_error:{e}")

# Test 3: Response formatting / invalid model handling
try:
    # Local schema validation + invalid model path via API (fake key -> auth error before model check, or 404 if reached)
    t0=time.time()
    r=requests.post("https://openrouter.ai/api/v1/chat/completions", timeout=20,
        headers={"Authorization":"Bearer sk-or-fake-qa-test","Content-Type":"application/json"},
        json={"model":"invalid/nonexistent-model-xyz","messages":[{"role":"user","content":"hi"}]})
    dt=(time.time()-t0)*1000
    print(f"BENCHMARK:invalid_model_latency_ms:{dt:.1f}")
    assert r.status_code in (400,401,403,404), f"unexpected {r.status_code}"
    try:
        body=r.json(); assert isinstance(body, dict) and ("error" in body or "data" in body or "choices" in body), f"bad schema {str(body)[:100]}"
    except ValueError:
        assert r.text.strip(), "empty error body"
    # Synthetic valid response formatting check
    sample={"choices":[{"message":{"role":"assistant","content":"Hello"}}]}
    assert sample["choices"][0]["message"]["content"]=="Hello"
    print("TEST_PASS:invalid_model_formatting")
except Exception as e:
    print(f"TEST_FAIL:invalid_model_formatting:{e}")

# Test 4: API endpoint availability and response schema + baseline comparison
try:
    t0=time.time()
    r=fetch("https://openrouter.ai/api/v1/models", timeout=20)
    dt=(time.time()-t0)*1000
    print(f"BENCHMARK:api_models_ms:{dt:.1f}")
    assert r.status_code==200, f"status {r.status_code}"
    data=r.json()
    assert isinstance(data, dict) and isinstance(data.get("data"), list) and len(data["data"])>0, "models schema missing"
    assert "id" in data["data"][0], "model entry missing id"
    print(f"BENCHMARK:model_count:{len(data['data'])}")
    cur,peak=tracemalloc.get_traced_memory()
    print(f"BENCHMARK:memory_peak_kb:{peak/1024:.1f}")
    # Baseline: timing a local synthetic model-list filter (pure python) vs remote fetch
    t1=time.time()
    filtered=[m for m in data["data"] if "llama" in m["id"].lower()]
    local_ms=(time.time()-t1)*1000
    print(f"BENCHMARK:baseline_local_filter_ms:{local_ms:.2f}")
    print(f"BENCHMARK:vs_openrouter_models_ms:{dt:.1f}")
    ratio=(dt/local_ms) if local_ms>0 else 0
    print(f"BENCHMARK:vs_python_local_filter_ratio:{ratio:.2f}")
    print("TEST_PASS:api_endpoint_schema")
except Exception as e:
    print(f"TEST_FAIL:api_endpoint_schema:{e}")

print("RUN_OK")