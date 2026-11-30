# REC website

The website of the Robotics Engineering Community (REC), Universiti Malaya: **https://rec-um.github.io**

You don't need to code to update it. Everything happens here on GitHub, and a phone works too. You only need a free GitHub account.

## Update the website

There are two ways. **Both need an owner's approval** before anything appears on the website.

| | Best for | You need |
|---|---|---|
| **[Google Sheet](https://docs.google.com/spreadsheets/d/1cnMaVGVpVp0ChRztNYI_AI9VBb_Lkxu63u-Z_NrMYoM/edit)** | Adding or changing many things at once, like a new committee | Edit access to the sheet, but no GitHub account |
| **[Forms](../../issues/new/choose)** | One quick change | A free GitHub account |

### With the Google Sheet

1. Open the **Events**, **People**, **Results** or **Words** tab. Add or edit as many rows as you like.
2. When a row is finished, choose **Yes** under **Ready**. Other rows are ignored. To edit a finished row, change **Ready** to **No** first.
3. GitHub usually checks the sheet twice an hour, at about :11 and :41, and puts all the changes in **one request** for the owners. It can be late when GitHub is busy. Rows with a mistake are listed at the top and left out.

- **Photos:** take a screenshot of the photo, upload it to Google Drive, set its sharing to **Anyone with the link**, and paste its link in the **Photo** column.
- **To remove something:** choose **Yes** under both **Remove** and **Ready**. Deleting its row doesn't remove it. Empty cells don't delete anything either.
- **The sheet and the forms don't undo each other.** Only cells that changed in the sheet since they were last published are suggested. Changes made with a form don't appear in the sheet, so the sheet can be out of date.

The sheet's **How to use** tab has these steps too.

### With a form

1. **[Open the forms](../../issues/new/choose)** and choose one:

   | Form | Use it for |
   |---|---|
   | Add or update an event | Workshops, visits, competitions |
   | Add or update a person | Committee and Robocon team |
   | Add or update a competition result | Prizes, awards and placings |
   | Change words | Text, links, email and the committee year |
   | Remove something | Taking something off the website |

2. Fill it in. To add a photo, **take a screenshot of it first**, then drag the screenshot into the **Photo** box and wait for it to upload.
3. Press **Create** (or **Submit new issue**). A reply tells you if anything needs fixing.

**Forms and requests from the sheet are public, and so are their photos and Drive links. Photos added to a form are public as soon as they upload.** Don't include phone numbers or anything private. Only use photos of people who agreed to be on the website.

**Phone photos can show where they were taken.** The original photo on a form or in Google Drive can still include it, and closing the form doesn't delete the photo. A screenshot doesn't include the photo's location. The website's own copy has its hidden details removed.

## Approve a change (owners)

1. Open the [requests waiting for approval](../../issues). Forms and **Google Sheet changes** are both here. Read all of it, and look at every photo and photo link.
2. On the right, choose **Labels**, then **publish**. On a phone, you may need to scroll down.

The website updates in a few minutes, and the request closes by itself. **All the changes in a Google Sheet request are published together.** If the sheet changes before you approve a request, it closes when GitHub next checks the sheet, and a new one takes its place. If something is wrong, you get a reply and the website stays as it was.

If you don't want a change, choose **Close issue**. For a Google Sheet request, also change the sheet. The same request won't come back, but any other change in the sheet makes a new request with everything that hasn't been published. If you change your mind, reopen it and add the label. Anyone on GitHub can send a form, so close any from people you don't know.

## New committee checklist

1. In the Google Sheet's **People** tab, add everyone with the new committee year. The president's role must be exactly **President**.
2. In the **Words** tab, change **Whole site: committee year**. Choose **Yes** under **Ready** on all of these rows. An owner can approve them all together. (You can also use the forms: add everyone first, then change the year.)
3. Last year's president moves to **Past Leaders** by itself. Keep the old committee's entries.
4. An owner adds the new owners: open the [REC organisation](https://github.com/rec-um), go to **People**, then **Invite member**, and choose **Owner**.
5. After they accept, the old owners change themselves to **Member**. **Always keep at least two owners.**
6. In the Google Sheet, choose **Share**. Add the new committee as Editors and remove the old one. **A club account should own the sheet, not one person.**

## Undo a change (owners)

1. Open the [list of changes](../../commits) and choose the one you want to undo. Note the form number in its description.
2. Use the forms to change it back. If you can't, ask someone technical to revert that change.

## If something goes wrong

- **No request from the Google Sheet after an hour:** open [Actions](../../actions), choose **Check the Google Sheet**, then **Run workflow**. If you see **Enable workflow**, press that first: GitHub turns off scheduled checks after 60 days without changes to this repository. If a run has a red cross, open it to see why. It may be the sheet's sharing, which must be **Anyone with the link, Viewer**.
- **Moving to another sheet:** in the current sheet, choose **File**, then **Make a copy**, so it keeps the content. Share the copy as **Anyone with the link, Viewer**. Ask someone technical to update `.github/sheet.toml`.
- **The website hasn't changed after 10 minutes:** open [Actions](../../actions). A red cross means something went wrong. Open it to see why. The last working website stays online.
- **The photo is rejected:** use JPG, PNG or WebP. iPhone photos are often HEIC, so take a screenshot of the photo and use that.

---

## For developers

The website is built with [Hugo](https://gohugo.io), which turns the files below into plain web pages. Visitors download no JavaScript libraries. GitHub Actions builds and publishes it, so it doesn't need any other service or anyone's computer.

| Where | What |
|---|---|
| `data/` | Events, people, results, links and the committee year, with one file for each entry |
| `content/` | The words on each page |
| `assets/photos/` | Photos. The build gives them all the same colours and sizes |
| `assets/css/`, `assets/js/` | The design, and the cubes on the home page |
| `layouts/` | Page templates |
| `.github/ISSUE_TEMPLATE/` | The forms |
| `.github/scripts/` | Turns forms and the Google Sheet into changes, plus the tests |
| `.github/sheet.toml` | Which Google Sheet to read |
| `.github/sheet-seen.json` | What was last published from the sheet. Don't edit this by hand |
| `.github/workflows/` | Checks and publishes changes |

- **Safety:** only someone with admin access can publish a form. Forms and the sheet are treated as untrusted text. A sheet request is several forms in one issue, and publishing uses the text in that issue, not the live sheet. Text that GitHub wouldn't show to an owner is refused. A photo behind a Drive link is downloaded when it's published, so someone could swap the file after an owner looks at it. `cleanphoto.py` removes hidden details, such as GPS, from the website's copy of each photo, but can't change the original on the form. Everyone else should have Read access, because anyone with Write access can change `main` directly.
- **Suggest a code change:** open a pull request. The forms are tested and the website is built before anyone merges it.
- **Change the choices in "Change words":** edit `WORDS` in `apply_form.py` and the list in `4-words.yml`. The tests check that they match.
- **Update Hugo:** change the version and checksum in `.github/actions/build/action.yml`.
- **First-time setup:** the repository must be public (on GitHub's free plan). In **Settings → Pages**, set **Source** to **GitHub Actions**.

## Credits

**Vision: [Lim Wei Jen](https://github.com/LimWeiJen)**, who designed and built [REC's 2025 website](https://github.com/LimWeiJen/rec-um). This website builds on Wei Jen's vision: the floating cubes, the navy and red look, the five pages, and letting committees update the website without coding.

It also uses content and photos from REC's earlier rec-um.github.io website. Icons: [Lucide](https://lucide.dev) (ISC). Font: [Inter](https://rsms.me/inter/) (OFL).
