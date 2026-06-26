import time
import random



class Scroller:
    def __init__(self, driver) -> None:
        self.driver = driver
        self.current_position = 0
        self.last_position = driver.execute_script("return window.pageYOffset;")
        self.scrolling = True
        self.scroll_count = 0
        self.stuck_count = 0
        pass

    def reset(self) -> None:
        self.current_position = 0
        self.last_position = self.driver.execute_script("return window.pageYOffset;")
        self.scroll_count = 0
        self.stuck_count = 0
        pass

    def scroll_to_top(self) -> None:
        self.driver.execute_script("window.scrollTo(0, 0);")
        pass

    def scroll_to_bottom(self) -> None:
        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        pass

    def update_scroll_position(self) -> None:
        self.current_position = self.driver.execute_script("return window.pageYOffset;")
        pass

    def scroll_next(self) -> None:
        self.last_position = self.driver.execute_script("return window.pageYOffset;")
        viewport_height = self.driver.execute_script("return window.innerHeight;")
        step = max(int(viewport_height * random.uniform(0.75, 1.15)), 500)
        self.driver.execute_script("window.scrollBy(0, arguments[0]);", step)
        time.sleep(random.uniform(0.8, 1.8))
        self.update_scroll_position()
        self.scroll_count += 1

        if self.current_position <= self.last_position:
            self.stuck_count += 1
        else:
            self.stuck_count = 0

        if self.stuck_count >= 5:
            self.scrolling = False
        pass















