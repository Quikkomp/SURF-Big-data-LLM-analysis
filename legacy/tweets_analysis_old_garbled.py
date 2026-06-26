import csv
import json
import time
import requests
import os
from tqdm import tqdm
from concurrent.futures import ThreadPoolExecutor, as_completed

# ========== 1. Ollama 配置（需确认模型名） ==========
OLLAMA_HOST = 'http://localhost:11434'          # Ollama 服务地址（默认无需改）
MODEL_NAME = 'deepseek-r1:8b'                  # 你的 Ollama 模型名（必须与已下载模型一致）
# ===================================================

# ========== 2. RAGFlow 配置（需手动替换！） ==========
RAGFLOW_ADDRESS = "http://localhost:80"       # 你的 RAGFlow 服务地址（如 http://192.168.1.XXX:7860）
RAGFLOW_CHAT_ID = "your_chat_id"               # RAGFlow 中创建的聊天 ID（在 RAGFlow 界面获取）
RAGFLOW_API_KEY = "your_api_key"               # RAGFlow 的 API Key（在 RAGFlow 用户设置/API 管理处获取）
RAGFLOW_MODEL = "deepseek-r1:8b"               # RAGFlow 中使用的模型名（若无需指定，可留空或删除该字段）
# ===================================================

# ========== 3. 文件路径与通用配置（可选调整） ==========
INPUT_CSV = 'tweets/2025-06-29_15-09-22_tweets_1-100.csv'  # CSV 文件路径（默认无需改）
OUTPUT_JSON = 'tweet_analysis_results.json'    # 分析结果保存路径（默认无需改）
REPORT_FILE = 'sentiment_report.json'          # 汇总报告保存路径（默认无需改）
BATCH_SIZE = 100                                 # 分批保存进度的批次大小（默认无需改）
MAX_WORKERS = 2                                # 并行线程数（默认无需改）
TEST_MODE = True                               # 测试模式（True=仅分析前5条，False=分析全部）
# ===================================================





def check_ollama_connection():
    """检查 Ollama 服务连接性 + 获取可用模型"""
    try:
        response = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=5)
        if response.status_code == 200:
            data = response.json()
            return [model['name'] for model in data.get('models', [])]
        print(f"Ollama 服务异常: HTTP {response.status_code}")
        return []
    except Exception as e:
        print(f"Ollama 连接错误: {str(e)}")
        print("请确认 Ollama 服务已启动（运行 'ollama serve'）")
        return []


def select_model(available_models):
    """自动选择可用的 Ollama 模型"""
    target_model = MODEL_NAME
    if target_model in available_models:
        return target_model
    # 若指定模型不存在，优先选择含 "deepseek" 的模型
    for model in available_models:
        if 'deepseek' in model.lower():
            return model
    # 最后选择第一个可用模型
    return available_models[0] if available_models else None


def rag_retrieve(query: str, top_k: int = 3) -> list:
    """从 RAGFlow 检索知识（使用 OpenAI 兼容 API）"""
    # 构造 RAGFlow 请求 URL
    url = f"{RAGFLOW_ADDRESS}/api/v1/chats_openai/{RAGFLOW_CHAT_ID}/chat/completions"
    # 请求头（必须包含 API Key 认证）
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {RAGFLOW_API_KEY}"
    }
    # 请求体（模拟 OpenAI ChatCompletion 格式）
    messages = [
        {"role": "user", "content": f"请基于你的知识库，返回与「{query}」相关的 top {top_k} 知识片段（每行一个）"}
    ]
    payload = {
        "model": RAGFLOW_MODEL,  # 若 RAGFlow 无需指定模型，可删除此行为空字符串
        "messages": messages,
        "stream": False  # 关闭流模式，便于解析
    }
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=15)
        response.raise_for_status()  # 检查 HTTP 状态码
        response_json = response.json()
        # 解析 RAGFlow 返回的知识片段（假设返回多行文本，每行一个片段）
        content = response_json.get("choices", [{}])[0].get("message", {}).get("content", "")
        knowledge = [line.strip() for line in content.splitlines() if line.strip()]
        return knowledge[:top_k]  # 取前 top_k 个有效片段
    except Exception as e:
        print(f"RAG 检索失败: {str(e)} - 继续仅用推文内容分析")
        return []


def build_enhanced_prompt(tweet: str) -> str:
    """构建整合 RAG 知识的提示词"""
    knowledge = rag_retrieve(tweet, top_k=3)  # 调用 RAGFlow 检索
    context = "\n".join([f"- {item}" for item in knowledge]) if knowledge else "无相关背景知识"
    return f"""
### 背景知识（来自 RAGFlow）:
{context}

### 待分析推文:
"{tweet}"

### 分析要求:
1. 情感分类（仅输出：支持/反对/中立）
2. 主要原因（20 字内）
3. 关联政策领域（移民/经济/外交/军事/社会/其他）
4. 输出 JSON 格式：{{"sentiment": "", "reason": "", "policy_area": ""}}
"""


def analyze_tweet(tweet: str, max_retries: int = 3) -> dict:
    """分析单条推文（带重试机制）"""
    prompt = build_enhanced_prompt(tweet)
    for attempt in range(max_retries):
        try:
            # 调用 Ollama 生成分析结果
            response = requests.post(
                f"{OLLAMA_HOST}/api/generate",
                json={
                    "model": MODEL_NAME,
                    "prompt": prompt,
                    "format": "json",
                    "options": {"temperature": 0.2, "num_ctx": 4096}
                },
                timeout=60
            )
            response.raise_for_status()  # 检查 HTTP 状态码
            full_response = ""
            # 流式响应拼接（Ollama 默认流式返回）
            for line in response.iter_lines():
                if line:
                    chunk = json.loads(line)
                    full_response += chunk.get("response", "")
            # 提取 JSON 结果
            json_start = full_response.find('{')
            json_end = full_response.rfind('}') + 1
            if json_start != -1 and json_end != 0:
                result = json.loads(full_response[json_start:json_end])
                return {
                    'tweet': tweet,
                    'sentiment': result.get('sentiment', 'error'),
                    'reason': result.get('reason', ''),
                    'policy_area': result.get('policy_area', '其他')
                }
        except Exception as e:
            print(f"分析失败（尝试 {attempt+1}/{max_retries}）: {str(e)}")
            time.sleep(2)  # 重试间隔
    # 多次重试失败后返回默认错误
    return {
        'tweet': tweet,
        'sentiment': 'error',
        'reason': '分析失败',
        'policy_area': '其他'
    }


def process_tweets(tweets: list) -> list:
    """并行处理推文分析（带进度保存）"""
    results = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(analyze_tweet, tweet): tweet for tweet in tweets}
        for future in tqdm(as_completed(futures), total=len(tweets), desc="分析进度"):
            results.append(future.result())
            # 分批保存进度（防止意外中断丢失数据）
            if len(results) % BATCH_SIZE == 0:
                with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
                    json.dump(results, f, indent=2, ensure_ascii=False)
    return results


def generate_report(results: list) -> dict:
    """生成情感/政策领域汇总报告"""
    sentiment_dist = {'支持': 0, '反对': 0, '中立': 0, 'error': 0}
    policy_areas = {}
    for res in results:
        sentiment = res['sentiment']
        sentiment_dist[sentiment] = sentiment_dist.get(sentiment, 0) + 1
        area = res['policy_area']
        policy_areas[area] = policy_areas.get(area, 0) + 1
    return {
        "total_tweets": len(results),
        "sentiment_distribution": sentiment_dist,
        "policy_areas_distribution": policy_areas
    }


def main():
    global MODEL_NAME
    print(f"正在加载数据: {INPUT_CSV}")
    # 读取 CSV 文件
    try:
        with open(INPUT_CSV, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            tweets = [row['Content'][:280] for row in reader if 'Content' in row]
        print(f"成功加载 {len(tweets)} 条推文")
    except Exception as e:
        print(f"文件读取失败: {str(e)}")
        return

    # 检查 Ollama 服务 + 选择模型
    print("检查 Ollama 服务...")
    available_models = check_ollama_connection()
    if not available_models:
        print("错误: 未检测到可用 Ollama 模型")
        return
    MODEL_NAME = select_model(available_models)
    print(f"✔ 使用模型: {MODEL_NAME}")

    # 检查 RAGFlow 服务（可选）
    print("检查 RAGFlow 服务...")
    try:
        test_response = requests.get(f"{RAGFLOW_ADDRESS}/health", timeout=5)
        if test_response.status_code == 200:
            print("✔ RAGFlow 服务已启动")
        else:
            print(f"⚠ RAGFlow 服务状态异常: HTTP {test_response.status_code}")
    except Exception as e:
        print(f"⚠ 无法连接 RAGFlow 服务: {str(e)}")
        print("将继续运行，但 RAG 增强功能可能不可用")

    # 测试模式：仅分析前 5 条（正式运行请设为 False）
    if TEST_MODE:
        tweets = tweets[:50]
        print(f"测试模式: 只分析前 {len(tweets)} 条推文")

    # 处理推文 + 保存结果
    results = process_tweets(tweets)
    with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    report = generate_report(results)
    with open(REPORT_FILE, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print("\n分析完成! 报告摘要:")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
