# WebTrust for Chrome

A button that checks the site in your current tab with WebTrust running on your own computer.
The extension only talks to `http://127.0.0.1:8000` (or the address you set); it sends nothing to
anyone else, and it only reads the address of the tab you check, when you click.

1. Start WebTrust: `webtrust serve` (add `WEBTRUST_RENDER=1` in front for the headless browser).
2. In Chrome, open `chrome://extensions`, turn on **Developer mode**, click **Load unpacked** and pick this `extension` folder.
3. Pin WebTrust, open any site, click the icon, then **Check this site**.
