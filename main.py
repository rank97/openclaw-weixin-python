import base64, random, time, json, os, uuid, qrcode, httpx, sys
from loguru import logger

# --- Loguru 配置：简洁文本格式 ---
def setup_logging(debug=False):
    logger.remove()  # 必须先执行，清除默认的 DEBUG 处理器
    log_level = "DEBUG" if debug else "INFO"
    logger.add(
        sys.stderr, 
        level=log_level, 
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <7}</level> | {message}",
        colorize=True
    )

def setup_http_debug():
    """启用调试模式"""
    setup_logging(debug=True)

class WeixinBotClient:
    CONFIG_FILE = "config.json"

    def __init__(self):
        self.config = {"base_url": "https://ilinkai.weixin.qq.com", "app_id": "bot", "client_version": "131336", "channel_version": "1.0.3", "bot_type": "3"}
        
        # 使用 httpx.Client 并注册审计钩子
        self.client = httpx.Client(
            base_url=self.config["base_url"],
            headers=self._get_hdrs(),
            event_hooks={'request': [self._log_request], 'response': [self._log_response]}
        )
        self.load_config()

    def _log_request(self, request):
        if logger._core.min_level <= 10:
            body = self._parse_body(request.content)
            logger.debug(f"📤 {request.method} {request.url.path} | Body: {body}")

    def _log_response(self, response):
        if logger._core.min_level <= 10:
            try:
                response.read()  # 显式读取响应内容以便日志记录
                body = self._parse_body(response.content)
                logger.debug(f"📥 {response.status_code} | Body: {body}")
            except Exception as e:
                logger.warning(f"⚠️ 日志读取异常: {e}")

    def _parse_body(self, content):
        if not content: return None
        try: return json.loads(content.decode())
        except: return content.decode(errors='ignore')

    def load_config(self):
        """加载配置"""
        if os.path.exists(self.CONFIG_FILE):
            try:
                with open(self.CONFIG_FILE, 'r', encoding='utf-8') as f:
                    self.config.update(json.load(f))
                    logger.info(f"✅ 已加载配置: {self.CONFIG_FILE}")
                    # 更新 Client 的 Base URL (如果配置中有变)
                    self.client.base_url = self.config["base_url"]
            except Exception as e:
                logger.warning(f"⚠️ 配置加载失败: {e}")
        else:
            self.save_config()

    def save_config(self):
        """保存配置"""
        try:
            with open(self.CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, indent=4, ensure_ascii=False)
        except Exception as e:
            logger.error(f"⚠️ 保存配置失败: {e}")

    def _get_hdrs(self, auth=False, blen=0):
        """Header 生成"""
        uin = base64.b64encode(str(random.getrandbits(32)).encode()).decode()
        h = {"iLink-App-Id": self.config["app_id"], "iLink-App-ClientVersion": self.config["client_version"], "X-WECHAT-UIN": uin, "AuthorizationType": "ilink_bot_token", "Content-Type": "application/json"}
        if auth and self.config.get("token"): h["Authorization"] = f"Bearer {self.config['token']}"
        if blen: h["Content-Length"] = str(blen)
        return h

    def login(self):
        """登录流程"""
        resp = self.client.get(f"/ilink/bot/get_bot_qrcode?bot_type={self.config['bot_type']}", headers=self._get_hdrs()).json()
        qr_key, qr_url = resp['qrcode'], resp['qrcode_img_content']
        
        print("请微信扫码：")
        qr = qrcode.QRCode()
        qr.add_data(qr_url)
        qr.print_ascii(invert=True)
        
        logger.info("⏳ 等待扫码...")
        while True:
            data = self.client.get(f"/ilink/bot/get_qrcode_status?qrcode={qr_key}", headers=self._get_hdrs(), timeout=40).json()
            if data.get('status') == 'confirmed':
                self.config.update({"token": data.get('bot_token'), "user_id": data.get('ilink_user_id')})
                self.save_config()
                # 登录成功后重新加载配置，确保后续请求使用新 Token
                return logger.info("✅ 登录成功！")
            if data.get('status') == 'expired':
                logger.error("❌ 二维码过期，重试中...")
                return self.login()
            time.sleep(2)

    def send_text(self, text, retry=True):
        """发送文本"""
        if not self.config.get("token"):
            logger.warning("⚠️ Token 缺失，尝试重新登录...")
            self.login()
        
        body = {"msg": {"to_user_id": self.config["user_id"], "client_id": f"m-{uuid.uuid4().hex[:8]}", "message_type": 2, "message_state": 2, "item_list": [{"type": 1, "text_item": {"text": text}}]}, "base_info": {"channel_version": self.config["channel_version"]}}
        
        raw = json.dumps(body, ensure_ascii=False).encode()
        try:
            res = self.client.post("/ilink/bot/sendmessage", headers=self._get_hdrs(auth=True, blen=len(raw)), data=raw)
            data = res.json() if res.status_code == 200 else {}
            
            # 检查是否需要重新登录 (401 或特定的业务错误码)
            if res.status_code == 401 or data.get('ret') in [3001, -100]:
                if retry:
                    logger.warning(f"⚠️ 登录失效 (ret:{data.get('ret')})，正在重新扫码...")
                    self.login()
                    return self.send_text(text, retry=False) # 登录后重试一次
                else:
                    return logger.error("❌ 登录重试失败")

            if res.status_code == 200:
                logger.info("✨ 消息已送达")
            else:
                logger.error(f"❌ 发送失败: {res.status_code}")
        except Exception as e:
            logger.error(f"❌ 网络异常: {e}")

if __name__ == "__main__":
    debug=False
    # 立即初始化一次（默认 INFO），防止 Loguru 默认的 DEBUG 处理器干扰
    setup_logging(debug)
    bot = WeixinBotClient()
    if not bot.config.get("token"): bot.login()
    bot.send_text(f"通知测试\n时间: {time.strftime('%H:%M:%S')}")