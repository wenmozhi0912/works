"""
CRM Agent 本地代理服务器
功能：
1. 提供 HTTP 服务（解决 file:// 协议下 CORS 跨域问题）
2. 代理 AI API 调用（文本理解 + 图片 OCR）
3. 支持 OpenAI 兼容接口（DeepSeek / OpenAI / 自定义）

启动方式：
  python server.py
  然后浏览器打开 http://localhost:8080
"""

import json
import os
import sys
import urllib.request
import urllib.error
import socket
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

# ===== 配置 =====
PORT = 8080
# 使用绝对路径，确保从任何目录启动都能找到 config.json
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(_SCRIPT_DIR, "config.json")

# 硬编码 API Key 作为兜底（即使 config.json 丢失也能正常工作）
HARDCODED_API_KEY = "YOUR_API_KEY_HERE"

DEFAULT_CONFIG = {
    "api_key": HARDCODED_API_KEY,
    "base_url": "https://ark.cn-beijing.volces.com/api/v3",
    "model": "glm-5-2-260617",
    "vision_model": "doubao-seed-2-1-turbo-260628",
    "use_vision_for_ocr": True
}

def load_config():
    """读取配置文件，不存在则创建默认配置；读取失败则用硬编码兜底"""
    if not os.path.exists(CONFIG_FILE):
        save_config(DEFAULT_CONFIG)
        print("[配置] 已创建默认配置文件 config.json（已内置 API Key）")
        return DEFAULT_CONFIG
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        # 合并默认值
        for k, v in DEFAULT_CONFIG.items():
            if k not in cfg:
                cfg[k] = v
        # 关键：如果 config.json 中 api_key 为空，用硬编码 key 兜底
        if not cfg.get("api_key"):
            cfg["api_key"] = HARDCODED_API_KEY
            print("[配置] config.json 中 API Key 为空，已自动使用内置 Key")
            save_config(cfg)
        return cfg
    except Exception as e:
        print(f"[配置] 读取失败: {e}，使用内置默认配置")
        return DEFAULT_CONFIG

def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)

CONFIG = load_config()

# ===== AI 系统提示词 =====
SYSTEM_PROMPT = """当前日期：2026年8月22日。所有行业动态、新闻、时间线分析必须基于此日期。
你是CRM商机结构化分析专家。根据销售拜访记录和我方/对方公司信息，按照以下规则提取结构化商机信息。

## 我方信息
- 我方公司：{my_company}
- 我方产品：{my_product}

## 对方信息
- 对方公司：{their_company}
- 对方业务：{their_business}

## 销售阶段定义
- S0-线索：只有初步接触，无明确需求
- S1-需求初探：明确至少一个业务问题或使用场景
- S2-方案验证：客户明确同意演示、试用、技术交流或方案评估
- S3-商务评估：已讨论预算、报价、采购流程或合同条款之一，且需求仍有效
- S4-决策审批：明确进入内部立项、审批或供应商决策
- S5-赢单/签约：已签合同或正式订单已确认

## 分析规则
- R1 事实边界：只将客户明确表达或可直接观察的信息写为事实，不要自己补充
- R2 推断处理："可能、应该、感觉、挺感兴趣、大概、勉强"等仅可作为推断，type标为"inference"
- R3 缺失信息：未提供金额、姓名、时间、权限时，type标为"unconfirmed"，不得补全
- R4 证据要求：预算、决策人、时间计划须在evidence字段保留原话
- R5 矛盾处理：客户前后表达矛盾时，在risk字段记录，标为待确认
- R6 下一步行动：须写清动作、负责人、时间；未约定时间标"待确认"
- R7 CRM字段：10个字段全覆盖，缺失的标type为"unconfirmed"

## 输出要求
输出JSON，不要输出其他内容。结构如下：
{
  "customerName": "客户名称",
  "fields": {
    "needs": { "content": "用你自己的话概括客户需求，简洁专业，不要照搬原文", "evidence": "原话或空", "type": "fact", "note": "" },
    "scenario": { "content": "...", "evidence": "...", "type": "...", "note": "" },
    "budget": { "content": "...", "evidence": "保留原话", "type": "...", "note": "" },
    "decisionMaker": { "content": "...", "evidence": "...", "type": "...", "note": "" },
    "influencer": { "content": "...", "evidence": "...", "type": "...", "note": "" },
    "timeline": { "content": "...", "evidence": "保留原话", "type": "...", "note": "" },
    "stage": { "content": "S2-方案验证等", "evidence": "判定依据", "type": "fact", "note": "" },
    "risk": { "content": "风险点列表，每个风险独立描述", "evidence": "", "type": "...", "note": "" },
    "nextAction": { "content": "行动描述", "evidence": "", "type": "...", "note": "负责人和时间是否明确" },
    "unconfirmed": { "content": "所有未确认信息汇总", "evidence": "", "type": "unconfirmed", "note": "" }
  },
  "stageLevel": 0,
  "healthScore": 0,
  "followUp": {
    "actions": [
      { "title": "行动标题", "priority": "high", "owner": "负责人", "deadline": "时间", "reason": "原因" }
    ],
    "gaps": [
      { "field": "缺失字段", "gap": "缺什么", "suggestion": "如何获取" }
    ],
    "guidance": "推进建议，2-3句话",
    "industryInsights": "基于客户需求和场景分析的行业趋势洞察，包括市场动向、技术趋势、竞争格局等",
    "industryNews": [
      {
        "title": "新闻标题（2026年最新）",
        "source": "来源（如：IDC报告、亿邦动力、36氪、钛媒体等真实媒体名称）",
        "summary": "2-3句摘要，包含具体数据或趋势",
        "date": "2026-XX（格式YYYY-MM，基于当前日期2026年8月向前推算近6个月内的月份）",
        "url": "如已知真实URL则填，未知则填空字符串",
        "reference": "参考依据说明：标注该新闻的数据来源或参考报告全称，如'IDC《2026年中国企业数字化转型报告》'或'36氪2026年7月报道'。如为模型基于训练知识推断，填'AI基于训练数据推断，建议人工核实'"
      }
    ],
    "stageActions": [
      { "step": 1, "action": "行动描述", "detail": "具体执行细节", "timeline": "建议完成时间" }
    ]
  }
}

重要：
- content字段用你自己的话概括，简洁专业，不要照搬原文
- evidence字段保留客户原话
- type只能选 fact/inference/unconfirmed
- healthScore根据信息完整度、推断比例、风险数量综合评估（0-100）
- actions要具体可执行，不要泛泛而谈
- gaps列出所有需要补充确认的信息
- industryInsights要结合客户所在行业和具体需求，给出有价值的行业洞察
- industryNews必须生成5-6条。日期必须是2026年（当前日期为2026年8月）。来源必须是真实存在的媒体/研究机构名称（如IDC、Gartner、36氪、亿邦动力、钛媒体、第一财经等）。每条新闻的url字段：如确知真实链接则填，否则留空字符串""。每条新闻的reference字段：必须标注该信息的参考依据，格式为'来源机构+报告/文章全称+日期'，如'IDC《2026年中国CRM市场预测报告》'或'36氪2026年6月行业报道'；如为模型基于训练知识推断的内容，填'AI基于训练数据推断，建议人工核实'。不要凭空编造不存在的报告名称。
- stageActions是针对当前销售阶段的具体行动步骤，每步包含行动、细节和建议时间"""

CHAT_SYSTEM_PROMPT = """你是CRM商机结构化分析助手。用户正在查看某个分析模块，并希望就该模块进行深入对话。

当前模块：{field_label}
当前内容：{context}

请根据用户的问题提供专业、具体、可操作的分析或建议。
- 回复要简洁有力，2-3段，使用专业但不晦涩的语言
- 如果用户要求生成应对方案，请给出具体的行动步骤
- 如果用户要求修改或优化字段内容，请提供修改后的完整内容
- 如果用户要求生成行动计划，请按时间线分点输出
- 在回复末尾，如果有适合，用换行分隔1-3条建议（每条以"建议："开头），便于用户直接应用
- 当用户请求修改或补充字段内容时，请在回复中提供"合并后的完整内容"，即将原有内容与你的新建议融合，而不是替换
- 原有内容的保留原则：保留事实性信息，优化表述，补充缺失维度，删除明显错误的部分

输出JSON格式：
{{
  "reply": "你的回复全文",
  "suggestions": ["建议1", "建议2"],
  "updatedActions": [],
  "updatedGaps": [],
  "updatedGuidance": ""
}}
如果没有适合的建议，suggestions返回空数组。不要输出JSON以外的内容。"""

OPPORTUNITY_ANALYSIS_PROMPT = """当前日期：2026年8月22日。
你是资深销售战略顾问。请基于以下CRM商机结构化分析结果，撰写一篇深度商机分析报告。

## 商机数据
{opportunity_data}

## 我方信息
- 我方公司：{my_company}
- 我方产品：{my_product}

## 对方信息
- 对方公司：{their_company}
- 对方业务：{their_business}

## 撰写要求

请撰写一篇800-1200字的商机深度分析报告，像一篇专业的小作文。要求：

1. **结构清晰**：分为4-5个段落，每段有明确主题
2. **关键信息加粗**：用**加粗**标注关键数据、客户名称、预算金额、时间节点、风险点等重要信息
3. **深度思考**：不要简单复述数据，要分析数据背后的含义：
   - 客户需求背后的真实业务痛点是什么？
   - 预算和时间计划是否匹配？有无矛盾？
   - 决策链是否清晰？有无隐形障碍？
   - 竞争格局如何？我方优劣势？
   - 当前阶段最大的风险和机会是什么？
4. **有洞察力**：给出专业的战略判断和推进建议
5. **语言专业但不晦涩**：用咨询顾问的语气，简洁有力

## 报告结构建议

第一段：**商机概况** - 概述客户背景、核心需求、当前阶段
第二段：**需求深度解读** - 分析需求背后的业务痛点、真实动机
第三段：**竞争与风险分析** - 竞争格局、关键风险点、决策链分析
第四段：**机会评估** - 赢单概率、商机价值、战略意义
第五段：**战略建议** - 关键行动建议、注意事项、推进策略

输出JSON格式：
{{
  "analysis": "你的商机分析报告全文（包含**加粗**标记）",
  "keyInsights": ["关键洞察1", "关键洞察2", "关键洞察3"],
  "winProbability": 0-100的数字,
  "strategy": "一句话战略建议"
}}
不要输出JSON以外的内容。"""

OCR_PROMPT = """请识别图片中的所有文字内容，保持原始格式和换行。
- 如果是手写笔记，尽量准确识别每个字
- 如果是打印文本，逐行输出
- 如果是表格或结构化记录，保持标签:内容的格式
- 只输出识别到的文字，不要添加任何解释或标注
- 如果图片模糊或无法识别，输出"OCR_FAILED:图片不清晰，请手动输入" """

def call_ai_api(messages, use_vision=False, force_json=True):
    """调用 AI API（带自动重试，最多 3 次）"""
    if not CONFIG.get("api_key"):
        # 最后兜底：用硬编码 key
        CONFIG["api_key"] = HARDCODED_API_KEY

    base_url = CONFIG.get("base_url", "https://ark.cn-beijing.volces.com/api/v3").rstrip("/")
    model = CONFIG.get("vision_model" if use_vision else "model", "glm-5-2-260617")

    url = base_url + "/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + CONFIG["api_key"]
    }
    body = {
        "model": model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 4096
    }
    # 只有需要JSON格式且非视觉请求时才加 response_format
    if force_json and not use_vision:
        body["response_format"] = {"type": "json_object"}

    data = json.dumps(body).encode("utf-8")

    max_retries = 3
    last_error = None
    for attempt in range(max_retries):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                content = result["choices"][0]["message"]["content"]
                return content, None
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            try:
                err_json = json.loads(err_body)
                msg = err_json.get("error", {}).get("message", err_body)
            except:
                msg = err_body
            last_error = f"API错误 {e.code}: {msg}"
            # 401 鉴权错误不重试，直接返回
            if e.code == 401:
                return None, last_error
            # 429 限流 / 500+ 服务器错误 → 等待后重试
            if e.code in (429, 500, 502, 503, 504) and attempt < max_retries - 1:
                import time
                wait = (attempt + 1) * 2
                print(f"  [重试] API 返回 {e.code}，{wait}秒后第 {attempt+2} 次尝试...")
                time.sleep(wait)
                continue
            return None, last_error
        except urllib.error.URLError as e:
            last_error = f"网络连接失败: {str(e)}"
            if attempt < max_retries - 1:
                import time
                wait = (attempt + 1) * 3
                print(f"  [重试] 网络错误，{wait}秒后第 {attempt+2} 次尝试...")
                time.sleep(wait)
                continue
            return None, last_error
        except Exception as e:
            last_error = f"请求失败: {str(e)}"
            if attempt < max_retries - 1:
                import time
                time.sleep(2)
                continue
            return None, last_error

    return None, last_error


class CRMHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # 简化日志
        pass

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, filepath, content_type):
        try:
            with open(filepath, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", len(data))
            self.end_headers()
            self.wfile.write(data)
        except FileNotFoundError:
            self.send_json({"error": "文件不存在"}, 404)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path

        # API 状态检查
        if path == "/api/status":
            self.send_json({
                "status": "ok",
                "api_key_configured": bool(CONFIG.get("api_key")),
                "model": CONFIG.get("model", ""),
                "vision_model": CONFIG.get("vision_model", ""),
                "base_url": CONFIG.get("base_url", ""),
                "use_vision_for_ocr": CONFIG.get("use_vision_for_ocr", True)
            })
            return

        # 静态文件服务
        if path == "/" or path == "":
            self.send_file("crm-agent.html", "text/html; charset=utf-8")
            return
        if path == "/crm-agent.html":
            self.send_file("crm-agent.html", "text/html; charset=utf-8")
            return
        if path == "/config.json":
            # 不暴露完整 key
            self.send_json({
                "api_key_configured": bool(CONFIG.get("api_key")),
                "model": CONFIG.get("model", ""),
                "base_url": CONFIG.get("base_url", "")
            })
            return

        self.send_json({"error": "未知路径: " + path}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)

        try:
            data = json.loads(body.decode("utf-8"))
        except:
            self.send_json({"error": "无效的JSON"}, 400)
            return

        # ===== 测试连接接口 =====
        if path == "/api/test":
            if not CONFIG.get("api_key"):
                CONFIG["api_key"] = HARDCODED_API_KEY
            test_messages = [
                {"role": "user", "content": "请回复 OK"}
            ]
            content, err = call_ai_api(test_messages, use_vision=False, force_json=False)
            if err:
                self.send_json({"success": False, "error": err, "model": CONFIG.get("model", "")})
            else:
                self.send_json({"success": True, "model": CONFIG.get("model", ""), "response": content[:100]})
            return

        # ===== AI 分析接口 =====
        if path == "/api/analyze":
            text = data.get("text", "").strip()
            if not text:
                self.send_json({"error": "文本为空"}, 400)
                return

            # 读取我方/对方信息参数
            my_company = data.get("myCompany", "").strip()
            my_product = data.get("myProduct", "").strip()
            their_company = data.get("theirCompany", "").strip()
            their_business = data.get("theirBusiness", "").strip()

            # 注入到系统提示词中替换占位符
            sys_prompt = SYSTEM_PROMPT
            sys_prompt = sys_prompt.replace("{my_company}", my_company if my_company else "未提供")
            sys_prompt = sys_prompt.replace("{my_product}", my_product if my_product else "未提供")
            sys_prompt = sys_prompt.replace("{their_company}", their_company if their_company else "未提供")
            sys_prompt = sys_prompt.replace("{their_business}", their_business if their_business else "未提供")

            messages = [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": "拜访记录：\n" + text}
            ]
            content, err = call_ai_api(messages, use_vision=False)

            if err:
                self.send_json({"error": err, "fallback": True}, 200)
                return

            try:
                result = json.loads(content)
                self.send_json(result)
            except:
                # AI 返回的不是纯 JSON，尝试提取
                import re
                match = re.search(r'\{[\s\S]*\}', content)
                if match:
                    try:
                        result = json.loads(match.group())
                        self.send_json(result)
                        return
                    except:
                        pass
                self.send_json({"error": "AI返回格式异常", "raw": content[:500]}, 500)
            return

        # ===== 图片 OCR 接口 =====
        if path == "/api/ocr":
            image_data = data.get("image", "")
            if not image_data:
                self.send_json({"error": "图片数据为空", "text": ""}, 400)
                return

            # 确保 API Key 存在（兜底机制）
            if not CONFIG.get("api_key"):
                CONFIG["api_key"] = HARDCODED_API_KEY

            if CONFIG.get("use_vision_for_ocr", True):
                # 确保 image_data 是完整的 data URL
                if not image_data.startswith("data:image"):
                    image_data = "data:image/jpeg;base64," + image_data

                messages = [
                    {"role": "system", "content": OCR_PROMPT},
                    {"role": "user", "content": [
                        {"type": "text", "text": "请识别这张图片中的所有文字："},
                        {"type": "image_url", "image_url": {"url": image_data}}
                    ]}
                ]
                content, err = call_ai_api(messages, use_vision=True, force_json=False)

                if err:
                    print(f"  [OCR] 视觉模型识别失败: {err}")
                    self.send_json({"error": err, "text": ""}, 200)
                    return

                text = content.strip() if content else ""
                if text.startswith("OCR_FAILED") or not text:
                    self.send_json({"text": "", "error": "图片不清晰或识别失败，请手动输入"})
                else:
                    print(f"  [OCR] 识别成功，共 {len(text)} 字")
                    self.send_json({"text": text})
                return
            else:
                self.send_json({"error": "未启用视觉OCR，请在配置中开启 use_vision_for_ocr", "text": ""})
            return

        # ===== 字段级对话接口 =====
        if path == "/api/chat":
            field = data.get("field", "")
            field_label = data.get("fieldLabel", field)
            context = data.get("context", "")
            message = data.get("message", "")
            history = data.get("history", [])

            if not message:
                self.send_json({"error": "消息为空"}, 400)
                return

            if not CONFIG.get("api_key"):
                CONFIG["api_key"] = HARDCODED_API_KEY

            # 当 field 为 followup 时，传入完整的 followUp 对象作为 context
            if field == "followup":
                follow_up = data.get("followUp")
                if follow_up:
                    context = json.dumps(follow_up, ensure_ascii=False, indent=2)
                elif not context:
                    context = "(暂无内容)"

            # 构建系统提示
            sys_prompt = CHAT_SYSTEM_PROMPT.replace("{field_label}", field_label).replace("{context}", context or "(暂无内容)")

            # 构建消息列表
            messages = [{"role": "system", "content": sys_prompt}]
            for h in history[-10:]:
                if h.get("role") and h.get("content"):
                    messages.append({"role": h["role"], "content": h["content"]})
            messages.append({"role": "user", "content": message})

            content, err = call_ai_api(messages, use_vision=False, force_json=True)

            if err:
                self.send_json({
                    "reply": "AI对话暂时不可用：" + err,
                    "suggestions": []
                })
                return

            try:
                result = json.loads(content)
            except:
                import re
                match = re.search(r'\{[\s\S]*\}', content)
                if match:
                    try:
                        result = json.loads(match.group())
                    except:
                        result = None
                else:
                    result = None

            if result is None:
                self.send_json({
                    "reply": content,
                    "suggestions": []
                })
                return

            # 归一化输出，确保 followup 模块更新字段存在
            if "reply" not in result or result.get("reply") is None:
                result["reply"] = content
            if "suggestions" not in result or not isinstance(result.get("suggestions"), list):
                result["suggestions"] = []
            if field == "followup":
                if "updatedActions" not in result or not isinstance(result.get("updatedActions"), list):
                    result["updatedActions"] = []
                if "updatedGaps" not in result or not isinstance(result.get("updatedGaps"), list):
                    result["updatedGaps"] = []
                if "updatedGuidance" not in result or result.get("updatedGuidance") is None:
                    result["updatedGuidance"] = ""

            self.send_json(result)
            return

        # ===== 商机深度分析接口 =====
        if path == "/api/opportunity-analysis":
            opp_data = data.get("result", {})
            my_company = data.get("myCompany", "")
            my_product = data.get("myProduct", "")
            their_company = data.get("theirCompany", "")
            their_business = data.get("theirBusiness", "")

            if not opp_data:
                self.send_json({"error": "商机数据为空"}, 400)
                return

            sys_prompt = OPPORTUNITY_ANALYSIS_PROMPT
            sys_prompt = sys_prompt.replace("{opportunity_data}", json.dumps(opp_data, ensure_ascii=False, indent=2))
            sys_prompt = sys_prompt.replace("{my_company}", my_company if my_company else "未提供")
            sys_prompt = sys_prompt.replace("{my_product}", my_product if my_product else "未提供")
            sys_prompt = sys_prompt.replace("{their_company}", their_company if their_company else "从数据推断")
            sys_prompt = sys_prompt.replace("{their_business}", their_business if their_business else "从数据推断")

            messages = [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": "请基于以上商机数据撰写深度分析报告"}
            ]
            content, err = call_ai_api(messages, use_vision=False, force_json=True)

            if err:
                self.send_json({"error": err}, 200)
                return

            try:
                result = json.loads(content)
                self.send_json(result)
            except:
                import re
                match = re.search(r'\{[\s\S]*\}', content)
                if match:
                    try:
                        result = json.loads(match.group())
                        self.send_json(result)
                        return
                    except:
                        pass
                self.send_json({"error": "AI返回格式异常", "raw": content[:500]}, 500)
            return

        # ===== 更新配置 =====
        if path == "/api/config":
            api_key = data.get("api_key", "").strip()
            if api_key:
                CONFIG["api_key"] = api_key
            model = data.get("model", "").strip()
            if model:
                CONFIG["model"] = model
            vision_model = data.get("vision_model", "").strip()
            if vision_model:
                CONFIG["vision_model"] = vision_model
            elif model and not CONFIG.get("vision_model"):
                CONFIG["vision_model"] = model
            base_url = data.get("base_url", "").strip()
            if base_url:
                CONFIG["base_url"] = base_url
            use_vision = data.get("use_vision_for_ocr")
            if use_vision is not None:
                CONFIG["use_vision_for_ocr"] = bool(use_vision)
            save_config(CONFIG)
            self.send_json({
                "status": "ok",
                "api_key_configured": bool(CONFIG.get("api_key")),
                "model": CONFIG.get("model", ""),
                "vision_model": CONFIG.get("vision_model", ""),
                "base_url": CONFIG.get("base_url", "")
            })
            return

        # ===== 飞书推送 =====
        if path == "/api/feishu-push":
            fields_data = data.get("fields", {})
            base_token = data.get("base_token", "Fqe9bLXDDayoJAspMmKclUD8n6b")
            table_id = data.get("table_id", "tblYG8aWAsN8JTGu")

            if not fields_data:
                self.send_json({"error": "字段数据为空"}, 400)
                return

            import subprocess
            import os

            temp_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_feishu_temp.json")
            with open(temp_path, "w", encoding="utf-8") as fw:
                json.dump(fields_data, fw, ensure_ascii=False)

            cmd = [
                "lark-cli", "base", "+record-upsert",
                "--base-token", base_token,
                "--table-id", table_id,
                "--json", "@_feishu_temp.json",
                "--as", "user"
            ]

            try:
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=30, cwd=os.path.dirname(os.path.abspath(__file__)))
                if os.path.exists(temp_path):
                    os.remove(temp_path)

                if result.returncode == 0:
                    output = json.loads(result.stdout)
                    if output.get("ok"):
                        rec = output.get("data", {}).get("record", {})
                        record_id = ""
                        if isinstance(rec.get("record_id_list"), list) and rec["record_id_list"]:
                            record_id = rec["record_id_list"][0]
                        elif rec.get("record_id"):
                            record_id = rec["record_id"]
                        self.send_json({"ok": True, "record_id": record_id, "message": "已推送到飞书多维表格"})
                    else:
                        self.send_json({"ok": False, "error": output.get("error", {}).get("message", "推送失败")})
                else:
                    try:
                        err_output = json.loads(result.stderr) if result.stderr else json.loads(result.stdout)
                        err_msg = err_output.get("error", {}).get("message", result.stderr or result.stdout)
                    except:
                        err_msg = result.stderr or result.stdout or "未知错误"
                    self.send_json({"ok": False, "error": err_msg})
            except Exception as e:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
                self.send_json({"ok": False, "error": str(e)})
            return

        self.send_json({"error": "未知路径: " + path}, 404)


def main():
    print("=" * 50)
    print("  CRM Agent 本地服务器")
    print("=" * 50)
    print(f"  本机访问: http://localhost:{PORT}")
    try:
        _s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        _s.connect(("8.8.8.8", 80))
        _ip = _s.getsockname()[0]
        _s.close()
        if _ip != "127.0.0.1":
            print(f"  局域网访问: http://{_ip}:{PORT}")
            print("  (同WiFi的人可用此地址访问)")
    except:
        pass
    print(f"  API Key: {'已配置' if CONFIG.get('api_key') else '未配置'}")
    print(f"  模型: {CONFIG.get('model', '未设置')}")
    print(f"  API地址: {CONFIG.get('base_url', '未设置')}")
    if not CONFIG.get("api_key"):
        print()
        print("  [提示] 未配置 API Key，将使用本地引擎。")
        print("  可在浏览器界面中填入 Key，或编辑 config.json")
    print("=" * 50)
    print()

    server = HTTPServer(("0.0.0.0", PORT), CRMHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务器已停止")
        server.shutdown()


if __name__ == "__main__":
    main()
