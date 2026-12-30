"""For the real-* container tests only: send CI's token to api.github.com so shared runner addresses do not hit the
anonymous rate limit (403).  The programs under test never see it: it is taken out of the environment at once (so
installers started by a test do not inherit it) and it is not forwarded on redirects.  The installer itself is unchanged."""
import os
import urllib.request


class GitHubToken(urllib.request.BaseHandler):
    def __init__(self, token):
        self.token = token

    def https_request(self, req):
        if req.host == "api.github.com":
            req.add_unredirected_header("Authorization", "Bearer " + self.token)
        return req


def install(environ=os.environ):
    token = environ.pop("GITHUB_TOKEN", "")
    if token:
        urllib.request.install_opener(urllib.request.build_opener(GitHubToken(token)))
