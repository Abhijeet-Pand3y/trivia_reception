# Wedding Trivia: "What did the couple answer?"

A live trivia game for a wedding reception. Guests join on their phones, the projector shows the questions,
and a host runs the game. Everything (questions, photos, videos, music, timers, points, theme) is set up in
the **admin panel**. No coding needed.

> **New here? Start with one of these:**
> - 🙋 **[RUN_IT_YOURSELF.md](RUN_IT_YOURSELF.md)**: easy click-by-click steps, no tech skills needed
> - 🤖 **[RUN_WITH_AI.md](RUN_WITH_AI.md)**: copy-paste prompts so an AI assistant sets it up for you

## Run it

1. Install Python 3.10+ once.
2. Double-click `start.bat` (Windows) or `start.command` (Mac), or run `python server.py`.
3. The window prints the links:

| Page | Who | What |
|---|---|---|
| `/admin` | You, before the event | Build quizzes: questions, answers, media, theme, rules |
| `/host` | The MC, on a laptop or tablet | Next/Back, timer, mark answers, scores, leaderboard |
| `/screen` | The projector/TV | Open it, press **F11**, click once to allow sound |
| `/play` | Guests | They scan the QR code on the projector |

Phones must be on the same Wi-Fi as the computer running the server. If the QR code shows the wrong address,
set **Admin > Game rules > Join link** (e.g. `http://192.168.1.20:8080`). Options:
`python server.py --port 8080 --public-url https://example.com --fresh` (`--fresh` ignores the saved game).

## What you can customize (admin)

- **Question types**: Guess the answer (typed, typo-tolerant), Who's more likely (the couple's names, optional "Both"),
  Multiple choice (one or more right options), True/False, Number guess (closest wins and/or ± range), Poll (no right
  answer), Slide (intro/info screens).
- **Media around every question**: *before* (each item full screen, in order), *with* the question (photo clue, song to
  guess), and *after* the reveal (e.g. the couple's video answer). Images, videos, audio and text cards. Each item can
  set start/end times, volume, loop, autoplay, fit, "also show on phones", and auto-advance (when it ends or after N seconds).
- **Per question**: timer on/off and seconds, points, speed bonus, show guesses before the reveal, leaderboard after,
  a fun fact at the reveal, a private host note, and hide/skip.
- **Event & look**: couple names, title, texts, 8 theme presets or your own colors, Google fonts, background photo,
  logo, floating hearts/flowers/sparkles, projector text size, lobby and final slideshows and background music.
- **Game rules**: name/team label, table numbers, join code, default timer/points/speed bonus, auto-advance on time-up,
  close when everyone answered, let guests change answers, what the projector shows, sound effects.
- **Media library**: drag and drop uploads (stored in `data/media`, works without internet), rename, delete.
- Several quizzes: new, duplicate, import/export JSON, and "Use this quiz in the game". Edits save automatically and
  show up live in the running game.

## Live hosting tips

- Keyboard on the host panel: **→/Space** next, **←** back, **L** leaderboard, **P** play/pause media.
- Auto-marking only suggests. Tap ✓/✗ to override any answer; scores recalculate instantly.
- Timer controls: pause/resume, +10/+30/+60 s, close answers, reopen, remove the limit, restart the question.
- Click the run sheet on the left to jump anywhere. "Show join screen" and "Show leaderboard" overlay any step.
- Game state is saved in `data/game_state.json`, so a server restart continues where you were.

## Files

`server.py` (game + API), `static/` (pages), `data/quizzes/*.json` (your quizzes), `data/media/` (uploads).
There is no login. Anyone on the network who opens `/admin` or `/host` can change things, so don't share those links.
