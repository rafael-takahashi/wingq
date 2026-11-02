from html.parser import HTMLParser

from wingq.bookmarklet import install_page, source


class _Link(HTMLParser):
    def __init__(self):
        super().__init__()
        self.href = None
        self.text = ""
        self.in_link = False

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs)["href"]
            self.in_link = True

    def handle_endtag(self, tag):
        if tag == "a":
            self.in_link = False

    def handle_data(self, data):
        if self.in_link:
            self.text += data


def link_on(page):
    parser = _Link()
    parser.feed(page)
    return parser


def test_the_bookmarklet_is_one_line_of_javascript():
    assert source().startswith("javascript:")
    assert "\n" not in source()


def test_the_page_links_to_the_exact_bookmarklet():
    # The code is full of quotes and &&, which must survive being put in an href
    assert link_on(install_page()).href == source()


def test_the_link_is_named_like_the_bookmark_the_alerts_mention():
    assert link_on(install_page()).text == "wingq"


def test_the_page_keeps_the_code_for_adding_the_bookmark_by_hand():
    from html import escape

    assert f">{escape(source())}</textarea>" in install_page()


def test_the_page_says_how_to_save_when_the_drop_dialog_ignores_clicks():
    # Regression: after the drag on Hyprland, the dialog's Save button didn't respond to clicks
    assert "press <kbd>Enter</kbd>" in install_page()
