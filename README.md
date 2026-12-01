# REC website

The website of the Robotics Engineering Community (REC), Universiti Malaya: **https://rec-um.github.io**

You don't need to code to update it. **The [Google Sheet](https://docs.google.com/spreadsheets/d/1cnMaVGVpVp0ChRztNYI_AI9VBb_Lkxu63u-Z_NrMYoM/edit) decides what the website shows**: every event, person, result, piece of text and photo is there. It works on a phone too.

| Who | Needs |
|---|---|
| **Editors** change the sheet | Edit access to the sheet |
| **Owners** approve the changes | A free GitHub account that owns the [REC organisation](https://github.com/rec-um) |

## Update the website (editors)

1. In the sheet, open the **Events**, **People**, **Results**, **Words** or **Page photos** tab. Change as many cells as you like, or add rows.
2. For a new row, fill it in, then choose **Yes** under **Show**.
3. GitHub usually checks the sheet twice an hour, at about :11 and :41. It can be late when GitHub is busy. It puts every difference between the sheet and the website in **one request** for the owners. Rows with a mistake are listed at the top and left out.
4. Ask an owner to approve it.

- **Take something off the website:** choose **No** under **Show**. The row stays for later. Deleting the row also removes it, and its photo.
- **Empty means empty:** clearing a cell clears it on the website too. Clearing a **Photo** cell removes that photo.
- **Rename:** just change the name. The request shows the old name removed and the new one added.
- **Photos:** take a screenshot of the photo, upload it to Google Drive, set its sharing to **Anyone with the link**, and paste its link in the **Photo** cell. The **Preview** column shows it. Addresses starting with `https://raw.githubusercontent.com` are photos already on the website: leave them to keep the photo. Keep a Drive photo in Drive while its link is in the sheet.
- **Deleted something by mistake?** In the sheet, choose **File**, then **Version history**.

**The sheet, the requests and their photos are public.** Don't put phone numbers or anything private there. Only use photos of people who agreed to be on the website. Phone photos can show where they were taken: a screenshot doesn't. The website's own copy of a photo has its hidden details removed.

The sheet's **How to use** tab has these steps too.

## Approve a change (owners)

1. Open the [requests waiting for approval](../../issues) and choose **Google Sheet changes**. Read all of it, and look at every photo link. **A warning at the top lists anything that will be removed.**
2. On the right, choose **Labels**, then **publish**. On a phone, you may need to scroll down.

The website updates in a few minutes, and the request closes by itself. All the changes in a request are published together. If something is wrong, you get a reply and the website stays as it was.

If you don't want a change, change the sheet back. The old request closes at the next check. Closing a request without changing the sheet only hides it: the same changes come back when anything else changes.

## New committee checklist

1. In the sheet's **People** tab, add everyone with the new committee year. The president's role must be exactly **President**.
2. In the **Words** tab, change **Whole site: committee year**. An owner can approve everything together.
3. Last year's president moves to **Past Leaders** by itself. Keep the old committee's rows.
4. An owner adds the new owners: open the [REC organisation](https://github.com/rec-um), go to **People**, then **Invite member**, and choose **Owner**.
5. After they accept, the old owners change themselves to **Member**. **Always keep at least two owners.**
6. In the sheet, choose **Share**. Add the new committee as Editors and remove the old one. **A club account should own the sheet, not one person.**

## Undo a change (owners)

Change the sheet back (**File**, then **Version history** shows what it said before) and approve the new request.

## If something goes wrong

- **No request after an hour:** open [Actions](../../actions), choose **Check the Google Sheet**, then **Run workflow**. If you see **Enable workflow**, press that first: GitHub turns off scheduled checks after 60 days without changes to this repository. If a run has a red cross, open it to see why. It may be the sheet's sharing, which must be **Anyone with the link, Viewer**.
- **Moving to another sheet:** in the current sheet, choose **File**, then **Make a copy**. Share the copy as **Anyone with the link, Viewer**. Ask someone technical to update `.github/sheet.toml` and the links in this file and in `.github/ISSUE_TEMPLATE/config.yml`.
- **The website hasn't changed after 10 minutes:** open [Actions](../../actions). A red cross means something went wrong. Open it to see why. The last working website stays online.
- **A photo is rejected:** use JPG, PNG or WebP. iPhone photos are often HEIC, so take a screenshot of the photo and use that.

---

## For developers

The website is built with [Hugo](https://gohugo.io), which turns the files below into plain web pages. Visitors download no JavaScript libraries. GitHub Actions builds and publishes it, so it doesn't need anyone's computer.

| Where | What |
|---|---|
| `data/` | Events, people, results, links and the committee year, with one file for each entry |
| `content/` | The words on each page |
| `assets/photos/` | Photos. The build gives them all the same colours and sizes, and makes small copies for the sheet |
| `assets/css/`, `assets/js/` | The design, and the cubes on the home page |
| `layouts/` | Page templates |
| `.github/scripts/` | Compares the sheet with the website and applies approved changes, plus the tests |
| `.github/sheet.toml` | Which Google Sheet to read |
| `.github/workflows/` | Checks and publishes changes |

- **Change content in the sheet, not in the files.** If `data/` or `content/` differs from the sheet, the next check asks an owner to change it back.
- **Safety:** only someone with admin access can publish, and only a request written by the sheet check. The sheet is treated as untrusted text. Publishing uses the text in the request, not the live sheet. Text that GitHub wouldn't show to an owner is refused. A photo behind a Drive link is downloaded when it's published, so someone could swap the file after an owner looks at it. `cleanphoto.py` removes hidden details, such as GPS, from the website's copy of each photo, but can't change the original. Everyone else should have Read access, because anyone with Write access can change `main` directly.
- **A new column or page photo:** edit `LISTS`, `WORDS` or `PAGE_PHOTOS` in `apply_sheet.py` and add it to the sheet. `python3 .github/scripts/sheet.py --export rows.json` writes the website as sheet rows.
- **Suggest a code change:** open a pull request. The scripts are tested and the website is built before anyone merges it.
- **Update Hugo:** change the version and checksum in `.github/actions/build/action.yml`.
- **First-time setup:** the repository must be public (on GitHub's free plan). In **Settings → Pages**, set **Source** to **GitHub Actions**.

## Credits

**Vision: [Lim Wei Jen](https://github.com/LimWeiJen)**, who designed and built [REC's 2025 website](https://github.com/LimWeiJen/rec-um). This website builds on Wei Jen's vision: the floating cubes, the navy and red look, the five pages, and letting committees update the website without coding.

It also uses content and photos from REC's earlier rec-um.github.io website. Icons: [Lucide](https://lucide.dev) (ISC). Font: [Inter](https://rsms.me/inter/) (OFL).
