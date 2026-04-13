import base64, random, time, json, os, uuid, httpx, sys, qrcode
from loguru import logger

# --- Loguru 配置 ---
def setup_logging(debug=False):
    logger.remove()  # 必须先执行，清除默认的 DEBUG 处理器
    log_level = "DEBUG" if debug else "INFO"
    logger.add(
        sys.stderr, 
        level=log_level, 
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <7}</level> | {message}",
        colorize=True
    )

# 立即初始化一次（默认 INFO），防止 Loguru 默认的 DEBUG 处理器干扰
setup_logging(debug=False)

class WeixinEventListener:
    CONFIG_FILE = "config.json"
    
    def __init__(self):
        self.config = {"base_url": "https://ilinkai.weixin.qq.com", "app_id": "bot", "client_version": "131336", "channel_version": "1.0.3"}
        self.updates_buf = ""
        # 初始化 HTTPX Client
        self.client = httpx.Client(
            base_url=self.config["base_url"],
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
                response.read()
                body = self._parse_body(response.content)
                logger.debug(f"📥 {response.status_code} | Body: {body}")
            except Exception as e:
                logger.warning(f"⚠️ 日志读取异常: {e}")

    def _parse_body(self, content):
        if not content: return None
        try: return json.loads(content.decode())
        except: return content.decode(errors='ignore')

    def load_config(self):
        """读取配置"""
        if not os.path.exists(self.CONFIG_FILE):
            logger.warning("❌ 未找到 config.json，尝试初始化登录...")
            self.login()
        try:
            with open(self.CONFIG_FILE, 'r', encoding='utf-8') as f:
                self.config.update(json.load(f))
                logger.info(f"✅ 已加载配置: {self.CONFIG_FILE}")
                self.client.base_url = self.config["base_url"]
        except Exception as e:
            logger.error(f"❌ 读取配置失败: {e}")
            exit(1)

    def save_config(self):
        """保存配置"""
        try:
            with open(self.CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, indent=4, ensure_ascii=False)
        except Exception as e:
            logger.error(f"⚠️ 保存配置失败: {e}")

    def login(self):
        """登录逻辑"""
        resp = self.client.get(f"/ilink/bot/get_bot_qrcode?bot_type=3", headers=self._get_hdrs(auth=False)).json()
        qr_key, qr_url = resp['qrcode'], resp['qrcode_img_content']
        print("请微信扫码登录：")
        qr = qrcode.QRCode()
        qr.add_data(qr_url)
        qr.print_ascii(invert=True)
        while True:
            data = self.client.get(f"/ilink/bot/get_qrcode_status?qrcode={qr_key}", headers=self._get_hdrs(auth=False), timeout=40).json()
            if data.get('status') == 'confirmed':
                self.config.update({"token": data.get('bot_token'), "user_id": data.get('ilink_user_id')})
                self.save_config()
                return logger.info("✅ 登录成功！")
            if data.get('status') == 'expired':
                logger.error("❌ 二维码过期，重新获取...")
                return self.login()
            time.sleep(2)

    def _get_hdrs(self, auth=True, blen=0):
        """生成通用 Header"""
        uin = base64.b64encode(str(random.getrandbits(32)).encode()).decode()
        h = {"iLink-App-Id": self.config["app_id"], "iLink-App-ClientVersion": self.config["client_version"], "X-WECHAT-UIN": uin, "AuthorizationType": "ilink_bot_token", "Content-Type": "application/json"}
        if auth and self.config.get("token"): h["Authorization"] = f"Bearer {self.config['token']}"
        if blen: h["Content-Length"] = str(blen)
        return h

    def fetch_updates(self):
        """获取新消息"""
        if not self.config.get("token"): self.login()
        payload = {"get_updates_buf": self.updates_buf, "base_info": {"channel_version": self.config["channel_version"]}}
        try:
            resp = self.client.post("/ilink/bot/getupdates", headers=self._get_hdrs(), json=payload, timeout=55)
            data = resp.json()
            
            # 处理 Token 失效
            if data.get('ret') in [3001, -100] or resp.status_code == 401:
                logger.warning(f"⚠️ 登录状态失效 (ret:{data.get('ret')})，尝试重新扫码...")
                self.login()
                return []

            if data.get('ret', 0) != 0:
                logger.warning(f"⚠️ 业务错误: {data.get('errmsg')}", ret=data.get('ret'))
                time.sleep(5)
                return []
            self.updates_buf = data.get('get_updates_buf', self.updates_buf)
            return data.get('msgs', [])
        except Exception as e:
            logger.error(f"🌐 网络波动: {e}")
            time.sleep(2)
            return []

    def handle_message(self, msg):
        """解析并回复"""
        uid, token = msg.get('from_user_id'), msg.get('context_token')
        text = next((i['text_item']['text'] for i in msg.get('item_list', []) if i.get('type') == 1), "")
        if not text: return
        
        logger.info(f"📩 收到消息: {text}", from_user=uid)
        reply = f"⏰ 现在时间: {time.strftime('%H:%M:%S')}" if "时间" in text else f"已收到消息: '{text}'"
        
        body = {"msg": {"to_user_id": uid, "client_id": f"p-{uuid.uuid4().hex[:8]}", "message_type": 2, "message_state": 2, "context_token": token, "item_list": [{"type": 1, "text_item": {"text": reply}}]}, "base_info": {"channel_version": self.config["channel_version"]}}
        
        try:
            raw = json.dumps(body, ensure_ascii=False).encode()
            res = self.client.post("/ilink/bot/sendmessage", headers=self._get_hdrs(blen=len(raw)), data=raw)
            if res.status_code == 200:
                logger.info(f"✨ 回复成功, 回复内容: {reply}")
            else:
                logger.error(f"❌ 回复失败: {res.status_code}")
        except Exception as e:
            logger.error(f"❌ 发送异常: {e}")

    def start(self):
        logger.info("🚀 监听服务已启动...")
        while True:
            msgs = self.fetch_updates()
            for m in (msgs or []):
                if m.get('message_type') != 2: self.handle_message(m)
            time.sleep(0.3)

if __name__ == "__main__":
    debug=False
    setup_logging(debug)
    try:
        WeixinEventListener().start()
    except KeyboardInterrupt:
        logger.info("👋 已停止。")