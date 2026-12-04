import pytest

from fetcher.browser import ChromePage


class FakePw:
    def __init__(self, fails, msg="Page.content: Unable to retrieve content because the page is navigating and changing the content."):
        self.fails, self.msg, self.calls, self.waited = fails, msg, 0, 0

    async def content(self):
        self.calls += 1
        if self.calls <= self.fails:
            raise Exception(self.msg)
        return "<html>ok</html>"

    async def wait_for_load_state(self, *a, **k):
        self.waited += 1


async def test_content_retries_while_navigating():
    pw = FakePw(2)
    assert await ChromePage(pw).content() == "<html>ok</html>"
    assert pw.calls == 3 and pw.waited == 2


async def test_content_gives_up_after_five_and_other_errors_raise_at_once():
    pw = FakePw(99)
    with pytest.raises(Exception, match="navigating"):
        await ChromePage(pw).content()
    assert pw.calls == 5
    other = FakePw(99, "Target closed")
    with pytest.raises(Exception, match="Target closed"):
        await ChromePage(other).content()
    assert other.calls == 1
