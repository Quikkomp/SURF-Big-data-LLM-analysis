try:
    from .twitter_scraper.cli import main
except ImportError:
    from twitter_scraper.cli import main


if __name__ == "__main__":
    main()
