# /scrapers/base_scraper.py
from abc import ABC, abstractmethod
import pandas as pd

class BaseScraper(ABC):
    """
    所有爬虫类的抽象基类。
    定义了爬虫必须实现的 execute 方法和 source_name 属性。
    这确保了所有爬虫都可以被 main.py 以统一的方式调用。
    """
    def __init__(self, config: dict):
        """
        初始化爬虫。
        :param config: 一个字典，包含该爬虫所需的所有配置，如搜索词、年份等。
        """
        self.config = config

    @property
    @abstractmethod
    def source_name(self) -> str:
        """返回爬虫源的名称, e.g., 'IEEE', 'ACM', 'USENIX'."""
        pass

    @abstractmethod
    def execute(self) -> pd.DataFrame:
        """
        执行爬取任务的主方法。
        这个方法应该处理所有事情：构建URL、启动浏览器、爬取数据、关闭浏览器。
        它必须返回一个包含原始爬取数据的 pandas DataFrame。
        如果爬取失败或没有数据，应返回一个空的 DataFrame。
        """
        pass