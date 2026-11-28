"""Every public URL of the site, in one place. No other module or template writes a path string.

The defaults are English; a project may translate them here (and only here).
"""


class Paths:
    HOME = "/"
    ARTICLES = "/articles"
    ARTICLE = "/articles/{slug}"
    CATEGORY = "/categories/{slug}"
    TAG = "/tags/{slug}"
    SEARCH = "/search"
    CONTACT = "/contact"
    # The creator sign-up form (spec 0008).
    CREATOR_SIGNUP = "/uretici-ol"
    BEACON = "/e"
    HEALTH = "/healthz"
    ROBOTS = "/robots.txt"
    SITEMAP = "/sitemap.xml"
    LOGIN = "/login"
    PRIVACY = "/kvkk"
    LOGIN_ACCOUNTS = "/login/accounts"
    LOGOUT = "/logout"
    SAVED = "/saved"
    ARTICLE_LIKE = "/articles/{slug}/like"
    ARTICLE_SAVE = "/articles/{slug}/save"
    CREATOR_FOLLOW = "/creators/{slug}/follow"
    STATIC = "/static"

    @staticmethod
    def article(slug: str) -> str:
        return Paths.ARTICLE.format(slug=slug)

    @staticmethod
    def category(slug: str) -> str:
        return Paths.CATEGORY.format(slug=slug)

    @staticmethod
    def tag(slug: str) -> str:
        return Paths.TAG.format(slug=slug)

    @staticmethod
    def article_like(slug: str) -> str:
        return Paths.ARTICLE_LIKE.format(slug=slug)

    @staticmethod
    def article_save(slug: str) -> str:
        return Paths.ARTICLE_SAVE.format(slug=slug)

    @staticmethod
    def creator_follow(slug: str) -> str:
        return Paths.CREATOR_FOLLOW.format(slug=slug)

    @staticmethod
    def static(name: str) -> str:
        return f"{Paths.STATIC}/{name}"
