#!/usr/bin/env python3
"""
多模态处理工具 - 支持多 Provider / 多 Profile 一键切换
自动判断输入类型，调用合适的模型处理，最终由文本模型分析输出。

用法:
    python mimo_tool.py <文件路径或URL> [--prompt "你的问题"]
    python mimo_tool.py --list                          # 查看所有 Profile
    python mimo_tool.py --switch <profile_name>         # 切换 Profile
    python mimo_tool.py --add-provider                  # 添加新 Provider
    python mimo_tool.py --add-profile                   # 添加新 Profile
"""

import sys
import os
import io

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

import json
import base64
import mimetypes
import argparse
import tempfile
from pathlib import Path
from urllib.parse import urlparse

# ── 配置 ──────────────────────────────────────────────────────────────

CONFIG_PATH = Path(__file__).parent / "config.json"


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(config):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    print(f"配置已保存到 {CONFIG_PATH}")


def get_active_profile(config):
    name = config["active_profile"]
    profile = config["profiles"].get(name)
    if not profile:
        print(f"错误: 当前 Profile '{name}' 不存在")
        sys.exit(1)
    return name, profile


def get_provider_config(config, provider_name):
    provider = config["providers"].get(provider_name)
    if not provider:
        print(f"错误: Provider '{provider_name}' 不存在，请先添加")
        sys.exit(1)
    return provider


def get_api_key(provider_config):
    env_name = provider_config["api_key_env"]
    key = os.environ.get(env_name)
    if not key:
        print(f"错误: 请设置环境变量 {env_name}")
        print(f"  Windows:  set {env_name}=your-api-key")
        print(f"  Linux:    export {env_name}=your-api-key")
        sys.exit(1)
    return key


# ── Profile 管理 ──────────────────────────────────────────────────────

def cmd_list(config):
    """列出所有 Profile"""
    active = config["active_profile"]
    print(f"\n当前激活: {active}")
    print("=" * 60)

    for name, profile in config["profiles"].items():
        marker = ">>>" if name == active else "   "
        vision = profile.get("vision", {})
        text = profile.get("text", {})
        desc = profile.get("description", "")
        print(f"{marker} {name}")
        if desc:
            print(f"       说明: {desc}")
        print(f"       视觉: {vision.get('provider', '?')}/{vision.get('model', '?')}")
        print(f"       文本: {text.get('provider', '?')}/{text.get('model', '?')}")
        print()


def cmd_providers(config):
    """列出所有 Provider"""
    print("\n已配置的 Provider:")
    print("=" * 60)
    for name, prov in config["providers"].items():
        print(f"  {name}")
        print(f"    URL:  {prov['base_url']}")
        print(f"    Key:  环境变量 {prov['api_key_env']}")
        print()


def cmd_switch(config, profile_name):
    """切换 Profile"""
    if profile_name not in config["profiles"]:
        print(f"错误: Profile '{profile_name}' 不存在")
        print(f"可用的 Profile: {', '.join(config['profiles'].keys())}")
        return
    config["active_profile"] = profile_name
    save_config(config)
    name, profile = get_active_profile(config)
    print(f"已切换到: {name}")
    print(f"  视觉: {profile['vision']['provider']}/{profile['vision']['model']}")
    print(f"  文本: {profile['text']['provider']}/{profile['text']['model']}")


def cmd_add_provider(config):
    """交互式添加新 Provider"""
    print("\n添加新 Provider")
    print("-" * 40)
    name = input("Provider 名称 (如 openai, deepseek): ").strip()
    if not name:
        print("取消")
        return
    base_url = input("API Base URL: ").strip()
    if not base_url:
        print("取消")
        return
    api_key_env = input("API Key 环境变量名 (如 OPENAI_API_KEY): ").strip()
    if not api_key_env:
        api_key_env = f"{name.upper()}_API_KEY"
        print(f"使用默认环境变量名: {api_key_env}")

    config["providers"][name] = {
        "base_url": base_url,
        "api_key_env": api_key_env,
    }
    save_config(config)
    print(f"Provider '{name}' 已添加")


def cmd_add_profile(config):
    """交互式添加新 Profile"""
    print("\n添加新 Profile")
    print("-" * 40)

    # 显示可用 Provider
    print("可用 Provider:")
    for name in config["providers"]:
        print(f"  - {name}")
    print()

    profile_name = input("Profile 名称 (如 gpt-deepseek): ").strip()
    if not profile_name:
        print("取消")
        return

    desc = input("说明 (可选): ").strip()

    print("\n--- 视觉模型 ---")
    vision_provider = input("Provider 名称: ").strip()
    vision_model = input("模型名称: ").strip()

    print("\n--- 文本模型 ---")
    text_provider = input("Provider 名称: ").strip()
    text_model = input("模型名称: ").strip()

    # 验证 Provider 存在
    for p in [vision_provider, text_provider]:
        if p not in config["providers"]:
            print(f"错误: Provider '{p}' 不存在，请先添加")
            return

    config["profiles"][profile_name] = {
        "description": desc,
        "vision": {"provider": vision_provider, "model": vision_model},
        "text": {"provider": text_provider, "model": text_model},
    }
    save_config(config)
    print(f"Profile '{profile_name}' 已添加")
    print(f"使用 python mimo_tool.py --switch {profile_name} 切换")


def cmd_quick_switch(config, vision_spec: str = None, text_spec: str = None, name: str = None):
    """快速切换：直接指定模型，格式 provider/model"""
    if vision_spec:
        v_provider, v_model = vision_spec.split("/", 1)
        if v_provider not in config["providers"]:
            print(f"错误: Provider '{v_provider}' 不存在")
            return
    else:
        v_provider = config["profiles"][config["active_profile"]]["vision"]["provider"]
        v_model = config["profiles"][config["active_profile"]]["vision"]["model"]

    if text_spec:
        t_provider, t_model = text_spec.split("/", 1)
        if t_provider not in config["providers"]:
            print(f"错误: Provider '{t_provider}' 不存在")
            return
    else:
        t_provider = config["profiles"][config["active_profile"]]["text"]["provider"]
        t_model = config["profiles"][config["active_profile"]]["text"]["model"]

    profile_name = name or "custom"
    config["profiles"][profile_name] = {
        "description": f"视觉: {v_provider}/{v_model}, 文本: {t_provider}/{t_model}",
        "vision": {"provider": v_provider, "model": v_model},
        "text": {"provider": t_provider, "model": t_model},
    }
    config["active_profile"] = profile_name
    save_config(config)
    print(f"已切换到自定义配置:")
    print(f"  视觉: {v_provider}/{v_model}")
    print(f"  文本: {t_provider}/{t_model}")


# ── 输入类型判断 ──────────────────────────────────────────────────────

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".svg"}
PDF_EXTS = {".pdf"}
TEXT_EXTS = {".txt", ".md", ".json", ".csv", ".xml", ".html", ".py", ".js", ".log"}


def detect_input_type(source: str) -> str:
    parsed = urlparse(source)
    if parsed.scheme in ("http", "https"):
        ext = Path(parsed.path).suffix.lower()
        if ext in IMAGE_EXTS:
            return "image"
        if ext in PDF_EXTS:
            return "pdf"
        return "url"

    path = Path(source)
    if not path.exists():
        print(f"错误: 文件不存在 - {source}")
        sys.exit(1)

    ext = path.suffix.lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in PDF_EXTS:
        return "pdf"
    if ext in TEXT_EXTS:
        return "text"

    mime, _ = mimetypes.guess_type(source)
    if mime and mime.startswith("image/"):
        return "image"
    return "text"


# ── 文件处理 ──────────────────────────────────────────────────────────

def encode_image_base64(path: str) -> tuple[str, str]:
    mime, _ = mimetypes.guess_type(path)
    if not mime:
        mime = "image/png"
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode("utf-8")
    return data, mime


def extract_pdf_text(path: str) -> str:
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(path)
        pages = []
        for i, page in enumerate(reader.pages):
            text = page.extract_text()
            if text and text.strip():
                pages.append(f"--- 第 {i+1} 页 ---\n{text}")
        if pages:
            return "\n\n".join(pages)
    except Exception as e:
        print(f"PyPDF2 提取失败: {e}")
    return ""


def pdf_to_images(path: str, dpi: int = 200) -> list[str]:
    """将 PDF 转换为图片（使用 PyMuPDF，无需 poppler）"""
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(path)
        temp_paths = []
        zoom = dpi / 72  # 72 是 PDF 默认 DPI
        mat = fitz.Matrix(zoom, zoom)
        for i, page in enumerate(doc):
            pix = page.get_pixmap(matrix=mat)
            # 使用唯一文件名避免冲突
            tmp_path = os.path.join(tempfile.gettempdir(), f"mimo_pdf_{i}_{os.getpid()}.png")
            pix.save(tmp_path)
            temp_paths.append(tmp_path)
        doc.close()
        return temp_paths
    except Exception as e:
        print(f"PyMuPDF 转图片失败: {e}")
        return []


def download_url(url: str) -> tuple[str, str]:
    import urllib.request
    parsed = urlparse(url)
    ext = Path(parsed.path).suffix.lower() or ".bin"
    tmp = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
    urllib.request.urlretrieve(url, tmp.name)
    if ext in IMAGE_EXTS:
        return tmp.name, "image"
    if ext in PDF_EXTS:
        return tmp.name, "pdf"
    return tmp.name, "text"


# ── API 调用（支持 OpenAI / Anthropic 双协议）────────────────────────

def call_openai_api(base_url, api_key, model, messages, max_tokens, temperature):
    """OpenAI 协议调用"""
    import urllib.request
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    return result["choices"][0]["message"]["content"]


def call_anthropic_api(base_url, api_key, model, messages, max_tokens, temperature):
    """Anthropic 协议调用"""
    import urllib.request

    # 提取 system prompt（如果有）
    system_prompt = ""
    user_messages = []
    for msg in messages:
        if msg["role"] == "system":
            system_prompt = msg["content"]
        else:
            user_messages.append(msg)

    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": user_messages,
    }
    if system_prompt:
        payload["system"] = system_prompt

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/messages",
        data=data,
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    return result["content"][0]["text"]


def call_model(base_url, api_key, model, messages, max_tokens, temperature, protocol="openai"):
    """统一调用入口，根据协议选择调用方式"""
    if protocol == "anthropic":
        return call_anthropic_api(base_url, api_key, model, messages, max_tokens, temperature)
    else:
        return call_openai_api(base_url, api_key, model, messages, max_tokens, temperature)


def call_vision_model(config, profile, image_paths: list[str], prompt: str) -> str:
    vision = profile["vision"]
    provider = get_provider_config(config, vision["provider"])
    api_key = get_api_key(provider)
    protocol = provider.get("protocol", "openai")

    content = [{"type": "text", "text": prompt}]
    for img_path in image_paths:
        b64, media_type = encode_image_base64(img_path)
        if protocol == "anthropic":
            content.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": media_type,
                    "data": b64,
                },
            })
        else:
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{media_type};base64,{b64}"},
            })

    print(f"[视觉] {vision['provider']}/{vision['model']} ({protocol})")
    return call_model(
        provider["base_url"], api_key, vision["model"],
        [{"role": "user", "content": content}],
        config["settings"]["max_tokens"], config["settings"]["temperature"],
        protocol=protocol,
    )


def call_text_model(config, profile, prompt: str) -> str:
    text = profile["text"]
    provider = get_provider_config(config, text["provider"])
    api_key = get_api_key(provider)
    protocol = provider.get("protocol", "openai")

    print(f"[文本] {text['provider']}/{text['model']} ({protocol})")
    return call_model(
        provider["base_url"], api_key, text["model"],
        [{"role": "user", "content": prompt}],
        config["settings"]["max_tokens"], config["settings"]["temperature"],
        protocol=protocol,
    )


# ── 主流程 ────────────────────────────────────────────────────────────

VISION_PROMPT = "请详细描述这张图片的内容，包括文字、图表、布局等所有可见信息。如果有文字，请完整提取出来。"
PDF_PROMPT = "请详细分析这个 PDF 文档的内容，包括文字、图表、布局等所有可见信息。如果有文字，请完整提取出来。"
ANALYSIS_PROMPT_TEMPLATE = """以下是从文件 "{filename}" 中提取的原始内容：

{extracted_content}

用户的请求: {user_prompt}

请根据以上内容进行分析和处理。"""


def process(source: str, user_prompt: str = None, config: dict = None, fast: bool = False):
    if config is None:
        config = load_config()

    _, profile = get_active_profile(config)
    input_type = detect_input_type(source)
    print(f"[类型] {source} → {input_type}")

    extracted = ""
    temp_files = []

    try:
        if input_type == "image":
            extracted = call_vision_model(config, profile, [source], VISION_PROMPT)

        elif input_type == "pdf":
            if fast:
                # 快速模式：PyPDF2 直接提取文本（仅适合纯文本 PDF）
                print(f"[PDF] 快速模式：PyPDF2 提取文本...")
                extracted = extract_pdf_text(source)
                if not extracted.strip():
                    print("错误: PyPDF2 无法提取文本，尝试去掉 --fast 使用视觉模型")
                    return None
                print(f"[PDF] 提取 {len(extracted)} 字符")
            else:
                # 默认模式：视觉模型处理（支持扫描件、图表等）
                print(f"[PDF] 转换为图片...")
                image_paths = pdf_to_images(source, config["settings"]["pdf_image_dpi"])
                temp_files = image_paths
                if image_paths:
                    print(f"[PDF] 共 {len(image_paths)} 页，使用视觉模型识别...")
                    extracted = call_vision_model(config, profile, image_paths, PDF_PROMPT)
                else:
                    # 视觉处理失败，回退到 PyPDF2
                    print(f"[PDF] 图片转换失败，尝试 PyPDF2 提取文本...")
                    extracted = extract_pdf_text(source)
                    if not extracted.strip():
                        print("错误: 无法处理此 PDF")
                        return None

        elif input_type == "url":
            print(f"[下载] {source}")
            local_path, real_type = download_url(source)
            temp_files.append(local_path)
            return process(local_path, user_prompt, config)

        elif input_type == "text":
            with open(source, "r", encoding="utf-8") as f:
                extracted = f.read()

        if user_prompt:
            analysis_input = ANALYSIS_PROMPT_TEMPLATE.format(
                filename=Path(source).name,
                extracted_content=extracted,
                user_prompt=user_prompt,
            )
            extracted = call_text_model(config, profile, analysis_input)

        return extracted

    finally:
        for f in temp_files:
            try:
                os.unlink(f)
            except OSError:
                pass


# ── CLI ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="多模态处理工具 - 支持多 Provider / 多 Profile 一键切换",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 处理文件
  python mimo_tool.py image.png
  python mimo_tool.py document.pdf -p "总结内容"

  # Profile 管理
  python mimo_tool.py --list                              查看所有配置
  python mimo_tool.py --switch gpt-deepseek               切换到指定配置
  python mimo_tool.py --providers                         查看所有 Provider

  # 快速切换（自动创建临时 Profile）
  python mimo_tool.py --use-vision openai/gpt-4o --use-text deepseek/deepseek-chat

  # 交互式添加
  python mimo_tool.py --add-provider                      添加新 API Provider
  python mimo_tool.py --add-profile                       添加新模型组合
        """,
    )

    # 文件处理参数
    parser.add_argument("source", nargs="?", help="文件路径或 URL")
    parser.add_argument("--prompt", "-p", help="用户问题（触发文本模型深度分析）")
    parser.add_argument("--vision-only", action="store_true", help="仅使用视觉模型")
    parser.add_argument("--fast", action="store_true", help="PDF快速模式（PyPDF2提取，仅适合纯文本PDF）")

    # Profile 管理参数
    parser.add_argument("--list", action="store_true", help="列出所有 Profile")
    parser.add_argument("--providers", action="store_true", help="列出所有 Provider")
    parser.add_argument("--switch", metavar="NAME", help="切换到指定 Profile")
    parser.add_argument("--use-vision", metavar="PROVIDER/MODEL", help="快速指定视觉模型 (如 openai/gpt-4o)")
    parser.add_argument("--use-text", metavar="PROVIDER/MODEL", help="快速指定文本模型 (如 deepseek/deepseek-chat)")
    parser.add_argument("--profile-name", metavar="NAME", help="快速切换时的 Profile 名称")
    parser.add_argument("--add-provider", action="store_true", help="交互式添加新 Provider")
    parser.add_argument("--add-profile", action="store_true", help="交互式添加新 Profile")

    args = parser.parse_args()
    config = load_config()

    # 管理命令
    if args.list:
        cmd_list(config)
        return
    if args.providers:
        cmd_providers(config)
        return
    if args.switch:
        cmd_switch(config, args.switch)
        return
    if args.use_vision or args.use_text:
        cmd_quick_switch(config, args.use_vision, args.use_text, args.profile_name)
        return
    if args.add_provider:
        cmd_add_provider(config)
        return
    if args.add_profile:
        cmd_add_profile(config)
        return

    # 文件处理
    if not args.source:
        parser.print_help()
        return

    prompt = None if args.vision_only else args.prompt
    result = process(args.source, prompt, config, fast=args.fast)

    if result:
        print("\n" + "=" * 60)
        print("结果:")
        print("=" * 60)
        print(result)


if __name__ == "__main__":
    main()
