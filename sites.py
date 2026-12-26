"""
Searching inside a website: "search for pizza near me in Google Maps", "search YouTube for cat videos".

Most sites have a link that opens straight on their search results. That's quicker and surer than
clicking in the search box, and it doesn't use up any free AI requests.
"""
import re
import time
import urllib.parse

# name: (what you might call it, the site's address, its search link)
SEARCHES = {
    "Google Maps": (r"google ?maps?|maps?", r"maps\.google\.|google\.[a-z.]+/maps",
                    "https://www.google.com/maps/search/?api=1&query={}"),
    "YouTube": (r"you ?tube", r"youtube\.com", "https://www.youtube.com/results?search_query={}"),
    "Amazon": (r"amazon", r"amazon\.com", "https://www.amazon.com/s?k={}"),
    "Reddit": (r"reddit", r"reddit\.com", "https://www.reddit.com/search/?q={}"),
    "Wikipedia": (r"wikipedia", r"wikipedia\.org", "https://en.wikipedia.org/w/index.php?search={}"),
    "GitHub": (r"git ?hub", r"github\.com", "https://github.com/search?q={}"),
    "Netflix": (r"netflix", r"netflix\.com", "https://www.netflix.com/search?q={}"),
    "Twitch": (r"twitch", r"twitch\.tv", "https://www.twitch.tv/search?term={}"),
    "Spotify": (r"spotify", r"open\.spotify\.com", "https://open.spotify.com/search/{}"),
}

REMEMBER = 20 * 60   # seconds a plain "search for ..." still means the site you just opened
_open_site = None    # (site name, browser, when it was opened)


def note_opened(url, browser=None):
    """Remember which site was just opened, so "search for pizza" goes there."""
    global _open_site
    place = re.sub(r"^https?://", "", url.lower()).split("?")[0]
    name = next((n for n, (_, address, _) in SEARCHES.items() if re.match(rf"(?:[\w-]+\.)*(?:{address})", place)), None)
    _open_site = (name, browser, time.time()) if name else None


def forget():
    """Something else was opened."""
    global _open_site
    _open_site = None


def open_now():
    """(site, browser) if a site we can search was opened a little while ago, else (None, None)."""
    if _open_site and time.time() - _open_site[2] < REMEMBER:
        return _open_site[:2]
    return None, None


def find(name):
    """The site someone means by "youtube" or "google map", or None."""
    name = (name or "").lower().strip()
    return next((n for n, (words, address, _) in SEARCHES.items()
                 if re.fullmatch(rf"(?:the )?(?:{words})(?: app| website| site| page)?", name)
                 or re.search(rf"(?<![\w-])(?:{address})", name)), None)


def link(site, query):
    # Spaces as %20: some sites (Spotify) show a "+" as a plus sign.
    return SEARCHES[site][2].format(urllib.parse.quote(query, safe=""))


# ---- Understanding "search ..." ----
_ALL = "|".join(words for words, _, _ in SEARCHES.values())
_THE_SITE = rf"(?:(?:the|my|this|that) )?(?P<site>{_ALL})(?: app| website| site| page| tab| search bar| search box)?"
_SEARCH = r"(?:search(?: up)?(?: for)?|look up|look for|find(?: me)?|show me|get me)"
_START = (r"^(?:(?:please|can you|could you|will you|would you|i want you to|i'd like you to|i need you to|"
          r"now|and|then|okay|ok) )*")
_END = r"(?: for me)?(?: please)?$"
_IN_SITE = [re.compile(p, re.I) for p in (
    rf"{_START}{_SEARCH} (?P<q>.+?) (?:in|on|inside|using|with) {_THE_SITE}{_END}",  # search for pizza in google maps
    rf"{_START}(?:search|look)(?: on| in| inside)? {_THE_SITE} for (?P<q>.+?){_END}",  # search youtube for cats
    rf"{_START}(?:open|go to|launch|pull up)(?: up)? {_THE_SITE},? (?:and|then|and then) {_SEARCH} (?P<q>.+?){_END}",  # open maps and find pizza
    rf"{_START}(?:in|on|inside) {_THE_SITE},? {_SEARCH} (?P<q>.+?){_END}",           # on youtube, search for cats
)]
_PLAIN = re.compile(rf"{_START}(?:search(?: up)?(?: for)?|look up) (?P<q>.+?){_END}", re.I)
_NEARBY = re.compile(rf"{_START}{_SEARCH} "
                     r"(?P<q>.*\b(?:near ?by|nearest|closest|near me|close to me|around me)\b.*?)" + _END, re.I)
# Not a site's job: your own files, the normal web, a choice of browser, or a second step for the AI.
_NOT_HERE = re.compile(r"\b(?:files?|search (?:bar|box|section|field)|folders?|desktop|documents|downloads|my (?:computer|pc|laptop)|the web|the internet|online|"
                       r"(?:on|in|with|using) (?:my |the |this )?(?:google|chrome|google chrome|edge|firefox|brave|opera|bing)|"
                       r"(?:and|then) (?:then )?(?:open|click|tell|read|play|write|save|type|send|say|message|chat|give|pick|choose))\b", re.I)


def _near_me(query):
    """"the nearest pizza restaurant" -> "pizza restaurant near me", which Maps understands best."""
    plain = re.sub(r"\b(?:the |a |an )?(?:nearest|closest)\b(?: to me)?|\b(?:near ?by|near me|close to me|around me)\b", " ", query,
                   flags=re.I)
    plain = re.sub(r"^\s*(?:the|a|an|some|any)\s+", "", re.sub(r"\s+", " ", plain)).strip()
    return f"{plain} near me" if plain else query


def understand(cmd):
    """(site, query, browser) if this asks to search in a site, else None."""
    text = re.sub(r"\s+", " ", cmd).strip(" .!?,")
    if _NOT_HERE.search(re.sub(rf"\b(?:{_ALL})\b", "", text, flags=re.I)):
        return None
    now, browser = open_now()
    for pattern in _IN_SITE:
        m = pattern.match(text)
        if m:
            site, query = find(m.group("site")), m.group("q")
            break
    else:
        m = _NEARBY.match(text)
        if m and now == "Google Maps":  # otherwise he says the answer himself (places.py)
            site, query = "Google Maps", m.group("q")
        else:
            m = _PLAIN.match(text)
            if not m or not now:
                return None
            site, query = now, m.group("q")
    if site is None:
        return None
    if site == "Google Maps" and re.search(r"\b(?:nearest|closest|near ?by|near me|close to me|around me)\b", query, re.I):
        query = _near_me(query)
    query = re.sub(r"^(?:some|any) ", "", query, flags=re.I)
    if query.lower() in ("it", "that", "this", "something", "bar", "box", "section"):
        return None
    return site, query, browser if site == now else None
