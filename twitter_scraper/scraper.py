import os
import sys
import json
import pandas as pd
from urllib.parse import quote

from .progress import Progress
from .scroller import Scroller
from .tweet import Tweet

from datetime import datetime
from fake_headers import Headers
from time import sleep

from selenium import webdriver
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    InvalidSessionIdException,
    NoSuchElementException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.chrome.service import Service as ChromeService

from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.firefox.service import Service as FirefoxService

from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.firefox import GeckoDriverManager

TWITTER_LOGIN_URL = "https://x.com/i/flow/login"


class Twitter_Scraper:
    def __init__(
        self,
        mail,
        username,
        password,
        headlessState,
        max_tweets=50,
        scrape_username=None,
        scrape_hashtag=None,
        scrape_query=None,
        scrape_bookmarks=False,
        scrape_poster_details=False,
        scrape_latest=True,
        scrape_top=False,
        proxy=None,
        cookies_file="twitter_cookies.json",
        manual_login=False,
    ):
        print("Initializing Twitter Scraper...")
        self.mail = mail
        self.username = username
        self.password = password
        self.headlessState = headlessState
        self.cookies_file = cookies_file
        self.manual_login = manual_login
        self.interrupted = False
        self.tweet_ids = set()
        self.data = []
        self.tweet_cards = []
        self.scraper_details = {
            "type": None,
            "username": None,
            "hashtag": None,
            "bookmarks": False,
            "query": None,
            "tab": None,
            "poster_details": False,
        }
        self.max_tweets = max_tweets
        self.progress = Progress(0, max_tweets)
        self.router = self.go_to_home
        self.driver = self._get_driver(proxy)
        self.actions = ActionChains(self.driver)
        self.scroller = Scroller(self.driver)
        self._config_scraper(
            max_tweets,
            scrape_username,
            scrape_hashtag,
            scrape_bookmarks,
            scrape_query,
            scrape_latest,
            scrape_top,
            scrape_poster_details,
        )

    def _config_scraper(
        self,
        max_tweets=50,
        scrape_username=None,
        scrape_hashtag=None,
        scrape_bookmarks=False,
        scrape_query=None,
        scrape_list=None,
        scrape_latest=True,
        scrape_top=False,
        scrape_poster_details=False,
    ):
        self.tweet_ids = set()
        self.data = []
        self.tweet_cards = []
        self.max_tweets = max_tweets
        self.progress = Progress(0, max_tweets)
        self.scraper_details = {
            "type": None,
            "username": scrape_username,
            "hashtag": str(scrape_hashtag).replace("#", "")
            if scrape_hashtag is not None
            else None,
            "bookmarks": scrape_bookmarks,
            "query": scrape_query,
            "list": scrape_list,
            "tab": "Latest" if scrape_latest else "Top" if scrape_top else "Latest",
            "poster_details": scrape_poster_details,
        }
        self.router = self.go_to_home
        self.scroller = Scroller(self.driver)

        if scrape_username is not None:
            self.scraper_details["type"] = "Username"
            self.router = self.go_to_profile
        elif scrape_hashtag is not None:
            self.scraper_details["type"] = "Hashtag"
            self.router = self.go_to_hashtag
        elif scrape_bookmarks is not False:
            self.scraper_details["type"] = "Bookmarks"
            self.router = self.go_to_bookmarks
        elif scrape_query is not None:
            self.scraper_details["type"] = "Query"
            self.router = self.go_to_search
        elif scrape_list is not None:
            self.scraper_details["type"] = "List"
            self.router = self.go_to_list
        else:
            self.scraper_details["type"] = "Home"
            self.router = self.go_to_home
        pass

    def _get_driver(
        self,
        proxy=None,
    ):
        print("Setup WebDriver...")
        # browser_option = ChromeOptions()
        browser_option = FirefoxOptions()
        browser_option.add_argument("--no-sandbox")
        browser_option.add_argument("--disable-dev-shm-usage")
        browser_option.add_argument("--ignore-certificate-errors")
        browser_option.add_argument("--disable-gpu")
        browser_option.add_argument("--log-level=3")
        browser_option.add_argument("--disable-notifications")
        browser_option.add_argument("--disable-popup-blocking")
        if proxy is not None:
            browser_option.add_argument("--proxy-server=%s" % proxy)

        # Option to hide browser or not
        # If not yes then skips the headless
        if self.headlessState == 'yes':
            # For Hiding Browser
            browser_option.add_argument("--headless")

        try:
            # print("Initializing ChromeDriver...")
            # driver = webdriver.Chrome(
            #     options=browser_option,
            # )

            print("Initializing FirefoxDriver...")
            driver = webdriver.Firefox(
                options=browser_option,
            )

            print("WebDriver Setup Complete")
            return driver
        except WebDriverException:
            try:
                # print("Downloading ChromeDriver...")
                # chromedriver_path = ChromeDriverManager().install()
                # chrome_service = ChromeService(executable_path=chromedriver_path)

                print("Downloading FirefoxDriver...")
                firefoxdriver_path = GeckoDriverManager().install()
                firefox_service = FirefoxService(executable_path=firefoxdriver_path)

                # print("Initializing ChromeDriver...")
                # driver = webdriver.Chrome(
                #     service=chrome_service,
                #     options=browser_option,
                # )

                print("Initializing FirefoxDriver...")
                driver = webdriver.Firefox(
                    service=firefox_service,
                    options=browser_option,
                )

                print("WebDriver Setup Complete")
                return driver
            except Exception as e:
                print(f"Error setting up WebDriver: {e}")
                sys.exit(1)
        pass

    def login(self):
        print()
        print("Logging in to Twitter...")

        try:
            self.driver.maximize_window()
            if self._login_with_cookies():
                return

            self.driver.get(TWITTER_LOGIN_URL)
            self._recover_login_page()

            if self.manual_login:
                self._wait_for_manual_login()
            else:
                self._input_username()
                self._input_unusual_activity()
                self._input_password()

            if not self._has_auth_token():
                raise ValueError(
                    """This may be due to the following:

- Internet connection is unstable
- Username is incorrect
- Password is incorrect
- X temporarily limited automated login
"""
                )

            self._save_cookies()

            print()
            print("Login Successful")
            print()
        except InvalidSessionIdException:
            print()
            print(
                "Login Failed: Firefox WebDriver session is no longer active. "
                "The browser window was closed or Firefox/geckodriver crashed."
            )
            print("Please close remaining Firefox windows and run the command again.")
            sys.exit(1)
        except Exception as e:
            print()
            print(f"Login Failed: {e}")
            sys.exit(1)

        pass

    def _has_auth_token(self):
        return any(cookie["name"] == "auth_token" for cookie in self.driver.get_cookies())

    def _login_with_cookies(self):
        if not self.cookies_file or not os.path.exists(self.cookies_file):
            return False

        print(f"Loading cookies from {self.cookies_file}...")

        try:
            cookies = self._load_cookies_from_file(self.cookies_file)
            if not cookies:
                print("No usable X cookies found in cookies file.")
                return False

            loaded_count = 0
            for base_url in ["https://x.com/", "https://twitter.com/"]:
                self.driver.get(base_url)
                sleep(2)

                for cookie in cookies:
                    try:
                        self.driver.add_cookie(cookie)
                        loaded_count += 1
                    except WebDriverException:
                        continue

            self.driver.get("https://x.com/home")
            sleep(5)

            if self._has_auth_token():
                print(f"Logged in with saved cookies ({loaded_count} cookies loaded)")
                return True

            print("Saved cookies are expired or invalid; falling back to login.")
        except Exception as e:
            print(f"Could not use saved cookies: {e}")

        return False

    def _load_cookies_from_file(self, file_path):
        if file_path.lower().endswith(".txt"):
            return self._load_netscape_cookies(file_path)

        with open(file_path, "r", encoding="utf-8") as cookie_file:
            raw_cookies = json.load(cookie_file)

        if isinstance(raw_cookies, dict):
            raw_cookies = raw_cookies.get("cookies", [])

        return [
            cookie
            for raw_cookie in raw_cookies
            for cookie in [self._normalize_cookie(raw_cookie)]
            if cookie is not None
        ]

    def _load_netscape_cookies(self, file_path):
        cookies = []

        with open(file_path, "r", encoding="utf-8") as cookie_file:
            for line in cookie_file:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue

                parts = line.split("\t")
                if len(parts) != 7:
                    continue

                domain, _, path, secure, expiry, name, value = parts
                cookie = self._normalize_cookie(
                    {
                        "domain": domain,
                        "path": path,
                        "secure": secure.upper() == "TRUE",
                        "expirationDate": expiry,
                        "name": name,
                        "value": value,
                    }
                )
                if cookie is not None:
                    cookies.append(cookie)

        return cookies

    def _normalize_cookie(self, raw_cookie):
        domain = raw_cookie.get("domain", "")
        if "x.com" not in domain and "twitter.com" not in domain:
            return None

        name = raw_cookie.get("name")
        value = raw_cookie.get("value")
        if not name or value is None:
            return None

        cookie = {
            "name": name,
            "value": value,
            "domain": domain,
            "path": raw_cookie.get("path", "/"),
            "secure": bool(raw_cookie.get("secure", True)),
        }

        expiry = raw_cookie.get("expiry", raw_cookie.get("expirationDate"))
        if expiry not in (None, "", 0, "0"):
            try:
                cookie["expiry"] = int(float(expiry))
            except (TypeError, ValueError):
                pass

        same_site = raw_cookie.get("sameSite")
        if same_site in ("Strict", "Lax", "None"):
            cookie["sameSite"] = same_site

        return cookie

    def _save_cookies(self):
        if not self.cookies_file:
            return

        with open(self.cookies_file, "w", encoding="utf-8") as cookie_file:
            json.dump(self.driver.get_cookies(), cookie_file, ensure_ascii=False, indent=2)
        print(f"Saved cookies to {self.cookies_file}")

    def _wait_for_manual_login(self, timeout=300):
        print()
        print("Manual login mode enabled.")
        print("Please log in in the opened Firefox window. The script will continue after login succeeds.")

        end_time = datetime.now().timestamp() + timeout
        while datetime.now().timestamp() < end_time:
            if self._has_auth_token():
                return
            sleep(2)

        raise TimeoutException("Timed out waiting for manual login.")

    def _recover_login_page(self):
        try:
            error_message = WebDriverWait(self.driver, 5).until(
                EC.presence_of_element_located(
                    (By.XPATH, "//*[contains(normalize-space(), 'Something went wrong')]")
                )
            )
            if error_message.is_displayed():
                print("X login page showed 'Something went wrong'. Reloading login page...")
                self.driver.get(TWITTER_LOGIN_URL)
                sleep(5)
        except (NoSuchElementException, TimeoutException):
            pass

    def _print_page_debug(self):
        try:
            print(f"Current URL: {self.driver.current_url}")
            print(f"Page title: {self.driver.title}")
            input_count = self.driver.execute_script(
                """
                return [...document.querySelectorAll('input, textarea, [contenteditable="true"]')]
                    .filter((el) => {
                        const rect = el.getBoundingClientRect();
                        const style = window.getComputedStyle(el);
                        return rect.width > 0
                            && rect.height > 0
                            && style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && !el.disabled;
                    }).length;
                """
            )
            print(f"Visible editable fields: {input_count}")
        except InvalidSessionIdException:
            print("Current browser session is no longer active.")

    def _wait_for_input(self, xpath, label, timeout=30):
        def visible_enabled_input(driver):
            inputs = driver.find_elements(By.XPATH, xpath)
            inputs = [
                input_el
                for input_el in inputs
                if (
                    input_el.is_displayed()
                    and input_el.is_enabled()
                    and driver.execute_script(
                        """
                        const el = arguments[0];
                        const rect = el.getBoundingClientRect();
                        const x = rect.left + rect.width / 2;
                        const y = rect.top + rect.height / 2;
                        const topEl = document.elementFromPoint(x, y);
                        return topEl === el || el.contains(topEl);
                        """,
                        input_el,
                    )
                )
            ]
            if inputs:
                return inputs[-1]

            return driver.execute_script(
                """
                const candidates = [...document.querySelectorAll(
                    'input, textarea, [contenteditable="true"]'
                )].filter((el) => {
                    const rect = el.getBoundingClientRect();
                    const style = window.getComputedStyle(el);
                    return rect.width > 0
                        && rect.height > 0
                        && style.display !== 'none'
                        && style.visibility !== 'hidden'
                        && !el.disabled
                        && el.getAttribute('aria-hidden') !== 'true'
                        && (() => {
                            const x = rect.left + rect.width / 2;
                            const y = rect.top + rect.height / 2;
                            const topEl = document.elementFromPoint(x, y);
                            return topEl === el || el.contains(topEl);
                        })();
                });
                return candidates.length ? candidates[candidates.length - 1] : null;
                """
            ) or False

        try:
            return WebDriverWait(self.driver, timeout).until(visible_enabled_input)
        except TimeoutException:
            print()
            print(f"Timed out waiting for {label}.")
            self._print_page_debug()
            print(
                "Please check the opened browser window. X may be showing a captcha, "
                "network error, unusual activity check, or a changed login page."
            )
            raise
        except InvalidSessionIdException:
            print()
            print(f"Browser session ended while waiting for {label}.")
            raise

    def _set_input_value(self, input_el, value):
        try:
            input_el.click()
        except ElementClickInterceptedException:
            self.driver.execute_script("arguments[0].focus();", input_el)
        input_el.send_keys(Keys.CONTROL, "a")
        input_el.send_keys(Keys.BACKSPACE)
        input_el.send_keys(value)
        self.driver.execute_script(
            """
            const input = arguments[0];
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.dispatchEvent(new Event('change', { bubbles: true }));
            """,
            input_el,
        )

    def _click_button_by_text(self, texts, timeout=15):
        if isinstance(texts, str):
            texts = [texts]

        def visible_enabled_button(driver):
            return driver.execute_script(
                """
                const wanted = arguments[0].map((text) => text.toLowerCase());
                const candidates = [...document.querySelectorAll('button, [role="button"]')]
                    .filter((el) => {
                        const text = (el.innerText || el.textContent || '').trim().toLowerCase();
                        const rect = el.getBoundingClientRect();
                        const style = window.getComputedStyle(el);
                        if (!wanted.includes(text)) return false;
                        if (rect.width <= 0 || rect.height <= 0) return false;
                        if (style.display === 'none' || style.visibility === 'hidden') return false;
                        if (el.disabled || el.getAttribute('aria-disabled') === 'true') return false;

                        const x = rect.left + rect.width / 2;
                        const y = rect.top + rect.height / 2;
                        const topEl = document.elementFromPoint(x, y);
                        return topEl === el || el.contains(topEl);
                    });
                return candidates.length ? candidates[candidates.length - 1] : null;
                """,
                texts,
            ) or False

        button = WebDriverWait(self.driver, timeout).until(visible_enabled_button)
        self.driver.execute_script("arguments[0].click();", button)

    def _debug_visible_buttons(self):
        try:
            buttons = self.driver.execute_script(
                """
                return [...document.querySelectorAll('button, [role="button"]')]
                    .filter((el) => {
                        const rect = el.getBoundingClientRect();
                        const style = window.getComputedStyle(el);
                        return rect.width > 0
                            && rect.height > 0
                            && style.display !== 'none'
                            && style.visibility !== 'hidden';
                    })
                    .map((el) => (el.innerText || el.textContent || '').trim())
                    .filter(Boolean);
                """
            )
            print(f"Visible buttons: {buttons}")
        except WebDriverException:
            pass

    def _input_username(self):
        input_attempt = 0

        while True:
            try:
                username = self._wait_for_input(
                    "//input[@autocomplete='username' or @name='text' or @type='text']",
                    "username input",
                )

                self._set_input_value(username, self.username)
                sleep(1)
                try:
                    self._click_button_by_text(["Next", "Continue"])
                except TimeoutException:
                    self._debug_visible_buttons()
                    username.send_keys(Keys.RETURN)
                sleep(3)
                break
            except InvalidSessionIdException:
                raise
            except (NoSuchElementException, TimeoutException):
                input_attempt += 1
                if input_attempt >= 3:
                    print()
                    print(
                        """There was an error inputting the username.

It may be due to the following:
- Internet connection is unstable
- Username is incorrect
- Twitter is experiencing unusual activity"""
                    )
                    self.driver.quit()
                    sys.exit(1)
                else:
                    print("Re-attempting to input username...")
                    sleep(2)

    def _input_unusual_activity(self):
        input_attempt = 0

        while True:
            try:
                unusual_activity = WebDriverWait(self.driver, 5).until(
                    EC.element_to_be_clickable(
                        (By.XPATH, "//input[@data-testid='ocfEnterTextTextInput']")
                    )
                )
                self._set_input_value(unusual_activity, self.username)
                unusual_activity.send_keys(Keys.RETURN)
                sleep(3)
                break
            except InvalidSessionIdException:
                raise
            except (NoSuchElementException, TimeoutException):
                input_attempt += 1
                if input_attempt >= 3:
                    break

    def _input_password(self):
        input_attempt = 0

        while True:
            try:
                password = self._wait_for_input(
                    "//input[@autocomplete='current-password' or @name='password']",
                    "password input",
                )

                self._set_input_value(password, self.password)
                sleep(1)
                self._click_button_by_text(["Log in", "Log In"])
                sleep(3)
                break
            except InvalidSessionIdException:
                raise
            except (NoSuchElementException, TimeoutException):
                input_attempt += 1
                if input_attempt >= 3:
                    print()
                    print(
                        """There was an error inputting the password.

It may be due to the following:
- Internet connection is unstable
- Password is incorrect
- Twitter is experiencing unusual activity"""
                    )
                    self.driver.quit()
                    sys.exit(1)
                else:
                    print("Re-attempting to input password...")
                    sleep(2)

    def go_to_home(self):
        self.driver.get("https://x.com/home")
        sleep(3)
        pass

    def go_to_profile(self):
        if (
            self.scraper_details["username"] is None
            or self.scraper_details["username"] == ""
        ):
            print("Username is not set.")
            sys.exit(1)
        else:
            self.driver.get(f"https://x.com/{self.scraper_details['username']}")
            sleep(3)
        pass

    def go_to_hashtag(self):
        if (
            self.scraper_details["hashtag"] is None
            or self.scraper_details["hashtag"] == ""
        ):
            print("Hashtag is not set.")
            sys.exit(1)
        else:
            url = f"https://x.com/hashtag/{self.scraper_details['hashtag']}?src=hashtag_click"
            if self.scraper_details["tab"] == "Latest":
                url += "&f=live"

            self.driver.get(url)
            sleep(3)
        pass

    def go_to_bookmarks(self):
        if (
            self.scraper_details["bookmarks"] is False
            or self.scraper_details["bookmarks"] == ""
        ):
            print("Bookmarks is not set.")
            sys.exit(1)
        else:
            url = f"https://x.com/i/bookmarks"

            self.driver.get(url)
            sleep(3)
        pass

    def go_to_search(self):
        if self.scraper_details["query"] is None or self.scraper_details["query"] == "":
            print("Query is not set.")
            sys.exit(1)
        else:
            query = quote(self.scraper_details["query"], safe="")
            url = f"https://x.com/search?q={query}&src=typed_query"
            if self.scraper_details["tab"] == "Latest":
                url += "&f=live"

            self.driver.get(url)
            sleep(3)
        pass

    def go_to_list(self):
        if self.scraper_details["list"] is None or self.scraper_details["list"] == "":
            print("List is not set.")
            sys.exit(1)
        else:
            url = f"https://x.com/i/lists/{self.scraper_details['list']}"
            self.driver.get(url)
            sleep(3)
        pass

    def get_tweet_cards(self):
        self.tweet_cards = self.driver.find_elements(
            "xpath", '//article[@data-testid="tweet" and not(@disabled)]'
        )
        pass

    def remove_hidden_cards(self):
        try:
            hidden_cards = self.driver.find_elements(
                "xpath", '//article[@data-testid="tweet" and @disabled]'
            )

            for card in hidden_cards[1:-2]:
                self.driver.execute_script(
                    "arguments[0].parentNode.parentNode.parentNode.remove();", card
                )
        except Exception as e:
            return
        pass

    def scrape_tweets(
        self,
        max_tweets=50,
        no_tweets_limit=False,
        scrape_username=None,
        scrape_hashtag=None,
        scrape_bookmarks=False,
        scrape_query=None,
        scrape_list=None,
        scrape_latest=True,
        scrape_top=False,
        scrape_poster_details=False,
        router=None,
    ):
        self._config_scraper(
            max_tweets,
            scrape_username,
            scrape_hashtag,
            scrape_bookmarks,
            scrape_query,
            scrape_list,
            scrape_latest,
            scrape_top,
            scrape_poster_details,
        )

        if router is None:
            router = self.router

        router()

        if self.scraper_details["type"] == "Username":
            print(
                "Scraping Tweets from @{}...".format(self.scraper_details["username"])
            )
        elif self.scraper_details["type"] == "Hashtag":
            print(
                "Scraping {} Tweets from #{}...".format(
                    self.scraper_details["tab"], self.scraper_details["hashtag"]
                )
            )
        elif self.scraper_details["type"] == "Bookmarks":
            print(
                "Scraping Tweets from bookmarks...".format(self.scraper_details["username"]))
        elif self.scraper_details["type"] == "Query":
            print(
                "Scraping {} Tweets from {} search...".format(
                    self.scraper_details["tab"], self.scraper_details["query"]
                )
            )
        elif self.scraper_details["type"] == "Home":
            print("Scraping Tweets from Home...")

        # Accept cookies to make the banner disappear
        try:
            accept_cookies_btn = self.driver.find_element(
            "xpath", "//span[text()='Refuse non-essential cookies']/../../..")
            accept_cookies_btn.click()
        except NoSuchElementException:
            pass

        self.progress.print_progress(0, False, 0, no_tweets_limit)

        refresh_count = 0
        added_tweets = 0
        empty_count = 0
        retry_cnt = 0

        while self.scroller.scrolling:
            try:
                self.get_tweet_cards()
                added_tweets = 0

                for card in self.tweet_cards[-15:]:
                    try:
                        if not self.scraper_details["poster_details"]:
                            self.driver.execute_script(
                                "arguments[0].scrollIntoView();", card
                            )

                        tweet = Tweet(
                            card=card,
                            driver=self.driver,
                            actions=self.actions,
                            scrape_poster_details=self.scraper_details[
                                "poster_details"
                            ],
                        )

                        if not tweet or tweet.error or tweet.tweet is None or tweet.is_ad:
                            continue

                        tweet_key = tweet.tweet_id or tweet.tweet_link
                        if not tweet_key:
                            tweet_key = f"{tweet.handle}:{tweet.date_time}:{tweet.content[:80]}"

                        if tweet_key in self.tweet_ids:
                            continue

                        self.tweet_ids.add(tweet_key)
                        self.data.append(tweet.tweet)
                        added_tweets += 1
                        self.progress.print_progress(len(self.data), False, 0, no_tweets_limit)

                        if len(self.data) >= self.max_tweets and not no_tweets_limit:
                            self.scroller.scrolling = False
                            break
                    except NoSuchElementException:
                        continue


                if len(self.data) >= self.max_tweets and not no_tweets_limit:
                    break

                self.scroller.scroll_next()
                sleep(1)

                if added_tweets == 0:
                    # Check if there is a button "Retry" and click on it with a regular basis until a certain amount of tries
                    try:
                        while retry_cnt < 15:
                            retry_button = self.driver.find_element(
                            "xpath", "//span[text()='Retry']/../../..")
                            self.progress.print_progress(len(self.data), True, retry_cnt, no_tweets_limit)
                            sleep(600)
                            retry_button.click()
                            retry_cnt += 1
                            sleep(2)
                    # There is no Retry button so the counter is reseted
                    except NoSuchElementException:
                        retry_cnt = 0
                        self.progress.print_progress(len(self.data), False, 0, no_tweets_limit)

                    if empty_count >= 5:
                        if refresh_count >= 3:
                            print()
                            print("No more tweets to scrape")
                            break
                        refresh_count += 1
                    empty_count += 1
                    sleep(1)
                else:
                    empty_count = 0
                    refresh_count = 0
            except StaleElementReferenceException:
                sleep(2)
                continue
            except KeyboardInterrupt:
                print("\n")
                print("Keyboard Interrupt")
                self.interrupted = True
                break
            except Exception as e:
                print("\n")
                print(f"Error scraping tweets: {e}")
                break

        print("")

        if len(self.data) >= self.max_tweets or no_tweets_limit:
            print("Scraping Complete")
        else:
            print("Scraping Incomplete")

        if not no_tweets_limit:
            print("Tweets: {} out of {}\n".format(len(self.data), self.max_tweets))

        pass

    def save_to_csv(self):
        print("Saving Tweets to CSV...")
        now = datetime.now()
        folder_path = "./tweets/"

        if not os.path.exists(folder_path):
            os.makedirs(folder_path)
            print("Created Folder: {}".format(folder_path))

        data = {
            "Name": [tweet[0] for tweet in self.data],
            "Handle": [tweet[1] for tweet in self.data],
            "Timestamp": [tweet[2] for tweet in self.data],
            "Verified": [tweet[3] for tweet in self.data],
            "Content": [tweet[4] for tweet in self.data],
            "Comments": [tweet[5] for tweet in self.data],
            "Retweets": [tweet[6] for tweet in self.data],
            "Likes": [tweet[7] for tweet in self.data],
            "Analytics": [tweet[8] for tweet in self.data],
            "Tags": [tweet[9] for tweet in self.data],
            "Mentions": [tweet[10] for tweet in self.data],
            "Emojis": [tweet[11] for tweet in self.data],
            "Profile Image": [tweet[12] for tweet in self.data],
            "Tweet Link": [tweet[13] for tweet in self.data],
            "Tweet ID": [f"tweet_id:{tweet[14]}" for tweet in self.data],
        }

        if self.scraper_details["poster_details"]:
            data["Tweeter ID"] = [f"user_id:{tweet[15]}" for tweet in self.data]
            data["Following"] = [tweet[16] for tweet in self.data]
            data["Followers"] = [tweet[17] for tweet in self.data]

        df = pd.DataFrame(data)

        current_time = now.strftime("%Y-%m-%d_%H-%M-%S")
        file_path = f"{folder_path}{current_time}_tweets_1-{len(self.data)}.csv"
        pd.set_option("display.max_colwidth", None)
        df.to_csv(file_path, index=False, encoding="utf-8")

        print("CSV Saved: {}".format(file_path))

        pass

    def get_tweets(self):
        return self.data
