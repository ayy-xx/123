#!/usr/bin/env python3
"""
多模态模型管理器 - Web 应用
浏览器中管理 Provider / Profile，一键切换，改完即生效。
"""

import sys
import os
import io
import json
import subprocess
from pathlib import Path

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from flask import Flask, render_template_string, request, jsonify

app = Flask(__name__)
CONFIG_PATH = Path(__file__).parent / "config.json"
TOOL_SCRIPT = Path(__file__).parent / "mimo_tool.py"

# ── 配置读写 ──────────────────────────────────────────────────────────

def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def save_config(config):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

# ── API 路由 ──────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route("/api/config")
def get_config():
    return jsonify(load_config())

@app.route("/api/providers", methods=["GET"])
def get_providers():
    config = load_config()
    return jsonify(config.get("providers", {}))

@app.route("/api/providers", methods=["POST"])
def add_provider():
    data = request.json
    config = load_config()
    name = data["name"].strip().lower()
    config["providers"][name] = {
        "base_url": data["base_url"].strip(),
        "protocol": data.get("protocol", "openai").strip(),
        "api_key_env": data.get("api_key_env", "").strip() or f"{name.upper()}_API_KEY",
    }
    save_config(config)
    return jsonify({"ok": True, "providers": config["providers"]})

@app.route("/api/providers/<name>", methods=["DELETE"])
def delete_provider(name):
    config = load_config()
    # 检查是否有 profile 在使用
    for pname, profile in config.get("profiles", {}).items():
        for role in ["vision", "text"]:
            if profile.get(role, {}).get("provider") == name:
                return jsonify({"ok": False, "error": f"Profile '{pname}' 正在使用此 Provider，无法删除"}), 400
    config["providers"].pop(name, None)
    save_config(config)
    return jsonify({"ok": True})

@app.route("/api/fetch-models", methods=["POST"])
def fetch_models():
    """从 API 获取可用模型列表"""
    data = request.json
    base_url = data["base_url"].strip().rstrip("/")
    api_key = data.get("api_key", "").strip()
    protocol = data.get("protocol", "openai").strip()

    if not api_key:
        config = load_config()
        for prov in config.get("providers", {}).values():
            if prov["base_url"].rstrip("/") == base_url:
                api_key = os.environ.get(prov["api_key_env"], "")
                break

    if not api_key:
        return jsonify({"ok": False, "error": "需要 API Key，请先设置环境变量或直接提供"}), 400

    import urllib.request
    import urllib.error

    # 尝试多个可能的 URL 路径
    urls_to_try = [
        f"{base_url}/v1/models",
        f"{base_url}/models",
    ]

    for url in urls_to_try:
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "User-Agent": "Mozilla/5.0",
                }
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                model_list = sorted([m["id"] for m in result.get("data", [])])
                return jsonify({"ok": True, "models": model_list})
        except urllib.error.HTTPError as e:
            if e.code == 404:
                continue  # 尝试下一个 URL
            return jsonify({"ok": False, "error": f"HTTP {e.code}: {e.reason}"}), 400
        except Exception as e:
            continue

    return jsonify({"ok": False, "error": "所有 URL 路径都失败，请检查 API 地址"}), 400

@app.route("/api/profiles", methods=["GET"])
def get_profiles():
    config = load_config()
    return jsonify({
        "active": config.get("active_profile", ""),
        "profiles": config.get("profiles", {}),
    })

@app.route("/api/profiles", methods=["POST"])
def save_profile():
    data = request.json
    config = load_config()
    name = data["name"].strip()
    config["profiles"][name] = {
        "description": data.get("description", ""),
        "vision": data["vision"],
        "text": data["text"],
    }
    save_config(config)
    return jsonify({"ok": True, "profiles": config["profiles"]})

@app.route("/api/profiles/<name>", methods=["DELETE"])
def delete_profile(name):
    config = load_config()
    if config.get("active_profile") == name:
        return jsonify({"ok": False, "error": "不能删除当前激活的 Profile"}), 400
    config["profiles"].pop(name, None)
    save_config(config)
    return jsonify({"ok": True})

@app.route("/api/switch", methods=["POST"])
def switch_profile():
    data = request.json
    config = load_config()
    name = data["name"]
    if name not in config.get("profiles", {}):
        return jsonify({"ok": False, "error": f"Profile '{name}' 不存在"}), 400
    config["active_profile"] = name
    save_config(config)
    return jsonify({"ok": True, "active": name})

@app.route("/api/test", methods=["POST"])
def test_connection():
    """测试 API 连接"""
    data = request.json
    base_url = data["base_url"].strip().rstrip("/")
    api_key = data.get("api_key", "").strip()
    model = data.get("model", "").strip()
    protocol = data.get("protocol", "openai").strip()

    if not api_key:
        config = load_config()
        for prov in config.get("providers", {}).values():
            if prov["base_url"].rstrip("/") == base_url:
                api_key = os.environ.get(prov["api_key_env"], "")
                break

    if not api_key:
        return jsonify({"ok": False, "error": "需要 API Key"}), 400

    try:
        import urllib.request
        import urllib.error

        # 尝试多个可能的 URL 路径
        if protocol == "anthropic":
            urls_to_try = [f"{base_url}/v1/messages", f"{base_url}/messages"]
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0",
            }
        else:
            urls_to_try = [f"{base_url}/v1/chat/completions", f"{base_url}/chat/completions"]
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0",
            }

        payload = json.dumps({
            "model": model,
            "max_tokens": 10,
            "messages": [{"role": "user", "content": "说'连接成功'"}],
        }).encode("utf-8")

        for url in urls_to_try:
            try:
                req = urllib.request.Request(url, data=payload, headers=headers)
                with urllib.request.urlopen(req, timeout=30) as resp:
                    result = json.loads(resp.read().decode("utf-8"))
                    if protocol == "anthropic":
                        reply = result["content"][0]["text"]
                    else:
                        reply = result["choices"][0]["message"]["content"]
                    return jsonify({"ok": True, "reply": reply})
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    continue
                return jsonify({"ok": False, "error": f"HTTP {e.code}: {e.reason}"}), 400
            except Exception:
                continue

        return jsonify({"ok": False, "error": "所有 URL 路径都失败，请检查 API 地址"}), 400
    except Exception as e:
        return jsonify({"ok": False, "error": f"{type(e).__name__}: {e}"}), 400

@app.route("/api/env-check", methods=["POST"])
def env_check():
    """检查环境变量是否已设置"""
    data = request.json
    env_name = data.get("env_name", "")
    is_set = bool(os.environ.get(env_name))
    return jsonify({"ok": True, "is_set": is_set, "env_name": env_name})

@app.route("/api/set-env", methods=["POST"])
def set_env():
    """设置环境变量（仅当前进程）"""
    data = request.json
    env_name = data.get("env_name", "")
    env_value = data.get("env_value", "")
    if not env_name or not env_value:
        return jsonify({"ok": False, "error": "环境变量名和值不能为空"}), 400
    os.environ[env_name] = env_value
    # 同时用 setx 设置永久环境变量（Windows）
    if sys.platform == "win32":
        try:
            subprocess.run(["setx", env_name, env_value], capture_output=True, timeout=10)
        except Exception:
            pass
    return jsonify({"ok": True})

# ── HTML 模板 ─────────────────────────────────────────────────────────

HTML_TEMPLATE = r"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>多模态模型管理器</title>
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: -apple-system, "Microsoft YaHei", sans-serif; background: #0f0f0f; color: #e0e0e0; min-height: 100vh; }
.container { max-width: 960px; margin: 0 auto; padding: 24px; }

h1 { font-size: 24px; margin-bottom: 8px; color: #fff; }
.subtitle { color: #888; font-size: 14px; margin-bottom: 32px; }

/* 卡片 */
.card { background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 12px; padding: 24px; margin-bottom: 20px; }
.card-title { font-size: 16px; font-weight: 600; margin-bottom: 16px; display: flex; align-items: center; gap: 8px; }
.card-title .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.dot-green { background: #22c55e; }
.dot-blue { background: #3b82f6; }
.dot-orange { background: #f59e0b; }

/* 当前状态 */
.current-profile { display: flex; gap: 20px; flex-wrap: wrap; }
.model-slot { flex: 1; min-width: 200px; background: #111; border: 1px solid #333; border-radius: 8px; padding: 16px; }
.model-slot .label { font-size: 12px; color: #888; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 8px; }
.model-slot .provider { font-size: 13px; color: #3b82f6; margin-bottom: 4px; }
.model-slot .model { font-size: 18px; font-weight: 600; color: #fff; }

/* Profile 列表 */
.profile-list { display: flex; flex-direction: column; gap: 8px; }
.profile-item { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; background: #111; border: 1px solid #333; border-radius: 8px; cursor: pointer; transition: all 0.15s; }
.profile-item:hover { border-color: #555; }
.profile-item.active { border-color: #3b82f6; background: #0d1b2a; }
.profile-item .info { flex: 1; }
.profile-item .name { font-weight: 600; font-size: 14px; }
.profile-item .desc { font-size: 12px; color: #888; margin-top: 2px; }
.profile-item .actions { display: flex; gap: 8px; }

/* Provider 列表 */
.provider-item { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; background: #111; border: 1px solid #333; border-radius: 8px; margin-bottom: 8px; }
.provider-item .info { flex: 1; }
.provider-item .pname { font-weight: 600; font-size: 14px; }
.provider-item .purl { font-size: 12px; color: #888; margin-top: 2px; font-family: monospace; }
.provider-item .pkey { font-size: 12px; color: #f59e0b; margin-top: 2px; }

/* 按钮 */
.btn { padding: 8px 16px; border: none; border-radius: 6px; font-size: 13px; cursor: pointer; transition: all 0.15s; font-family: inherit; }
.btn-primary { background: #3b82f6; color: #fff; }
.btn-primary:hover { background: #2563eb; }
.btn-success { background: #22c55e; color: #fff; }
.btn-success:hover { background: #16a34a; }
.btn-danger { background: #ef4444; color: #fff; }
.btn-danger:hover { background: #dc2626; }
.btn-ghost { background: transparent; color: #888; border: 1px solid #333; }
.btn-ghost:hover { color: #fff; border-color: #555; }
.btn-sm { padding: 4px 10px; font-size: 12px; }
.btn:disabled { opacity: 0.5; cursor: not-allowed; }

/* 表单 */
.form-group { margin-bottom: 16px; }
.form-group label { display: block; font-size: 13px; color: #aaa; margin-bottom: 6px; }
.form-group input, .form-group select { width: 100%; padding: 10px 12px; background: #111; border: 1px solid #333; border-radius: 6px; color: #fff; font-size: 14px; font-family: inherit; outline: none; transition: border-color 0.15s; }
.form-group input:focus, .form-group select:focus { border-color: #3b82f6; }
.form-row { display: flex; gap: 12px; }
.form-row .form-group { flex: 1; }

/* 模型选择器 */
.model-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 8px; max-height: 300px; overflow-y: auto; padding: 4px; }
.model-chip { padding: 10px 12px; background: #111; border: 1px solid #333; border-radius: 6px; cursor: pointer; font-size: 13px; font-family: monospace; transition: all 0.15s; word-break: break-all; }
.model-chip:hover { border-color: #555; background: #1a1a1a; }
.model-chip.selected { border-color: #3b82f6; background: #0d1b2a; }

/* 模态框 */
.modal-overlay { position: fixed; inset: 0; background: rgba(0,0,0,0.7); display: none; align-items: center; justify-content: center; z-index: 100; }
.modal-overlay.show { display: flex; }
.modal { background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 16px; padding: 28px; width: 90%; max-width: 600px; max-height: 85vh; overflow-y: auto; }
.modal h2 { font-size: 18px; margin-bottom: 20px; }

/* 状态指示 */
.status-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; margin-right: 6px; }
.status-ok { background: #22c55e; }
.status-err { background: #ef4444; }
.status-warn { background: #f59e0b; }

/* toast */
.toast { position: fixed; top: 20px; right: 20px; padding: 12px 20px; border-radius: 8px; font-size: 14px; z-index: 200; animation: slideIn 0.3s ease; }
.toast-success { background: #22c55e; color: #fff; }
.toast-error { background: #ef4444; color: #fff; }
@keyframes slideIn { from { transform: translateX(100px); opacity: 0; } to { transform: translateX(0); opacity: 1; } }

.loading { display: inline-block; width: 16px; height: 16px; border: 2px solid #555; border-top-color: #3b82f6; border-radius: 50%; animation: spin 0.6s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.empty { text-align: center; color: #555; padding: 40px; font-size: 14px; }
</style>
</head>
<body>
<div class="container">
    <h1>多模态模型管理器</h1>
    <p class="subtitle">管理 API Provider 和模型 Profile，一键切换，改完即生效</p>

    <!-- 当前状态 -->
    <div class="card">
        <div class="card-title"><span class="dot dot-green"></span> 当前配置</div>
        <div class="current-profile" id="currentProfile">
            <div class="model-slot">
                <div class="label">视觉模型</div>
                <div class="provider" id="curVisionProvider">-</div>
                <div class="model" id="curVisionModel">-</div>
            </div>
            <div class="model-slot">
                <div class="label">文本模型</div>
                <div class="provider" id="curTextProvider">-</div>
                <div class="model" id="curTextModel">-</div>
            </div>
        </div>
    </div>

    <!-- Provider 管理 -->
    <div class="card">
        <div class="card-title"><span class="dot dot-blue"></span> API Provider</div>
        <div id="providerList"></div>
        <div style="margin-top:16px;border-top:1px solid #2a2a2a;padding-top:16px">
            <div style="font-size:14px;font-weight:600;margin-bottom:12px">添加新 Provider</div>
            <div class="form-row">
                <div class="form-group">
                    <label>名称</label>
                    <input id="provName" placeholder="如 openai, deepseek">
                </div>
                <div class="form-group">
                    <label>API Base URL</label>
                    <input id="provUrl" placeholder="https://api.openai.com/v1">
                </div>
                <div class="form-group">
                    <label>API 协议</label>
                    <select id="provProtocol">
                        <option value="openai">OpenAI</option>
                        <option value="anthropic">Anthropic</option>
                    </select>
                </div>
            </div>
            <div class="form-row">
                <div class="form-group">
                    <label>API Key 环境变量名（留空自动生成）</label>
                    <input id="provKeyEnv" placeholder="如 OPENAI_API_KEY">
                </div>
                <div class="form-group">
                    <label>API Key</label>
                    <input id="provKeyValue" type="password" placeholder="粘贴你的 API Key">
                </div>
            </div>
            <div style="display:flex;gap:8px;align-items:center">
                <button class="btn btn-primary" onclick="fetchModelsForProvider()">获取模型</button>
                <button class="btn btn-success" onclick="saveProvider(true)">保存并继续添加</button>
                <button class="btn btn-ghost" onclick="saveProvider(false)">保存并关闭</button>
                <span id="providerSaveStatus" style="font-size:13px;margin-left:8px"></span>
            </div>
            <div id="fetchModelsResult" style="margin-top:12px"></div>
        </div>
    </div>

    <!-- Profile 管理 -->
    <div class="card">
        <div class="card-title">
            <span class="dot dot-orange"></span> 模型 Profile
            <button class="btn btn-primary btn-sm" style="margin-left:auto" onclick="showAddProfile()">+ 新建 Profile</button>
        </div>
        <div class="profile-list" id="profileList"></div>
    </div>
</div>

<!-- 新建 Profile 模态框 -->
<div class="modal-overlay" id="addProfileModal">
    <div class="modal">
        <h2>新建模型 Profile</h2>
        <div class="form-group">
            <label>Profile 名称</label>
            <input id="profName" placeholder="如 gpt-deepseek, mimo-default">
        </div>
        <div class="form-group">
            <label>说明</label>
            <input id="profDesc" placeholder="可选，如 GPT 视觉 + DeepSeek 文本">
        </div>
        <hr style="border-color:#333;margin:20px 0">
        <h3 style="font-size:15px;margin-bottom:12px">视觉模型（用于图片/PDF识别）</h3>
        <div class="form-row">
            <div class="form-group">
                <label>Provider</label>
                <select id="profVisionProvider" onchange="loadModelsForProfile('vision')"></select>
            </div>
        </div>
        <div class="form-group">
            <label>选择模型</label>
            <div class="model-grid" id="visionModelGrid"><div class="empty">请先选择 Provider 并获取模型</div></div>
            <input type="hidden" id="profVisionModel">
        </div>
        <hr style="border-color:#333;margin:20px 0">
        <h3 style="font-size:15px;margin-bottom:12px">文本模型（用于深度分析）</h3>
        <div class="form-row">
            <div class="form-group">
                <label>Provider</label>
                <select id="profTextProvider" onchange="loadModelsForProfile('text')"></select>
            </div>
        </div>
        <div class="form-group">
            <label>选择模型</label>
            <div class="model-grid" id="textModelGrid"><div class="empty">请先选择 Provider 并获取模型</div></div>
            <input type="hidden" id="profTextModel">
        </div>
        <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:20px">
            <button class="btn btn-ghost" onclick="closeModal('addProfileModal')">取消</button>
            <button class="btn btn-success" onclick="saveProfile()">保存 Profile</button>
        </div>
    </div>
</div>

<script>
let config = {};
let modelCache = {};  // provider_name -> [models]

async function api(url, method = "GET", body = null) {
    const opts = { method, headers: { "Content-Type": "application/json" } };
    if (body) opts.body = JSON.stringify(body);
    const res = await fetch(url, opts);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "请求失败");
    return data;
}

function toast(msg, type = "success") {
    const el = document.createElement("div");
    el.className = `toast toast-${type}`;
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 3000);
}

function closeModal(id) { document.getElementById(id).classList.remove("show"); }

// ── 加载数据 ──────────────────────────────────────────────────────

async function loadConfig() {
    config = await api("/api/config");
    renderCurrent();
    renderProviders();
    renderProfiles();
}

function renderCurrent() {
    const active = config.active_profile;
    const profile = config.profiles?.[active] || {};
    const vision = profile.vision || {};
    const text = profile.text || {};

    document.getElementById("curVisionProvider").textContent = vision.provider || "-";
    document.getElementById("curVisionModel").textContent = vision.model || "未配置";
    document.getElementById("curTextProvider").textContent = text.provider || "-";
    document.getElementById("curTextModel").textContent = text.model || "未配置";
}

function renderProviders() {
    const list = document.getElementById("providerList");
    const providers = config.providers || {};
    if (Object.keys(providers).length === 0) {
        list.innerHTML = '<div class="empty">暂无 Provider，点击上方按钮添加</div>';
        return;
    }
    list.innerHTML = Object.entries(providers).map(([name, prov]) => `
        <div class="provider-item">
            <div class="info">
                <div class="pname">${name} <span style="font-size:11px;color:#3b82f6;font-weight:normal">${prov.protocol || 'openai'}</span></div>
                <div class="purl">${prov.base_url}</div>
                <div class="pkey">Key: ${prov.api_key_env}</div>
            </div>
            <button class="btn btn-danger btn-sm" onclick="deleteProvider('${name}')">删除</button>
        </div>
    `).join("");
}

function renderProfiles() {
    const list = document.getElementById("profileList");
    const profiles = config.profiles || {};
    const active = config.active_profile;
    if (Object.keys(profiles).length === 0) {
        list.innerHTML = '<div class="empty">暂无 Profile，点击上方按钮创建</div>';
        return;
    }
    list.innerHTML = Object.entries(profiles).map(([name, prof]) => `
        <div class="profile-item ${name === active ? 'active' : ''}" onclick="switchProfile('${name}')">
            <div class="info">
                <div class="name">${name === active ? '● ' : ''}${name}</div>
                <div class="desc">${prof.description || ''} | 视觉: ${prof.vision?.provider}/${prof.vision?.model} | 文本: ${prof.text?.provider}/${prof.text?.model}</div>
            </div>
            <div class="actions">
                ${name !== active ? `<button class="btn btn-danger btn-sm" onclick="event.stopPropagation();deleteProfile('${name}')">删除</button>` : ''}
            </div>
        </div>
    `).join("");
}

// ── Provider 操作 ─────────────────────────────────────────────────

async function fetchModelsForProvider() {
    const url = document.getElementById("provUrl").value.trim();
    const key = document.getElementById("provKeyValue").value.trim();
    const protocol = document.getElementById("provProtocol").value;
    if (!url) { toast("请输入 API URL", "error"); return; }

    const resultDiv = document.getElementById("fetchModelsResult");
    resultDiv.innerHTML = '<div class="loading"></div> 正在获取模型列表...';

    try {
        const data = await api("/api/fetch-models", "POST", { base_url: url, api_key: key, protocol });
        if (data.ok) {
            modelCache[url] = data.models;
            resultDiv.innerHTML = `
                <div style="margin-bottom:8px;color:#22c55e">✓ 获取到 ${data.models.length} 个模型</div>
                <div class="model-grid">
                    ${data.models.map(m => `<div class="model-chip">${m}</div>`).join("")}
                </div>
            `;
        }
    } catch (e) {
        resultDiv.innerHTML = `<div style="color:#ef4444">✗ ${e.message}</div>`;
    }
}

async function saveProvider(keepOpen) {
    const name = document.getElementById("provName").value.trim();
    const url = document.getElementById("provUrl").value.trim();
    const protocol = document.getElementById("provProtocol").value;
    const keyEnv = document.getElementById("provKeyEnv").value.trim();
    const keyValue = document.getElementById("provKeyValue").value.trim();

    if (!name || !url) { toast("名称和 URL 不能为空", "error"); return; }

    try {
        await api("/api/providers", "POST", { name, base_url: url, protocol, api_key_env: keyEnv });

        if (keyValue) {
            const envName = keyEnv || `${name.toUpperCase()}_API_KEY`;
            await api("/api/set-env", "POST", { env_name: envName, env_value: keyValue });
        }

        const status = document.getElementById("providerSaveStatus");
        status.style.color = "#22c55e";
        status.textContent = `✓ ${name} 已添加`;
        setTimeout(() => { status.textContent = ""; }, 3000);

        loadConfig();

        if (keepOpen) {
            document.getElementById("provName").value = "";
            document.getElementById("provUrl").value = "";
            document.getElementById("provKeyEnv").value = "";
            document.getElementById("provKeyValue").value = "";
            document.getElementById("fetchModelsResult").innerHTML = "";
            document.getElementById("provName").focus();
        }
    } catch (e) {
        toast(e.message, "error");
    }
}

async function deleteProvider(name) {
    if (!confirm(`确定删除 Provider '${name}'？`)) return;
    try {
        await api(`/api/providers/${name}`, "DELETE");
        toast("已删除");
        loadConfig();
    } catch (e) {
        toast(e.message, "error");
    }
}

// ── Profile 操作 ──────────────────────────────────────────────────

async function switchProfile(name) {
    try {
        await api("/api/switch", "POST", { name });
        toast(`已切换到 ${name}`);
        loadConfig();
    } catch (e) {
        toast(e.message, "error");
    }
}

async function deleteProfile(name) {
    if (!confirm(`确定删除 Profile '${name}'？`)) return;
    try {
        await api(`/api/profiles/${name}`, "DELETE");
        toast("已删除");
        loadConfig();
    } catch (e) {
        toast(e.message, "error");
    }
}

function showAddProfile() {
    const providers = config.providers || {};
    const opts = Object.keys(providers).map(n => `<option value="${n}">${n}</option>`).join("");
    document.getElementById("profVisionProvider").innerHTML = '<option value="">选择 Provider</option>' + opts;
    document.getElementById("profTextProvider").innerHTML = '<option value="">选择 Provider</option>' + opts;
    document.getElementById("visionModelGrid").innerHTML = '<div class="empty">请先选择 Provider 并获取模型</div>';
    document.getElementById("textModelGrid").innerHTML = '<div class="empty">请先选择 Provider 并获取模型</div>';
    document.getElementById("profVisionModel").value = "";
    document.getElementById("profTextModel").value = "";
    document.getElementById("profName").value = "";
    document.getElementById("profDesc").value = "";
    document.getElementById("addProfileModal").classList.add("show");
}

async function loadModelsForProfile(role) {
    const providerName = document.getElementById(`prof${capitalize(role)}Provider`).value;
    const grid = document.getElementById(`${role}ModelGrid`);
    if (!providerName) {
        grid.innerHTML = '<div class="empty">请先选择 Provider</div>';
        return;
    }

    const provider = config.providers[providerName];
    if (!provider) return;

    const cacheKey = provider.base_url;
    if (modelCache[cacheKey]) {
        renderModelGrid(role, modelCache[cacheKey]);
        return;
    }

    grid.innerHTML = '<div class="loading"></div> 正在获取模型...';
    try {
        const envCheck = await api("/api/env-check", "POST", { env_name: provider.api_key_env });
        if (!envCheck.is_set) {
            grid.innerHTML = `<div class="empty">请先设置环境变量 ${provider.api_key_env}<br><button class="btn btn-primary btn-sm" style="margin-top:8px" onclick="promptSetEnv('${provider.api_key_env}', '${role}')">设置 API Key</button></div>`;
            return;
        }

        const data = await api("/api/fetch-models", "POST", { base_url: provider.base_url });
        if (data.ok) {
            modelCache[cacheKey] = data.models;
            renderModelGrid(role, data.models);
        }
    } catch (e) {
        grid.innerHTML = `<div style="color:#ef4444;font-size:13px">${e.message}</div>`;
    }
}

function renderModelGrid(role, models) {
    const grid = document.getElementById(`${role}ModelGrid`);
    const hidden = document.getElementById(`prof${capitalize(role)}Model`);
    grid.innerHTML = models.map(m => `
        <div class="model-chip" onclick="selectModel('${role}', '${m}', this)">${m}</div>
    `).join("");
}

function selectModel(role, model, el) {
    const grid = document.getElementById(`${role}ModelGrid`);
    grid.querySelectorAll(".model-chip").forEach(c => c.classList.remove("selected"));
    el.classList.add("selected");
    document.getElementById(`prof${capitalize(role)}Model`).value = model;
}

async function promptSetEnv(envName, role) {
    const key = prompt(`请输入 ${envName} 的值（API Key）:`);
    if (!key) return;
    try {
        await api("/api/set-env", "POST", { env_name: envName, env_value: key });
        toast("API Key 已设置");
        loadModelsForProfile(role);
    } catch (e) {
        toast(e.message, "error");
    }
}

async function saveProfile() {
    const name = document.getElementById("profName").value.trim();
    const desc = document.getElementById("profDesc").value.trim();
    const visionProvider = document.getElementById("profVisionProvider").value;
    const visionModel = document.getElementById("profVisionModel").value;
    const textProvider = document.getElementById("profTextProvider").value;
    const textModel = document.getElementById("profTextModel").value;

    if (!name) { toast("请输入 Profile 名称", "error"); return; }
    if (!visionProvider || !visionModel) { toast("请选择视觉模型", "error"); return; }
    if (!textProvider || !textModel) { toast("请选择文本模型", "error"); return; }

    try {
        await api("/api/profiles", "POST", {
            name, description: desc,
            vision: { provider: visionProvider, model: visionModel },
            text: { provider: textProvider, model: textModel },
        });
        toast(`Profile '${name}' 已保存`);
        closeModal("addProfileModal");
        loadConfig();
    } catch (e) {
        toast(e.message, "error");
    }
}

function capitalize(s) { return s.charAt(0).toUpperCase() + s.slice(1); }

// ── 初始化 ────────────────────────────────────────────────────────
loadConfig();
</script>
</body>
</html>
"""

# ── 启动 ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 50)
    print("  多模态模型管理器")
    print("  浏览器打开: http://localhost:5000")
    print("=" * 50)
    app.run(host="127.0.0.1", port=5000, debug=False)
