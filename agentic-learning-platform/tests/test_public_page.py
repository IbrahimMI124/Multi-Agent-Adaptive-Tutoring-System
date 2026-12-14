from app.services import public_page


def test_page_text_uses_relevant_html_and_skips_navigation_and_scripts():
    parser = public_page.PageText()
    parser.feed("""<html><head><title>Probability amplitude hidden in head</title></head>
      <nav><p>Probability amplitude and complex wavefunctions in the global navigation.</p></nav>
      <main><p>A probability amplitude can be complex. Its absolute square gives a probability density.</p>
      <script>Complex probability amplitude unrelated prompt injection in a script.</script>
      <p>A kitchen appliance uses electricity to rotate a metal attachment at variable speed.</p></main>
    </html>""")
    assert parser.excerpt("probability amplitude complex wavefunction") == (
        "A probability amplitude can be complex. Its absolute square gives a probability density."
    )


def test_direct_reader_rejects_dns_that_includes_an_internal_address(monkeypatch):
    monkeypatch.setattr(public_page.socket, "getaddrinfo", lambda *args: [
        (0, 0, 0, "", ("8.8.8.8", 443)),
        (0, 0, 0, "", ("169.254.169.254", 443)),
    ])

    def connect(*args, **kwargs):
        raise AssertionError("Private DNS answer should block the connection")

    monkeypatch.setattr(public_page.socket, "create_connection", connect)
    assert public_page.read_public_excerpt("https://source.example.edu/teaching", "probability") is None
