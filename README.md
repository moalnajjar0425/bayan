# Bayan

A personal news app that feels like scrolling social media, with no social media in it.
Every 30 minutes a free GitHub job collects new stories from your outlets, sorts them
by topic, and publishes them to your app.

## Put it on your iPhone (one-time, about 10 minutes, free)

1. **Make a GitHub account** at github.com if you don't have one.
2. **Create a repository:** click **+** (top right) → **New repository**. Name it `bayan`,
   choose **Public** (free hosting needs a public repo), and click **Create repository**.
3. **Upload the files:** on the new repo's page click **uploading an existing file**.
   In Finder, open this `newsfeed` folder and press **Cmd + Shift + .** so the hidden
   `.github` folder shows. Select everything inside the folder and drag it onto the
   GitHub page. Click **Commit changes**.
4. **Turn on the website:** repo **Settings** → **Pages** → under *Source* pick
   **GitHub Actions**.
5. **Let it update itself:** repo **Settings** → **Actions** → **General** → under
   *Workflow permissions* choose **Read and write permissions** → **Save**.
6. **Run it once:** **Actions** tab → **Update news** → **Run workflow**. After about a minute
   it shows a green check, and your app is live at
   `https://YOUR-GITHUB-NAME.github.io/bayan/`.
7. **On your iPhone:** open that link in **Safari** → tap **Share** → **Add to Home Screen**.
   It now opens full-screen with its own icon.

## Using it

- **Home**: your feed. New stories come first, then "You're all caught up", then older ones.
  Tap the topic chips to filter. Tap a summary to expand it.
- **Outlet circles**: tap one for that outlet's latest headlines, one per screen. Tap the right
  side to go forward and the left side to go back. Hold to pause, swipe down to close.
- **Quick view** (second tab): one full-screen story at a time. Swipe up for the next one.
- **Saved**: anything you bookmarked.
- **Settings**: light/dark/auto, photos on or off, and hide any outlet.
- Pull down on the feed, or tap "Updated …", to refresh.

## Changing outlets or topics

Everything lives in `scripts/build_feed.py`:

- `SOURCES`: the outlets. Add a line with a feed address, or use `gnews("site:example.com")`
  for a site without a feed.
- `TOPICS`: the keywords that put a story under each topic.
- `TRUSTED`: outlets allowed in from news searches (so random sites don't appear).

The "For you" mix weighs topics using `WEIGHT` near the top of the script in `index.html`.
Palestine counts most.

To edit on GitHub, open the file, click the pencil, make the change, and commit. The app picks
it up at the next update.

## Notes

- Reuters, Mondoweiss and the topic searches come through Google News, so those show headlines
  without a summary.
- Paywalled outlets still show headlines and summaries, but the full article needs your subscription.
- GitHub sometimes runs the 30-minute schedule a little late. That's normal.
