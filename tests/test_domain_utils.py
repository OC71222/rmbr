from dombot.domain_utils import canonicalize_domain


def test_full_url():
    assert canonicalize_domain("https://www.walmart.com/product/123") == "walmart.com"


def test_url_with_port():
    assert canonicalize_domain("WWW.GOOGLE.COM:443/search") == "google.com"


def test_multi_part_tld():
    assert canonicalize_domain("api.service.co.uk/path") == "service.co.uk"


def test_ip_address():
    assert canonicalize_domain("192.168.1.1:8080") == "192.168.1.1"


def test_localhost():
    assert canonicalize_domain("localhost:3000") == "localhost"


def test_bare_domain():
    assert canonicalize_domain("walmart.com") == "walmart.com"


def test_empty_string():
    assert canonicalize_domain("") == ""


def test_subdomain_stripped():
    assert canonicalize_domain("https://shop.amazon.com/deals") == "amazon.com"


def test_case_insensitive():
    assert canonicalize_domain("HTTPS://WWW.GitHub.COM/repo") == "github.com"
