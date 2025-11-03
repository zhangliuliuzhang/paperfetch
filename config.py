# config.py
import copy

# ==============================================================================
# 1. BASE CONFIGURATION
#    Defines the default settings for everything.
# ==============================================================================
BASE_CONFIG = {
    "output_dir": "outputs", # A central place for all outputs
    "log_level": "INFO",

    "save_raw_data": True,  # 设置为 True 以启用原始数据保存功能
    "raw_output_subdir": "1_raw_scraped", # 原始数据将保存在 outputs/1_raw_scraped/ 目录下

    "STANDARD_COLUMNS": [
        'title',
        'abstract',
        'keywords',
        'year',
        'conference_full_name',
        'conference_short_name',
        'pdf_url',
        'doi_url',
        'source_url',
        'source_database',
        'is_main_conference',
        # 如果您未来还想添加 AI 处理的列，也可以预先定义在这里
        # 'ai_summary',
        # 'ai_translation',
        'ai_answer'
    ],
    "scrapers": {
        "ieee": {
            "enabled": True,
            "scrape_detail_info": True,
            "start_year": 2022,
            "end_year": 2025,
            "scrape_year": True,
            "scrape_pdf_url": True,
            "publication_keyword_filter": "Symposium on Security and Privacy",
            "main_conference_identifiers": ["IEEE Symposium on Security and Privacy","European Symposium on Security and Privacy"],
            "column_mapping": {
                '标题': 'title',
                '会议/期刊': 'conference_full_name',
                '摘要': 'abstract',
                '关键字': 'keywords',
                'PDF链接': 'pdf_url',
                'DOI链接': 'doi_url',
                '文档链接(IEEE)': 'source_url',
                '年份': 'year'
            }
        },
        "acm": {
            "enabled": True,
            "scrape_abstract": True,
            "scrape_year": True,
            'start_year': 2022,  # 起始年份 (包含这一年)
            'end_year': 2025,    # 结束年份 (包含这一年)
            "start_url_template": "https://dl.acm.org/action/doSearch?AllField={query}&SpecifiedLevelConceptID=119372&ContentItemType=research-article&pageSize=50",
            "main_conference_identifiers": ["ACM SIGSAC Conference on Computer and Communications Security"],
            "column_mapping": {
                '标题': 'title',
                '会议/期刊': 'conference_full_name',
                '摘要': 'abstract',
                '关键字': 'keywords',
                'PDF链接': 'pdf_url',
                'DOI链接': 'doi_url',
                '年份': 'year'
            }
        },
        "usenix": {
            "enabled": True,
            "scrape_abstract_and_pdf": True,
            "scrape_year": True,
            "conference_filter_broad": "security",
            "main_conference_identifiers": ["USENIX Security"],
            "column_mapping": {
                '标题': 'title',
                '会议': 'conference_full_name',
                '摘要': 'abstract',
                'PDF链接': 'pdf_url',
                '详情链接': 'source_url',
                '年份': 'year'
            }
        }
    },

    "ai_processing": {
        "enabled": True,
        "model": "gpt-4o-mini",
        "rate_limit_delay": 0.0,
        "active_ai_tasks": ["classify", "translate"],
        "task_configs": {
            "classify": {
                "prompt": (
                    "You are a strict academic classifier. Decide if the following paper is directly related to "
                    "SOFTWARE SUPPLY CHAIN SECURITY. Respond with a JSON object in the format {\"answer\": \"yes\"} or {\"answer\": \"no\"}."
                )
            },
            "translate": {}
        }
    }
}

# ==============================================================================
# 2. PROFILES
#    Define your presets here. Each profile only needs to specify what it
#    changes from the BASE_CONFIG.
# ==============================================================================
PROFILES = {
    # The default profile runs everything as defined in BASE_CONFIG
    "default": {},

    # A quick run that only gets titles and basic info, no expensive details, no AI
    "quick_scan": {
        "scrapers": {
            "ieee": {"scrape_detail_info": False},
            "acm": {"scrape_abstract": False},
            "usenix": {"scrape_abstract_and_pdf": False}
        },
        "ai_processing": {"enabled": False}
    },

    # A full run with all data scraping and all AI tasks
    "deep_dive_ai": {
        "scrapers": {
            "ieee": {"scrape_detail_info": True},
            "acm": {"scrape_abstract": True},
            "usenix": {"scrape_abstract_and_pdf": True}
        },
        "ai_processing": {
            "enabled": True,
            "active_ai_tasks": ["classify", "translate"]
        }
    },

    # A run focused on AI classification only, without translation
    "classify_only": {
        "ai_processing": {
            "enabled": True,
            "active_ai_tasks": ["classify"]
        }
    },

    # An example of a run for a single data source
    "ieee_only_full": {
        "scrapers": {
            "acm": {"enabled": False},
            "usenix": {"enabled": False}
        }
    },
    "ieee_only_stage1": {
        "scrapers": {
            "acm": {"enabled": False},      # <-- 关键！禁用ACM爬虫
            "usenix": {"enabled": False},  # <-- 关键！禁用USENIX爬虫
            "ieee": {
                "enabled": True,           # 确保IEEE爬虫是开启的
                "scrape_detail_info": False # 确保进行完整的两阶段数据抓取
            }
        },
        "ai_processing": {"enabled": False} # 在这个场景下，scrape命令不关心AI，禁用以保持清晰
    },
    "ieee_only": {
        "scrapers": {
            "acm": {"enabled": False},      # <-- 关键！禁用ACM爬虫
            "usenix": {"enabled": False},  # <-- 关键！禁用USENIX爬虫
            "ieee": {"enabled": True}        # 确保IEEE爬虫是开启的
        },
        "ai_processing": {"enabled": False} # 在这个场景下，scrape命令不关心AI，禁用以保持清晰
    },
    "acm_only": {
        "scrapers": {
            "acm": {"enabled": True},      # <-- 关键！禁用ACM爬虫
            "usenix": {"enabled": False},  # <-- 关键！禁用USENIX爬虫
            "ieee": {"enabled": False}        # 确保IEEE爬虫是开启的
        },
        "ai_processing": {"enabled": False} # 在这个场景下，scrape命令不关心AI，禁用以保持清晰
    },
    "usenix_only": {
        "scrapers": {
            "acm": {"enabled": False},      # <-- 关键！禁用ACM爬虫
            "usenix": {"enabled": True},  # <-- 关键！禁用USENIX爬虫
            "ieee": {"enabled": False}        # 确保IEEE爬虫是开启的
        },
        "ai_processing": {"enabled": False} # 在这个场景下，scrape命令不关心AI，禁用以保持清晰
    }
}


# ==============================================================================
# 3. HELPER FUNCTION (No need to modify this)
#    This function merges the base config with a profile's overrides.
# ==============================================================================
def get_config(profile_name: str = "default") -> dict:
    """Loads the base config and merges the specified profile on top."""
    if profile_name not in PROFILES:
        raise ValueError(f"Profile '{profile_name}' not found. Available profiles: {list(PROFILES.keys())}")

    config = copy.deepcopy(BASE_CONFIG)
    profile_overrides = PROFILES[profile_name]

    # Recursively merge dictionaries
    def merge_dicts(base, override):
        for key, value in override.items():
            if isinstance(value, dict) and key in base and isinstance(base[key], dict):
                merge_dicts(base[key], value)
            else:
                base[key] = value

    merge_dicts(config, profile_overrides)
    return config