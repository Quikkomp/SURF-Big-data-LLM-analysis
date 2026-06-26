"""
Analyze scraped tweets with a local Ollama model.

Examples:
python tweets_analysis.py "tweets/2026-06-25_00-22-58_tweets_1-746.csv" --limit 20
python tweets_analysis.py "tweets/2026-06-25_00-22-58_tweets_1-746.csv" --domain "AI Agent industry"
"""

import argparse
import csv
import json
import os
import re
import time
from collections import Counter
from pathlib import Path

import requests


OLLAMA_HOST = "http://localhost:11434"
DEFAULT_MODEL = "deepseek-r1:1.5b"
RESULTS_DIR = "analysis_results"
DEFAULT_TOPICS = [
    "product_release",
    "tutorial",
    "opinion",
    "marketing",
    "research",
    "hiring",
    "news",
    "crypto",
    "other",
]


def list_ollama_models(host):
    try:
        response = requests.get(f"{host}/api/tags", timeout=5)
        response.raise_for_status()
        return [model["name"] for model in response.json().get("models", [])]
    except Exception as exc:
        print(f"Cannot connect to Ollama at {host}: {exc}")
        print("Start Ollama first, then run this script again.")
        return []


def choose_model(host, preferred_model):
    models = list_ollama_models(host)
    if not models:
        return None
    if preferred_model in models:
        return preferred_model
    for model in models:
        if "deepseek" in model.lower():
            print(f"Model '{preferred_model}' not found. Using '{model}' instead.")
            return model
    print(f"Model '{preferred_model}' not found. Using '{models[0]}' instead.")
    return models[0]


def clean_text(text, max_chars=1200):
    text = re.sub(r"https?://\S+", "", text or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


def parse_count(value):
    text = str(value or "0").strip().replace(",", "")
    if not text:
        return 0
    multiplier = 1
    suffix = text[-1].lower()
    if suffix == "k":
        multiplier = 1_000
        text = text[:-1]
    elif suffix == "m":
        multiplier = 1_000_000
        text = text[:-1]
    try:
        return int(float(text) * multiplier)
    except ValueError:
        return 0


def load_tweets(csv_path, limit=None):
    tweets = []
    seen_ids = set()
    with open(csv_path, "r", encoding="utf-8", errors="replace", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            content = clean_text(row.get("Content", ""))
            tweet_id = row.get("Tweet ID", "").replace("tweet_id:", "").strip()
            if not content:
                continue
            if tweet_id and tweet_id in seen_ids:
                continue
            if tweet_id:
                seen_ids.add(tweet_id)
            tweets.append(
                {
                    "name": row.get("Name", ""),
                    "handle": row.get("Handle", ""),
                    "timestamp": row.get("Timestamp", ""),
                    "content": content,
                    "comments": parse_count(row.get("Comments", "0")),
                    "retweets": parse_count(row.get("Retweets", "0")),
                    "likes": parse_count(row.get("Likes", "0")),
                    "analytics": parse_count(row.get("Analytics", "0")),
                    "tags": row.get("Tags", ""),
                    "mentions": row.get("Mentions", ""),
                    "tweet_link": row.get("Tweet Link", ""),
                    "tweet_id": tweet_id,
                }
            )
            if limit and len(tweets) >= limit:
                break
    return tweets


def extract_json(text):
    start = text.find("{")
    end = text.rfind("}") + 1
    if start == -1 or end <= start:
        raise ValueError(f"No JSON object found: {text[:200]}")
    return json.loads(text[start:end])


def analyze_one(host, model, tweet, domain, topics):
    topic_values = "|".join(topics)
    prompt = f"""
You are analyzing one tweet in this domain: {domain}.
Return ONLY valid JSON. Do not add markdown.

Allowed sentiment: positive, negative, neutral, unclear
Allowed topic: {topic_values}
Allowed content_type: news, tutorial, opinion, promotion, discussion, spam, other

Tweet metadata:
- author: {tweet["name"]} ({tweet["handle"]})
- timestamp: {tweet["timestamp"]}
- tags: {tweet["tags"]}
- likes: {tweet["likes"]}
- retweets: {tweet["retweets"]}
- views_or_analytics: {tweet["analytics"]}

Tweet content:
{tweet["content"]}

JSON schema:
{{
  "relevance_score": 0-100,
  "sentiment": "positive|negative|neutral|unclear",
  "topic": "{topic_values}",
  "content_type": "news|tutorial|opinion|promotion|discussion|spam|other",
  "is_noise": true/false,
  "summary": "one short Chinese sentence",
  "reason": "one short Chinese sentence"
}}
""".strip()
    response = requests.post(
        f"{host}/api/generate",
        json={
            "model": model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.1,
                "num_ctx": 4096,
                "num_predict": 260,
            },
        },
        timeout=90,
    )
    response.raise_for_status()
    data = extract_json(response.json().get("response", ""))
    return {
        **tweet,
        "relevance_score": int(data.get("relevance_score", 0) or 0),
        "sentiment": data.get("sentiment", "unclear"),
        "topic": data.get("topic", "other"),
        "content_type": data.get("content_type", "other"),
        "is_noise": bool(data.get("is_noise", False)),
        "summary": data.get("summary", ""),
        "reason": data.get("reason", ""),
    }


def build_report(results):
    relevant = [item for item in results if not item.get("is_noise")]
    return {
        "total": len(results),
        "non_noise_total": len(relevant),
        "sentiment_distribution": dict(Counter(item["sentiment"] for item in results)),
        "topic_distribution": dict(Counter(item["topic"] for item in results)),
        "content_type_distribution": dict(Counter(item["content_type"] for item in results)),
        "top_relevant": sorted(
            relevant,
            key=lambda item: (item.get("relevance_score", 0), item.get("likes", 0)),
            reverse=True,
        )[:10],
    }


def default_output_paths(csv_path, output_dir):
    stem = Path(csv_path).stem
    os.makedirs(output_dir, exist_ok=True)
    return (
        os.path.join(output_dir, f"{stem}_analysis.json"),
        os.path.join(output_dir, f"{stem}_report.json"),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Analyze scraped tweets with local Ollama.")
    parser.add_argument("csv_path", help="Path to a scraped tweets CSV file.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Ollama model name.")
    parser.add_argument("--host", default=OLLAMA_HOST, help="Ollama host URL.")
    parser.add_argument("--limit", type=int, default=None, help="Analyze only the first N unique tweets.")
    parser.add_argument("--output-dir", default=RESULTS_DIR, help="Folder for analysis output.")
    parser.add_argument("--domain", default="AI Agent industry", help="Domain/context for classification.")
    parser.add_argument(
        "--topics",
        default=",".join(DEFAULT_TOPICS),
        help="Comma-separated topic labels allowed in model output.",
    )
    args = parser.parse_args(argv)

    model = choose_model(args.host, args.model)
    if not model:
        return 1

    topics = [topic.strip() for topic in args.topics.split(",") if topic.strip()]
    tweets = load_tweets(args.csv_path, args.limit)
    detail_path, report_path = default_output_paths(args.csv_path, args.output_dir)
    print(f"Loaded {len(tweets)} unique tweets")
    print(f"Using Ollama: {args.host}")
    print(f"Using model: {model}")
    print(f"Domain: {args.domain}")

    results = []
    for index, tweet in enumerate(tweets, start=1):
        print(f"Analyzing {index}/{len(tweets)}")
        try:
            results.append(analyze_one(args.host, model, tweet, args.domain, topics))
        except Exception as exc:
            results.append(
                {
                    **tweet,
                    "relevance_score": 0,
                    "sentiment": "error",
                    "topic": "other",
                    "content_type": "other",
                    "is_noise": True,
                    "summary": "",
                    "reason": str(exc),
                }
            )
        time.sleep(0.2)

    with open(detail_path, "w", encoding="utf-8") as file:
        json.dump(results, file, ensure_ascii=False, indent=2)

    report = build_report(results)
    with open(report_path, "w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)

    print("Analysis complete.")
    print(f"Details: {detail_path}")
    print(f"Report: {report_path}")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
