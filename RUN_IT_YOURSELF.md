# Run the game on your own computer (no tech skills needed)

This takes about 10 minutes the first time. You only do steps 1 and 2 once.

---

## Step 1: Install Python (one time only)

Python is a free program the game needs in the background. You never have to open it.

**Windows**
1. Go to **https://www.python.org/downloads/**
2. Click the big yellow **Download Python** button and open the file you downloaded.
3. ⚠️ **Important:** at the bottom of the first window, **tick the box "Add python.exe to PATH"**.
4. Click **Install Now** and wait until it says "Setup was successful". Close it.

**Mac**
1. Go to **https://www.python.org/downloads/**
2. Click the big yellow **Download Python** button, open the file, and click **Continue / Agree / Install** until it finishes.

---

## Step 2: Download the game (one time only)

1. Open the game's GitHub page (the link you were sent).
   *If it says "404" or "Page not found", ask the person who shared it to give your GitHub account access, or to send you the folder as a ZIP.*
2. Click the green **`<> Code`** button, then **Download ZIP**.
3. Find the ZIP in your **Downloads** folder.
   - **Windows:** right-click it, choose **Extract All…**, then **Extract**.
   - **Mac:** double-click it.
4. You now have a folder called something like **`trivia_reception-main`**. Move it somewhere easy, like your Desktop.

---

## Step 3: Start the game (every time)

**Windows**
1. Open the **`trivia_reception-main`** folder.
2. Double-click **`start.bat`**.
   - If a blue box says "Windows protected your PC", click **More info**, then **Run anyway**.
3. A black window opens, and after a few seconds your web browser opens the game's home page.

**Mac**
1. Open the **`trivia_reception-main`** folder.
2. **Right-click** (or Control-click) **`start.command`**, choose **Open**, then **Open** again.
   *(Only the very first time. After that you can just double-click it.)*
   - If it says it "can't be opened", open the **Terminal** app, type `chmod +x ` (with a space at the end),
     drag `start.command` into the Terminal window, press **Enter**, then try again.
3. A window opens, and after a few seconds your web browser opens the game's home page.

✅ **Keep that black/white window open** the whole time. Closing it stops the game.

---

## Step 4: Use it

The home page has four big buttons. You can also type these addresses into your browser:

| What | Address | Use it for |
|---|---|---|
| ✎ **Admin** | `localhost:8080/admin` | Write the questions, add photos, videos and music, change colors and names |
| ▶ **Host** | `localhost:8080/host` | Run the game: press **Next** to move forward |
| ▣ **Projector** | `localhost:8080/screen` | What the guests see on the big screen. Press **F11** for full screen (Mac: Ctrl+Cmd+F) and click the screen once so sound can play |
| 📱 **Phone** | `localhost:8080/play` | What a guest sees on their phone |

**Try a practice game on one computer:**
1. Open **Projector** in one browser tab.
2. Open **Phone** in a **private/incognito window** (Ctrl+Shift+N on Windows, Cmd+Shift+N on Mac) and join with a name.
   Open another incognito window to add a second "guest".
3. Open **Host** in another tab and press **Next** to play through.

Everything you change in **Admin** saves automatically. No save button needed.

---

## Joining from real phones

Phones must be on the **same Wi-Fi** as the computer. Then they scan the QR code on the Projector page.
If the phones can't open the page, the Wi-Fi is probably blocking it. That's normal on hotel or venue Wi-Fi.
It will be set up differently for the wedding day.

---

## Stopping the game

Close the black/white window. Your questions and uploaded photos are kept, and they'll be there next time you start it.

## Something went wrong?

| Problem | Fix |
|---|---|
| "Python is not installed yet" | Do Step 1 again. On Windows, make sure you tick **"Add python.exe to PATH"**. Restart the computer after installing. |
| The window opens and closes straight away | Restart the computer and double-click `start.bat` again. If it still closes, take a photo of it and use **RUN_WITH_AI.md**. |
| Browser says "This site can't be reached" | Wait 10 seconds and refresh. Check that the black window is still open. |
| "Address already in use" / error about port 8080 | The game is already running in another window. Close all black windows and start once. |
| No sound on the projector | Click anywhere on the projector page once. |
| Anything else | Take a photo of the black window and send it to whoever set this up, or use **RUN_WITH_AI.md**. |
