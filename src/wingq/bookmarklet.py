"""The browser bookmark that copies a video's transcript, and a page to install it from."""

from html import escape
from importlib.resources import files


def source() -> str:
    """The bookmark's URL: one line of JavaScript, kept in bookmarklet.txt."""
    return files("wingq").joinpath("bookmarklet.txt").read_text(encoding="utf-8").strip()


def install_page() -> str:
    code = escape(source())
    return f"""\
<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<title>Install the wingq bookmark</title>
<style>
  body {{ font: 16px/1.5 sans-serif; max-width: 40em; margin: 3em auto; padding: 0 1em; }}
  a {{ display: inline-block; padding: .4em 1em; border: 1px solid; border-radius: .4em; font-weight: bold; }}
  textarea {{ width: 100%; height: 8em; }}
</style>
<h1>Install the wingq bookmark</h1>
<ol>
  <li>Show the bookmarks bar: <kbd>Ctrl+Shift+B</kbd>.</li>
  <li>Drag this button onto the bar (don't click it): <a href="{code}">wingq</a></li>
  <li>If Firefox asks you to save it and the Save button doesn't respond, press <kbd>Enter</kbd>.</li>
</ol>
<p>To use it, click the bookmark on a video's page, then run <code>wingq lesson</code>.</p>
<h2>If dragging doesn't work</h2>
<p>Add a bookmark named <code>wingq</code> by hand, with this as its URL:</p>
<textarea readonly>{code}</textarea>
"""
