# 多模态模型管理器

多模型协同处理工具，支持图片识别、PDF 解析、文本分析，可一键切换不同 API 和模型。

## 架构

```
输入（图片/PDF/文本）
    ↓
视觉模型（多模态识别） → 提取内容
    ↓
文本模型（深度分析） → 最终输出
```

## 功能

- **图片分析**：识别图片中的文字、图表、布局等
- **PDF 解析**：自动转图片后用视觉模型识别（支持扫描件）
- **多 Provider**：支持添加多个不同公司的 API（OpenAI / Anthropic 协议）
- **多 Profile**：预设模型组合，一键切换
- **桌面应用**：本地 Web 界面，管理 Provider 和 Profile
- **命令行工具**：脚本化调用

## 快速开始

### 1. 安装

```bash
# 克隆仓库
git clone https://github.com/ayy-xx/123.git
cd 123

# 创建虚拟环境
python -m venv venv

# 安装依赖
venv\Scripts\pip install -r requirements.txt

# 设置 API Key 环境变量
setx MIMO_API_KEY "your-api-key"
```

或直接双击 `setup.bat`。

### 2. 桌面应用

```bash
venv\Scripts\python desktop.py
```

或双击 `启动管理器.bat`。

### 3. 命令行使用

```bash
# 分析图片
venv\Scripts\python mimo_tool.py image.png

# 解析 PDF 并提问
venv\Scripts\python mimo_tool.py document.pdf -p "总结内容"

# 快速模式（PyPDF2 提取纯文本）
venv\Scripts\python mimo_tool.py text_only.pdf --fast

# 查看配置
venv\Scripts\python mimo_tool.py --list

# 切换 Profile
venv\Scripts\python mimo_tool.py --switch profile-name
```

## 配置说明

### config.json

```json
{
  "providers": {
    "mimo": {
      "base_url": "https://api.example.com/v1",
      "protocol": "openai",
      "api_key_env": "MIMO_API_KEY"
    },
    "deepseek": {
      "base_url": "https://api.deepseek.com",
      "protocol": "openai",
      "api_key_env": "DEEPSEEK_API_KEY"
    }
  },
  "active_profile": "mimo-default",
  "profiles": {
    "mimo-default": {
      "description": "MiMo 全家桶",
      "vision": { "provider": "mimo", "model": "mimo-v2.5" },
      "text": { "provider": "mimo", "model": "mimo-v2.5-pro" }
    },
    "cross-provider": {
      "description": "GPT 视觉 + DeepSeek 文本",
      "vision": { "provider": "mimo", "model": "gpt-5.4-medium" },
      "text": { "provider": "deepseek", "model": "deepseek-v4-pro" }
    }
  }
}
```

### 协议支持

| 协议 | 认证方式 | 端点 |
|------|---------|------|
| OpenAI | `Authorization: Bearer` | `/v1/chat/completions` |
| Anthropic | `x-api-key` | `/v1/messages` |

## 文件结构

```
├── config.json         # 配置文件（Provider / Profile）
├── mimo_tool.py        # 命令行工具
├── app.py              # Web 服务端（Flask）
├── desktop.py          # 桌面应用入口（pywebview）
├── requirements.txt    # Python 依赖
├── setup.bat           # 一键安装脚本
├── use.bat             # 命令行快捷方式
└── 启动管理器.bat       # 桌面应用快捷方式
```

## 依赖

- Python 3.10+
- Flask
- PyMuPDF
- PyPDF2
- Pillow
- pywebview
- openai
