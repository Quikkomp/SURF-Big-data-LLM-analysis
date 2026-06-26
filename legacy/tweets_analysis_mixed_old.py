"""
Tweet analysis entrypoint for local Ollama models.

Recommended project layout:
- tweets/            scraped tweet CSV files
- analysis_results/  LLM analysis JSON reports

Example:
python tweets_analysis.py "tweets/2026-06-24_18-31-53_tweets_1-100.csv" --limit 10
python tweets_analysis.py "tweets/2026-06-24_18-31-53_tweets_1-100.csv" --model deepseek-r1:1.5b
"""

import argparse as _argparse
import csv as _csv
import json as _json
import os as _os
import re as _re
import sys as _sys
import time as _time
from collections import Counter as _Counter
from pathlib import Path as _Path

import requests as _requests


_OLLAMA_HOST = "http://localhost:11434"
_DEFAULT_MODEL = "deepseek-r1:1.5b"
_RESULTS_DIR = "analysis_results"


def _list_ollama_models(host):
    try:
        response = _requests.get(f"{host}/api/tags", timeout=5)
        response.raise_for_status()
        return [model["name"] for model in response.json().get("models", [])]
    except Exception as exc:
        print(f"Cannot connect to Ollama at {host}: {exc}")
        print("Start Ollama first, then run this script again.")
        return []


def _choose_model(host, preferred_model):
    models = _list_ollama_models(host)
    if not models:
        return None
    if preferred_model in models:
        return preferred_model
    for model in models:
        if "1.5b" in model.lower():
            print(f"Model '{preferred_model}' not found. Using '{model}' instead.")
            return model
    print(f"Model '{preferred_model}' not found. Using '{models[0]}' instead.")
    return models[0]


def _clean_text(text):
    text = _re.sub(r"https?://\S+", "", text or "")
    text = _re.sub(r"\s+", " ", text).strip()
    return text[:500]


def _load_tweets(csv_path, limit=None):
    tweets = []
    with open(csv_path, "r", encoding="utf-8", errors="replace", newline="") as file:
        reader = _csv.DictReader(file)
        for row in reader:
            content = _clean_text(row.get("Content", ""))
            if not content:
                continue
            tweets.append(
                {
                    "name": row.get("Name", ""),
                    "handle": row.get("Handle", ""),
                    "timestamp": row.get("Timestamp", ""),
                    "content": content,
                    "likes": row.get("Likes", "0"),
                    "retweets": row.get("Retweets", "0"),
                    "tweet_link": row.get("Tweet Link", ""),
                }
            )
            if limit and len(tweets) >= limit:
                break
    return tweets


def _extract_json(text):
    start = text.find("{")
    end = text.rfind("}") + 1
    if start == -1 or end <= start:
        raise ValueError(f"No JSON object found: {text[:200]}")
    return _json.loads(text[start:end])


def _analyze_one(host, model, tweet):
    prompt = f"""
You classify one tweet about Trump. Return ONLY valid JSON.

Allowed sentiment: support, oppose, neutral, unclear
Allowed topic: election, legal, economy, foreign_policy, immigration, media, social, other

Tweet:
{tweet["content"]}

JSON schema:
{{
  "sentiment": "support|oppose|neutral|unclear",
  "topic": "election|legal|economy|foreign_policy|immigration|media|social|other",
  "summary": "one short Chinese sentence",
  "reason": "one short Chinese sentence"
}}
""".strip()
    response = _requests.post(
        f"{host}/api/generate",
        json={
            "model": model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.1,
                "num_ctx": 2048,
                "num_predict": 180,
            },
        },
        timeout=90,
    )
    response.raise_for_status()
    data = _extract_json(response.json().get("response", ""))
    return {
        **tweet,
        "sentiment": data.get("sentiment", "unclear"),
        "topic": data.get("topic", "other"),
        "summary": data.get("summary", ""),
        "reason": data.get("reason", ""),
    }


def _build_report(results):
    return {
        "total": len(results),
        "sentiment_distribution": dict(_Counter(item["sentiment"] for item in results)),
        "topic_distribution": dict(_Counter(item["topic"] for item in results)),
        "sample_results": results[:5],
    }


def _default_output_paths(csv_path, output_dir):
    stem = _Path(csv_path).stem
    _os.makedirs(output_dir, exist_ok=True)
    return (
        _os.path.join(output_dir, f"{stem}_analysis.json"),
        _os.path.join(output_dir, f"{stem}_report.json"),
    )


def _run_llm_analysis():
    parser = _argparse.ArgumentParser(description="Analyze scraped tweets with local Ollama.")
    parser.add_argument("csv_path", help="Path to a scraped tweets CSV file.")
    parser.add_argument("--model", default=_DEFAULT_MODEL, help="Ollama model name.")
    parser.add_argument("--host", default=_OLLAMA_HOST, help="Ollama host URL.")
    parser.add_argument("--limit", type=int, default=None, help="Analyze only the first N tweets.")
    parser.add_argument("--output-dir", default=_RESULTS_DIR, help="Folder for analysis output.")
    args = parser.parse_args()

    model = _choose_model(args.host, args.model)
    if not model:
        return 1

    tweets = _load_tweets(args.csv_path, args.limit)
    detail_path, report_path = _default_output_paths(args.csv_path, args.output_dir)
    print(f"Loaded {len(tweets)} tweets")
    print(f"Using Ollama: {args.host}")
    print(f"Using model: {model}")

    results = []
    for index, tweet in enumerate(tweets, start=1):
        print(f"Analyzing {index}/{len(tweets)}")
        try:
            results.append(_analyze_one(args.host, model, tweet))
        except Exception as exc:
            results.append(
                {
                    **tweet,
                    "sentiment": "error",
                    "topic": "other",
                    "summary": "",
                    "reason": str(exc),
                }
            )
        _time.sleep(0.2)

    with open(detail_path, "w", encoding="utf-8") as file:
        _json.dump(results, file, ensure_ascii=False, indent=2)

    report = _build_report(results)
    with open(report_path, "w", encoding="utf-8") as file:
        _json.dump(report, file, ensure_ascii=False, indent=2)

    print("Analysis complete.")
    print(f"Details: {detail_path}")
    print(f"Report: {report_path}")
    print(_json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_run_llm_analysis())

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
