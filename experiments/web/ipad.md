# Try the web app on an iPad

About ten minutes, and later a second look. It uses made-up data. Nobody has done this yet.

**On the Mac**, with Tailscale running. `tailscale status` shows the Mac's name, and the address is `https://<name>.<tailnet>.ts.net`.

```sh
experiments/web/serve.sh <name>.<tailnet>.ts.net     # leave it running
tailscale serve --bg 8765                             # in a second window. Only your tailnet can reach it
```

**On the iPad**, with Tailscale on:

1. Open the address in Safari. Three jobs appear.
2. Share, then Add to Home Screen. Open it from there, and wait ten seconds. The app on the Home Screen may not share what Safari kept.
3. Turn on airplane mode, and Wi-Fi off. Close the app by swiping it away, and open it again. **The jobs are there.**
4. Open Pump 3, choose Needs repair, write a note, add a photo from the camera, and press Send inspection. **It says "1 not sent yet".**
5. Open Boiler 1, write a note, and wait for "Saved on device". Swipe the app away and open it again. **The note is there, and so is "1 not sent yet".**
6. Leave it for a few hours, still in airplane mode, and look again. **Nothing is missing.**
7. Turn the connection on, wait for Tailscale, and open the app. **"Nothing waits to be sent", and Pump 3 is gone from the list.**
8. On the Mac, the photo is in `.local/web-check/media/inspections`. **It's the one you took.**

Write down the iPadOS version, and for each bold line if it was so.

**Afterwards**, on the Mac: `tailscale serve --https=443 off`, and Ctrl+C in the first window.
