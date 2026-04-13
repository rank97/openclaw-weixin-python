# 微信通知机器人 (Python 版)

本项目基于腾讯 iLink 协议（从 `@tencent-weixin/openclaw-weixin` 逆向分析而来），旨在通过微信个人号发送自动化通知。

## 🚀 快速开始

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 运行并扫码登录
```bash
python main.py
```
- 运行后会控制台会输出一个 URL，在浏览器打开并用微信扫码。
- 手机确认后，程序会自动获取 `token` 和 `user_id`。
- 程序会尝试给自己发送一条测试消息。

### 3. 作为库调用 (通知功能)
登录成功后，你会得到一个 `token`。只要你不主动解绑或退出，这个 Token 是长效的。

```python
from main import WeixinBotClient

# 使用之前保存的 token 和 user_id
bot = WeixinBotClient(token="YOUR_SAVED_TOKEN", user_id="YOUR_USER_ID")

# 发送通知
bot.send_text("服务器状态异常，请检查！")
```

## 🛠 技术细节
- **iLink-App-Id**: `bot`
- **iLink-App-ClientVersion**: `131336` (2.1.8)
- **原理**: 模拟 iLink 协议将个人号转化为 Bot，通过 `sendmessage` 接口下发指令。

## 📊 技术对比 (TypeScript vs Python)

本项目参考原始协议逻辑，在 Python 环境下实现了核心功能。下表列出了两者的实现差异：

| 特性 | TypeScript 源码 (`openclaw-weixin`) | Python 实现 (`weixin-notification-python`) |
| :--- | :--- | :--- |
| **网络库** | Node.js 原生 / 自研 API 封装 | **HTTPX** 库 |
| **日志系统** | 结构化 Logger (winston 风格) | **Loguru** 库 (文本格式 / Event Hooks) |
| **ID 生成** | `openclaw-weixin:{ts}-{hex8}` | `m-{hex8}` 或 `p-{hex8}` |
| **长轮询** | 内部消息队列调度 | 基于 `get_updates_buf` 的循环请求 |
| **依赖项** | 完整插件系统与 CDN 处理 | 核心功能依赖 (httpx, loguru, qrcode) |
| **配置管理** | 强类型 Config Schema | JSON 文件管理 |
| **X-WECHAT-UIN** | `Base64(String(RandomUint32))` | `Base64(String(Random32Bit))` |
| **超时策略** | 分级超时 (10s/15s/35s) | 统一配置 / 55s 长连接超时 |

### 实现细节说明
- **Header 差异**：源码包含可选的 `SKRouteTag` Header；Python 版目前仅包含核心鉴权 Header。
- **版本同步**：源码通过 `package.json` 自动定义 `channel_version`；Python 版在 `config.json` 中手动定义。
- **审计记录**：源码通过拦截器实现日志脱敏（`redactBody`）；Python 版通过 HTTPX 钩子记录原始报文。
- **路径处理**：源码显式处理 Base URL 末尾斜杠；Python 版遵循 `httpx.Client` 的路径拼接规则。

## ⚠️ 注意事项
- 本程序仅供学习交流，请勿用于发送垃圾信息或骚扰他人。
- 账号安全请自行负责，Token 泄露可能导致他人冒用身份发消息。
