try:
    from .analysis.tweets_analysis import main
except ImportError:
    from analysis.tweets_analysis import main


if __name__ == "__main__":
    raise SystemExit(main())
