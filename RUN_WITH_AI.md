# Run the game with help from an AI assistant

If you'd rather have an AI walk you through it (or do it for you), copy one of the prompts below and paste it in.

- **AI that can use your computer** (Claude Code, Cursor, Windsurf, GitHub Copilot agent, etc.): use **Prompt A**. It will run the steps itself.
- **Chat AI** (claude.ai, ChatGPT, Gemini in a browser): use **Prompt B**. It will guide you one step at a time.

The prompts are ready to paste as they are. The only thing to fill in is Windows or Mac in Prompt B.

---

## Prompt A: AI that can run commands on my computer

```text
Please set up and run a small web app on my computer for me. I am not technical, so do the steps yourself,
explain what you're doing in one plain sentence each time, and ask me before installing anything.

The app: a wedding reception trivia game, from https://github.com/Abhijeet-Pand3y/trivia_reception
It is a Python 3 app using aiohttp (listed in requirements.txt). There is no build step and no database.

Please:
1. Check whether Python 3.10 or newer is installed ("python --version", or "python3 --version" on Mac).
   If it isn't, tell me exactly how to install it from https://www.python.org/downloads/
   (on Windows, I must tick "Add python.exe to PATH"), and wait for me.
2. Get the code: if git is installed, clone the repo into a folder on my Desktop. If it isn't, download
   https://github.com/Abhijeet-Pand3y/trivia_reception/archive/refs/heads/main.zip and unzip it to my Desktop, then continue from that folder.
3. In that folder, install the requirements: "python -m pip install -r requirements.txt".
4. Start the server: "python server.py" (it listens on port 8080; if 8080 is busy use "python server.py --port 8081").
   Run it in the background / a separate terminal so it keeps running, and don't stop it when you finish.
5. Check that http://localhost:8080/admin loads, then open http://localhost:8080 in my browser.
6. Finish by telling me, in simple words:
   - Admin (build questions, photos, videos, music, colors): http://localhost:8080/admin
   - Host (press Next to run the game): http://localhost:8080/host
   - Projector (big screen; press F11, click once for sound): http://localhost:8080/screen
   - Phone (what guests see; test it in an incognito window): http://localhost:8080/play
   - How to stop it later, and how to start it again next time (double-click start.bat on Windows,
     or start.command on Mac).

Do not change any of the app's code. If something fails, explain the problem in plain language and fix it if you can.
```

---

## Prompt B: Chat AI that guides me step by step

```text
I need help running a small app on my computer. I am NOT technical, so please guide me one step at a time,
in very simple words, and wait for me to say "done" (or paste what I see) before giving the next step.
Tell me exactly what to click and where. Avoid jargon; if you must use a technical word, explain it.

About the app:
- A wedding reception trivia game. The code is on GitHub: https://github.com/Abhijeet-Pand3y/trivia_reception
- It needs Python 3.10 or newer (free, from https://www.python.org/downloads/ ; on Windows the box
  "Add python.exe to PATH" must be ticked during install).
- To get it: on the GitHub page click the green "Code" button > "Download ZIP", then unzip it.
- To start it: inside the folder, double-click "start.bat" on Windows. On a Mac, right-click "start.command"
  > Open > Open (the first time; if macOS refuses, run: chmod +x on that file in Terminal).
  This installs what it needs and opens the browser. The window that appears must stay open while the game runs.
- Then the pages are:
  Admin  http://localhost:8080/admin   (write questions, add photos/videos/music, change names & colors)
  Host   http://localhost:8080/host    (press Next to run the game)
  Screen http://localhost:8080/screen  (projector view; F11 for full screen; click once to allow sound)
  Phone  http://localhost:8080/play    (guest view; to test, open it in a private/incognito window)
- If port 8080 is busy, the app can be started with: python server.py --port 8081

My computer is: [Windows / Mac]   ← (write which one)

Start with step 1: checking if Python is already installed.
```

---

## After it's running

- **Admin** saves everything automatically.
- To practise: open **Projector** in one tab, **Phone** in one or two incognito windows (join with names),
  and **Host** in another tab, then press **Next** through the game.
- To stop: close the window that opened when the game started. To start again: double-click `start.bat`
  (Windows) or `start.command` (Mac).

See **RUN_IT_YOURSELF.md** for the same steps written for people, with a troubleshooting table.
