# SURF Tweet Scraper And Analysis

## Structure

- `twitter_scraper/`: Selenium based X/Twitter login, navigation, tweet parsing, scrolling, and CSV export.
- `analysis/`: Ollama based tweet analysis. The active entry is `analysis/tweets_analysis.py`.
- `tweets/`: Scraped CSV datasets.
- `analysis_results/`: JSON analysis outputs and reports.
- `docs/`: Project notes and generated review documents.
- `legacy/`: Old or mixed scripts kept for reference.

## Common Commands

Run the scraper from this folder:

```powershell
python __main__.py --query "AI Agent" --latest -t 100
```

Analyze a CSV:

```powershell
python tweets_analysis.py "tweets/2026-06-25_00-22-58_tweets_1-746.csv" --domain "AI Agent industry"
```

## Notes

- The scraper now deduplicates by real tweet ID/link instead of Selenium element identity.
- Search queries are URL encoded before opening X search.
- `--since` and `--until` are appended to search queries as X date filters.
