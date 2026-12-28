#!/usr/bin/env python3
"""
Presses the buttons of the test identity service, where no real browser is needed. It isn't evidence for one.

    python3 browser.py <the page> ana|boris [refuse]        prints the address that the app would be opened with
"""

import html
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar


class Stay(urllib.request.HTTPRedirectHandler):
    """Follows the web, and hands over what belongs to an app."""

    def http_error_302(self, request, file, code, message, headers):
        if not headers["Location"].startswith(("http:", "https:", "/")):
            print(headers["Location"])
            raise SystemExit
        return super().http_error_302(request, file, code, message, headers)


def main(page, person, answer="allow"):
    browser = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()), Stay)
    shown = browser.open(page)
    for pressed in ({"person": person}, {"allow": "Authorize"} if answer == "allow" else {"refuse": "yes"}):
        hidden = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', text := shown.read().decode()))
        hidden = {key: html.unescape(value) for key, value in hidden.items()}
        assert "<button" in text, "no page with buttons"
        shown = browser.open(shown.url, urllib.parse.urlencode(hidden | pressed).encode())
    raise SystemExit("the service didn't send the browser back to the app")


if __name__ == "__main__":
    main(*sys.argv[1:])
