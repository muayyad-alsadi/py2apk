from urllib.parse import urlparse, quote, unquote, urlencode, urlsplit, quote_plus, unquote_plus
def main(args: list[str]) -> None:
    for url in ["https://api.open-meteo.com/v1/forecast?latitude=1&b=2#frag", "http://user:pw@Host.com:8080/a;b", "http://[::1]:80/x", "/a/b?c", "mailto:a@b.c", "http://x.com", "a b", "HTTP://X/"]:
        p = urlparse(url)
        print(p.scheme, p.netloc, p.hostname, p.port, p.path, p.params, p.query, p.fragment)
        print(p.geturl())
        s = urlsplit(url)
        print(s.path, s.port or 80, s)
    print(quote("a b/c?é&"), quote("a/b", safe=""), quote_plus("a b&c"), unquote("a%20b%C3%A9%zz%"), unquote_plus("a+b%2B"))
    print(urlencode({"q": "a b", "n": 1, "f": 1.5}))
    try:
        print(urlparse("http://a:99999/").port)
    except ValueError as e:
        print(e)
