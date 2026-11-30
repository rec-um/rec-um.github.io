# REC website

The website of the Robotics Engineering Community (REC), Universiti Malaya: **https://rec-um.github.io**

You don't need to code to update it. Everything happens here on GitHub, and a phone works too. You only need a free GitHub account.

## Update the website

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

An owner has to approve it before it appears on the website.

**Forms are public, and so are the photos in them, as soon as they upload.** Don't include phone numbers or anything private. Only use photos of people who agreed to be on the website.

**Phone photos can show where they were taken.** GitHub doesn't remove this from the photo in the form, and closing the form doesn't delete the photo. A screenshot doesn't include the photo's location. The website's own copy has its hidden details removed.

## Approve a change (owners)

1. Open the [forms waiting for approval](../../issues) and read the form, including its photo.
2. On the right, choose **Labels**, then **publish**. On a phone, you may need to scroll down.

The website updates in a few minutes, and the form closes by itself. If something is wrong, you get a reply and the website stays as it was.

If you don't want a change, choose **Close issue**. Anyone on GitHub can send a form, so close any from people you don't know.

## New committee checklist

1. Add each new person with **Add or update a person**, using the new committee year. The president's role must be exactly **President**. They won't show yet.
2. When everyone has been approved, use **Change words**, choose **Whole site: committee year**, and enter the new year.
3. Last year's president moves to **Past Leaders** by itself. Keep the old committee's entries.
4. An owner adds the new owners: open the [REC organisation](https://github.com/rec-um), go to **People**, then **Invite member**, and choose **Owner**.
5. After they accept, the old owners change themselves to **Member**. **Always keep at least two owners.**

## Undo a change (owners)

1. Open the [list of changes](../../commits) and choose the one you want to undo. Note the form number in its description.
2. Use the forms to change it back. If you can't, ask someone technical to revert that change.

## If something goes wrong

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
| `.github/scripts/` | Turns forms into changes, plus its tests |
| `.github/workflows/` | Checks and publishes changes |

- **Safety:** only someone with admin access can publish a form. Forms are treated as untrusted text. `cleanphoto.py` removes hidden details, such as GPS, from the website's copy of each photo, but can't change the original on the form. Everyone else should have Read access, because anyone with Write access can change `main` directly.
- **Suggest a code change:** open a pull request. The forms are tested and the website is built before anyone merges it.
- **Change the choices in "Change words":** edit `WORDS` in `apply_form.py` and the list in `4-words.yml`. The tests check that they match.
- **Update Hugo:** change the version and checksum in `.github/actions/build/action.yml`.
- **First-time setup:** the repository must be public (on GitHub's free plan). In **Settings → Pages**, set **Source** to **GitHub Actions**.

## Credits

**Vision: [Lim Wei Jen](https://github.com/LimWeiJen)**, who designed and built [REC's 2025 website](https://github.com/LimWeiJen/rec-um). This website builds on Wei Jen's vision: the floating cubes, the navy and red look, the five pages, and letting committees update the website without coding.

It also uses content and photos from REC's earlier rec-um.github.io website. Icons: [Lucide](https://lucide.dev) (ISC). Font: [Inter](https://rsms.me/inter/) (OFL).
